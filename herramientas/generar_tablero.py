"""Genera datos/tablero.json para el tablero editorial a partir de la actividad real del repositorio.

No usa la hora actual: el archivo solo cambia cuando cambia algo en el repositorio.
Fuentes de datos:
  - propias.json                 -> notas publicadas
  - entrada/*.md, entrada/en-espera/*.md -> notas en revisión / bloqueadas
  - procesadas/*.md              -> texto original de las publicadas
  - historial de git             -> horas de entrega (alta en entrada/) y de publicación (alta en procesadas/), y actividad
  - estado/eventos.jsonl         -> etapas registradas a mano por agentes o por Claude (planificada, redaccion, revision, correccion, aprobada, bloqueada)
  - estado/agentes.json          -> agentes, secciones, metas y umbrales
"""
import json, os, re, subprocess, unicodedata

# Dentro del workflow «Publicar notas» no se toca el tablero: lo regenera aparte el workflow
# «Actualizar tablero» después de cada push. Así la publicación no choca con el tablero (1/1/2027).
if os.environ.get('GITHUB_WORKFLOW') == 'Publicar notas':
    print('Publicar notas: el tablero se actualiza en su propio workflow.')
    raise SystemExit(0)

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cfg = json.load(open(os.path.join(R, 'estado', 'agentes.json'), encoding='utf-8'))

def git(*a):
    return subprocess.run(['git', '-C', R, *a], capture_output=True, text=True).stdout

def sin_tildes(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')

PAISES = {sin_tildes(p).upper(): p for a in cfg['agentes'] for p in a['secciones']}
PAISES.update({'EEUU': 'Estados Unidos', 'EE. UU.': 'Estados Unidos', 'EE.UU.': 'Estados Unidos', 'FRANCIA': 'Francia', 'REINO UNIDO': 'Reino Unido', 'INGLATERRA': 'Reino Unido'})
def agente_de(pais):
    for a in cfg['agentes']:
        if pais in a['secciones']:
            return a['id']
    return None

SENSIBLES = ['ataque', 'atentado', 'muert', 'asesin', 'violencia', 'antisemit', 'terroris', 'abuso', 'menores', 'víctima', 'secuestr', 'tortura', 'acusa', 'denuncia penal', 'genocid', 'masacre', 'violación']

def leer_md(path):
    txt = open(path, encoding='utf-8', errors='replace').read()
    lineas = [l.strip() for l in txt.splitlines() if l.strip()]
    negritas = [l for l in lineas if re.fullmatch(r'\*\*.+\*\*', l)]
    volanta = negritas[0].strip('*').strip() if negritas else ''
    titulo = negritas[1].strip('*').strip() if len(negritas) > 1 else ''
    bajada = next((l.strip('*_ ').strip() for l in lineas if re.fullmatch(r'[*_][^*].+[*_]', l)), '')
    pais = ''
    if '·' in volanta:
        pais = PAISES.get(sin_tildes(volanta.split('·')[0].strip()).upper(), volanta.split('·')[0].strip().title())
    tipo = 'Noticia'
    m = re.search(r'^\s*Tipo:\s*(.+)$', txt, re.M | re.I)
    v = sin_tildes(volanta).upper()
    if m: tipo = m.group(1).strip().capitalize()
    elif 'INVESTIGACION' in v: tipo = 'Investigación'
    elif 'EDUCATIV' in v or 'EXPLICADOR' in v or 'GUIA' in v: tipo = 'Educativo'
    elif 'ANALISIS' in v: tipo = 'Análisis'
    cuerpo = re.split(r'\n\**\s*Fuentes consultadas', txt, flags=re.I)[0]
    cuerpo_txt = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', cuerpo)
    palabras = len(re.findall(r'\w+', cuerpo_txt))
    tiene_fuentes = bool(re.search(r'Fuentes consultadas', txt, re.I))
    citas = len(re.findall(r'[“"«][^”"»]{3,}[”"»]', cuerpo_txt))
    imgs = [i for i, l in enumerate(txt.splitlines()) if re.match(r'\s*!\[', l)]
    ls = txt.splitlines()
    fotos_ok = all(any(re.match(r'\s*(Foto|Crédito|Credito|Fuente)\s*:', x, re.I) for x in ls[i + 1:i + 6]) for i in imgs)
    mn, mx = cfg['manual']['palabras_min'], cfg['manual']['palabras_max']
    checks = [
        {'regla': 'Volanta "PAÍS · TEMA"', 'ok': bool(re.fullmatch(r'[A-ZÁÉÍÓÚÑÜ .]+ · .+', volanta))},
        {'regla': 'Título y bajada', 'ok': bool(titulo and bajada)},
        {'regla': f'Extensión {mn}–{mx} palabras', 'ok': mn <= palabras <= mx},
        {'regla': 'Fuentes consultadas al final', 'ok': tiene_fuentes},
        {'regla': 'Citas respaldadas por la lista de fuentes', 'ok': citas == 0 or tiene_fuentes},
        {'regla': 'Fotos con epígrafe y crédito', 'ok': fotos_ok},
    ]
    low = (titulo + ' ' + bajada + ' ' + cuerpo_txt).lower()
    sens = sorted({k for k in SENSIBLES if k in (titulo + ' ' + bajada).lower() or low.count(k) >= 3})
    return {'volanta': volanta, 'titulo': titulo, 'bajada': bajada, 'p': pais, 'tipo': tipo, 'palabras': palabras,
            'fotos': len(imgs), 'citas': citas, 'manual': checks, 'sensible': sens, 'md': txt}

# horas de alta de archivos en entrada/ y procesadas/ según git
def altas(carpeta):
    out, t = {}, None
    for l in git('log', '--diff-filter=A', '--name-only', '--format=@%cI', '--', carpeta).splitlines():
        if l.startswith('@'): t = l[1:]
        elif l.strip() and re.search(r'\.(md|docx)$', l):
            out.setdefault(os.path.splitext(os.path.basename(l))[0], t)  # log va de más nuevo a más viejo: se queda con la más reciente
    # para la entrega queremos la PRIMERA vez: recorrer en orden inverso
    return out

def primeras_altas(carpeta):
    out, t = {}, None
    for l in git('log', '--reverse', '--diff-filter=A', '--name-only', '--format=@%cI', '--', carpeta).splitlines():
        if l.startswith('@'): t = l[1:]
        elif l.strip() and re.search(r'\.(md|docx)$', l):
            out.setdefault(os.path.splitext(os.path.basename(l))[0], t)
    return out

entrega = primeras_altas('entrada/')
publicacion = primeras_altas('procesadas/')

eventos = []
for l in open(os.path.join(R, 'estado', 'eventos.jsonl'), encoding='utf-8'):
    l = l.strip()
    if l:
        try: eventos.append(json.loads(l))
        except ValueError: pass
ev_por_id = {}
for e in sorted(eventos, key=lambda e: e.get('t', '')):
    ev_por_id.setdefault(e.get('id'), []).append(e)

notas = {}
propias = json.load(open(os.path.join(R, 'propias.json'), encoding='utf-8'))
for n in propias:
    src = next((os.path.join(R, 'procesadas', n['id'] + ext) for ext in ('.md',) if os.path.exists(os.path.join(R, 'procesadas', n['id'] + ext))), None)
    d = leer_md(src) if src else {'volanta': '', 'titulo': n['titulo'], 'bajada': n.get('bajada', ''), 'tipo': 'Noticia', 'palabras': len(re.findall(r'\w+', n.get('texto', ''))),
                                   'fotos': len(n.get('fotos', [])), 'citas': None, 'manual': None, 'sensible': [], 'md': None}
    d.update({'id': n['id'], 'p': n['p'], 'titulo': n['titulo'], 'estado': 'publicada', 'link': f"https://politicaresumida.com/#nota/{n['id']}", 'fecha': n.get('f')})
    notas[n['id']] = d

for carpeta, estado in (('entrada', 'revision'), ('entrada/en-espera', 'bloqueada')):
    base = os.path.join(R, carpeta)
    if not os.path.isdir(base): continue
    for f in sorted(os.listdir(base)):
        if not f.endswith('.md'): continue
        nid = os.path.splitext(f)[0]
        d = leer_md(os.path.join(base, f))
        d.update({'id': nid, 'estado': estado, 'link': None, 'archivo': f'{carpeta}/{f}'})
        notas[nid] = d

# etapas sin archivo (planificada / en redacción) que vienen solo de eventos
for nid, evs in ev_por_id.items():
    if nid and nid not in notas:
        ult = evs[-1]
        notas[nid] = {'id': nid, 'titulo': ult.get('titulo', nid), 'p': ult.get('p', ''), 'tipo': ult.get('tipo', 'Noticia'), 'estado': ult.get('etapa', 'planificada'),
                      'manual': None, 'sensible': [], 'md': None, 'link': None, 'palabras': None, 'fotos': None}

ORDEN = ['planificada', 'redaccion', 'revision', 'correccion', 'aprobada', 'bloqueada']
for nid, d in notas.items():
    evs = ev_por_id.get(nid, [])
    h = {}
    for e in evs:
        h.setdefault(e['etapa'], e['t'])
        if e.get('obs'): d.setdefault('obs', []).append({'t': e['t'], 'quien': e.get('quien', ''), 'texto': e['obs']})
    if nid in entrega: h['entrega'] = entrega[nid]
    if nid in publicacion: h['publicacion'] = publicacion[nid]
    if 'redaccion' in h: h.setdefault('inicio', h['redaccion'])
    d['horas'] = h
    # el estado de las notas que siguen abiertas lo puede refinar el último evento registrado
    if d['estado'] in ('revision',) and evs:
        ult = evs[-1]['etapa']
        if ult in ('correccion', 'aprobada', 'bloqueada'): d['estado'] = ult
    d['agente'] = agente_de(d.get('p'))
    if d.get('manual'):
        d['manual_pct'] = round(100 * sum(c['ok'] for c in d['manual']) / len(d['manual']))

# actividad: últimos commits
actividad = []
for bloque in git('log', '-80', '--name-only', '--format=@@%cI|%s').split('@@')[1:]:
    cab, *archivos = bloque.strip().split('\n')
    t, msg = cab.split('|', 1)
    archivos = [a for a in archivos if a.strip()]
    if 'tablero' in msg.lower() and all(a.startswith(('datos/', 'tablero/', 'herramientas/', '.github/', 'estado/agentes')) for a in archivos):
        continue
    quien = 'Claude' if msg.startswith(('Publicar', 'Herramienta', 'Dirección')) else ''
    nota = next((os.path.splitext(os.path.basename(a))[0] for a in archivos if re.match(r'(entrada|procesadas)/[^/]+\.(md|docx)$', a)), None)
    if not quien and nota and nota in notas and notas[nota].get('agente'):
        quien = next(a['nombre'] for a in cfg['agentes'] if a['id'] == notas[nota]['agente'])
    actividad.append({'t': t, 'msg': msg, 'quien': quien or 'Redacción', 'nota': nota})
for e in eventos:
    actividad.append({'t': e['t'], 'msg': f"{e['etapa']}: {e.get('titulo') or e.get('id')}", 'quien': e.get('quien', ''), 'nota': e.get('id'), 'evento': e['etapa']})
actividad.sort(key=lambda a: a['t'], reverse=True)

out = {'config': cfg, 'notas': sorted(notas.values(), key=lambda d: (d['horas'].get('publicacion') or d['horas'].get('entrega') or ''), reverse=True)[:400],
       'actividad': actividad[:120], 'eventos_registrados': len(eventos)}
os.makedirs(os.path.join(R, 'datos'), exist_ok=True)
with open(os.path.join(R, 'datos', 'tablero.json'), 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
print('notas', len(notas), 'actividad', len(actividad), 'eventos', len(eventos))
