// Botón "Me gusta" de las notas de politicaresumida.com.
// Guarda los contadores en un Durable Object con SQLite (plan gratis de Cloudflare).
//   GET  /m?ids=a,b,c          -> { "a": 3, "b": 0, "c": 12 }
//   POST /m  {id, t, dar}      -> { id, n }   (dar=true suma, dar=false saca)
// "t" es una marca al azar que guarda cada navegador: un me gusta por navegador y por nota.
// Además hay un tope por IP para frenar abusos. No guarda IPs: solo un resumen (hash) que vence en una hora.

import { DurableObject } from 'cloudflare:workers';

const ORIGENES = ['https://politicaresumida.com', 'https://www.politicaresumida.com'];
const NOTAS_URL = 'https://raw.githubusercontent.com/ceta10/politicaresumida-notas/main/propias.json';
const ID_OK = /^[a-z0-9-]{1,200}$/;
const TOKEN_OK = /^[a-zA-Z0-9]{16,64}$/;
const TOPE_IP_HORA = 120;

function cors(req) {
  const o = req.headers.get('origin') || '';
  return {
    'access-control-allow-origin': ORIGENES.includes(o) ? o : ORIGENES[0],
    'access-control-allow-methods': 'GET, POST, OPTIONS',
    'access-control-allow-headers': 'content-type',
    'access-control-max-age': '86400',
    vary: 'origin',
  };
}
const json = (req, o, s = 200, extra = {}) => new Response(JSON.stringify(o), {
  status: s,
  headers: { 'content-type': 'application/json; charset=utf-8', ...cors(req), ...extra },
});

async function hash(t) {
  const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(t));
  return [...new Uint8Array(d)].slice(0, 12).map(b => b.toString(16).padStart(2, '0')).join('');
}

// Lista de notas que existen, para no aceptar ids inventados. Se guarda 5 minutos.
let notas = null, notasHora = 0;
async function notaExiste(id) {
  if (!notas || Date.now() - notasHora > 300000) {
    try {
      const r = await fetch(NOTAS_URL, { cf: { cacheTtl: 300, cacheEverything: true } });
      if (r.ok) {
        const j = await r.json();
        notas = new Set((Array.isArray(j) ? j : j.notas || []).map(n => n.id));
        notasHora = Date.now();
      }
    } catch (e) { /* si GitHub no responde, se usa la lista anterior */ }
  }
  return notas ? notas.has(id) : ID_OK.test(id);
}

export class Contador extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS cuenta (nota TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0);
      CREATE TABLE IF NOT EXISTS voto (nota TEXT NOT NULL, t TEXT NOT NULL, PRIMARY KEY (nota, t));
      CREATE TABLE IF NOT EXISTS tope (ip TEXT NOT NULL, hora INTEGER NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (ip, hora));`);
  }
  contar(ids) {
    const o = {};
    ids.forEach(id => { o[id] = 0; });
    if (!ids.length) return o;
    const q = this.sql.exec(`SELECT nota, n FROM cuenta WHERE nota IN (${ids.map(() => '?').join(',')})`, ...ids);
    for (const f of q) o[f.nota] = f.n;
    return o;
  }
  votar(id, t, dar, ip) {
    const hora = Math.floor(Date.now() / 3600000);
    this.sql.exec('DELETE FROM tope WHERE hora < ?', hora - 1);
    const usado = [...this.sql.exec('SELECT n FROM tope WHERE ip = ? AND hora = ?', ip, hora)][0];
    if (usado && usado.n >= TOPE_IP_HORA) return { error: 'Demasiados intentos. Probá más tarde.' };
    this.sql.exec('INSERT INTO tope (ip, hora, n) VALUES (?, ?, 1) ON CONFLICT (ip, hora) DO UPDATE SET n = n + 1', ip, hora);
    const ya = [...this.sql.exec('SELECT 1 FROM voto WHERE nota = ? AND t = ?', id, t)].length > 0;
    if (dar && !ya) {
      this.sql.exec('INSERT INTO voto (nota, t) VALUES (?, ?)', id, t);
      this.sql.exec('INSERT INTO cuenta (nota, n) VALUES (?, 1) ON CONFLICT (nota) DO UPDATE SET n = n + 1', id);
    } else if (!dar && ya) {
      this.sql.exec('DELETE FROM voto WHERE nota = ? AND t = ?', id, t);
      this.sql.exec('UPDATE cuenta SET n = MAX(0, n - 1) WHERE nota = ?', id);
    }
    return { id, n: this.contar([id])[id], dado: dar };
  }
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors(req) });
    if (url.pathname !== '/m') return json(req, { error: 'No encontrado.' }, 404);
    const contador = env.CONTADOR.get(env.CONTADOR.idFromName('global'));

    if (req.method === 'GET') {
      const ids = (url.searchParams.get('ids') || '').split(',').map(s => s.trim()).filter(s => ID_OK.test(s)).slice(0, 60);
      return json(req, await contador.contar(ids), 200, { 'cache-control': 'public, max-age=20' });
    }

    if (req.method === 'POST') {
      const o = req.headers.get('origin') || '';
      if (!ORIGENES.includes(o)) return json(req, { error: 'Origen no permitido.' }, 403);
      let d; try { d = await req.json(); } catch (e) { return json(req, { error: 'Pedido inválido.' }, 400); }
      const id = String(d && d.id || ''), t = String(d && d.t || '');
      if (!ID_OK.test(id) || !TOKEN_OK.test(t)) return json(req, { error: 'Pedido inválido.' }, 400);
      if (!(await notaExiste(id))) return json(req, { error: 'La nota no existe.' }, 404);
      const ip = await hash((req.headers.get('cf-connecting-ip') || '') + '|megusta');
      const r = await contador.votar(id, t, d.dar !== false, ip);
      return json(req, r, r.error ? 429 : 200);
    }
    return json(req, { error: 'Método no permitido.' }, 405);
  },
};
