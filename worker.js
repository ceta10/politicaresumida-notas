// Tablero privado de la redacción.
// Sirve la carpeta "tablero" y atiende /api/*. Todo el sitio está detrás de Cloudflare Access,
// así que solo llega quien entró con el mail permitido. La llave de GitHub vive como secreto
// GITHUB_TOKEN en Cloudflare: nunca está en el navegador ni en el repositorio.
const REPO = 'https://api.github.com/repos/ceta10/politicaresumida-notas/contents/';

const b64e = t => { const u = new TextEncoder().encode(t); let s = ''; for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode.apply(null, u.subarray(i, i + 8192)); return btoa(s); };
const b64d = t => new TextDecoder().decode(Uint8Array.from(atob(t.replace(/\n/g, '')), c => c.charCodeAt(0)));
const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });

async function gh(env, ruta, metodo, cuerpo) {
  const r = await fetch(REPO + ruta, {
    method: metodo || 'GET',
    headers: { Authorization: 'Bearer ' + env.GITHUB_TOKEN, Accept: 'application/vnd.github+json', 'User-Agent': 'tablero-politica-resumida' },
    body: cuerpo ? JSON.stringify(cuerpo) : undefined,
  });
  if (r.status === 404 && !metodo) return null;
  if (!r.ok) throw new Error(r.status === 401 || r.status === 403 ? 'La llave de GitHub guardada en Cloudflare no tiene permiso o venció.' : 'GitHub respondió ' + r.status + '.');
  return r.json();
}

function autorizado(req, env) {
  const mail = (req.headers.get('cf-access-authenticated-user-email') || '').toLowerCase();
  const permitidos = (env.MAILS_PERMITIDOS || '').toLowerCase().split(',').map(s => s.trim()).filter(Boolean);
  return mail && permitidos.includes(mail);
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (!url.pathname.startsWith('/api/')) return env.ASSETS.fetch(req);
    if (!autorizado(req, env)) return json({ error: 'No autorizado.' }, 403);

    if (url.pathname === '/api/archivo') {
      const n = url.searchParams.get('n');
      if (!['portada.json', 'propias.json'].includes(n)) return json({ error: 'Archivo no permitido.' }, 400);
      if (!env.GITHUB_TOKEN) return json({ error: 'Falta la llave.' }, 400);
      const r = await fetch(REPO + n, { headers: { Authorization: 'Bearer ' + env.GITHUB_TOKEN, Accept: 'application/vnd.github.raw+json', 'User-Agent': 'tablero-politica-resumida' } });
      if (r.status === 404) return json({});
      if (!r.ok) return json({ error: 'GitHub respondió ' + r.status }, 502);
      return new Response(r.body, { headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
    }
    if (url.pathname === '/api/estado') return json({ ok: true, llave: !!env.GITHUB_TOKEN });

    if (url.pathname === '/api/grabar' && req.method === 'POST') {
      if (!env.GITHUB_TOKEN) return json({ error: 'Falta cargar la llave de GitHub en Cloudflare.' }, 400);
      let d; try { d = await req.json(); } catch (e) { return json({ error: 'Pedido inválido.' }, 400); }
      const titulos = d && typeof d.titulos === 'object' && d.titulos ? d.titulos : {};
      const fijas = d && typeof d.fijas === 'object' && d.fijas ? d.fijas : null;
      try {
        const ids = Object.keys(titulos).filter(k => typeof titulos[k] === 'string' && titulos[k].trim());
        if (ids.length) {
          const f = await gh(env, 'propias.json');
          const lista = JSON.parse(b64d(f.content));
          lista.forEach(n => { if (ids.includes(n.id)) n.titulo = titulos[n.id].replace(/\s+/g, ' ').trim().slice(0, 300); });
          await gh(env, 'propias.json', 'PUT', { message: 'Tablero: cambiar título de ' + ids.join(', '), content: b64e(JSON.stringify(lista, null, 1)), sha: f.sha });
        }
        const secciones = d && typeof d.secciones === 'object' && d.secciones ? d.secciones : null;
        if (fijas || secciones) {
          const limpiar = o => { const l = {}; Object.entries(o || {}).forEach(([k, v]) => { if (/^\d{1,2}$/.test(k) && typeof v === 'string' && /^[a-z0-9-]{1,200}$/.test(v)) l[k] = v; }); return l; };
          const f = await gh(env, 'portada.json');
          const actual = f ? JSON.parse(b64d(f.content)) : {};
          const nuevo = { fijas: fijas ? limpiar(fijas) : limpiar(actual.fijas), secciones: {} };
          const fuente = secciones || actual.secciones || {};
          Object.entries(fuente).forEach(([k, v]) => { if (/^[a-z-]{1,40}$/.test(k)) { const l = limpiar(v); if (Object.keys(l).length) nuevo.secciones[k] = l; } });
          await gh(env, 'portada.json', 'PUT', { message: 'Tablero: cambiar lugares de la portada', content: b64e(JSON.stringify(nuevo, null, 1)), ...(f ? { sha: f.sha } : {}) });
        }
        return json({ ok: true });
      } catch (e) { return json({ error: e.message }, 502); }
    }
    return json({ error: 'No existe.' }, 404);
  },
};
