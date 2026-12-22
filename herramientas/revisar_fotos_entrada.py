#!/usr/bin/env python3
"""Frena notas de entrada/ que traen una foto ya publicada o repetida dentro de la misma tanda.

Se ejecuta ANTES de procesar.py. Para cada nota de entrada/ (.md o .docx):
  - obtiene sus fotos (descarga las URL o extrae las imágenes del Word);
  - las compara, con control_fotos.py, contra todas las fotos publicadas (propias.json + img/)
    y contra las fotos de las demás notas de entrada/.
Si una foto es la misma imagen que otra (igual, redimensionada, recomprimida o recortada),
la nota se mueve a errores/ con un .txt que explica qué foto se repite y en qué nota,
igual que hace procesar.py con las notas que no puede publicar.

Si la nota ya existe (mismo slug, corrección), no se compara con sus propias fotos publicadas,
porque esas se reemplazan al republicarla.

Seguridad (desde el 22/12/2026): si el control falla (dependencias, índice, comparación, etc.),
las notas de entrada/ NO se publican sin revisión: se mueven a entrada/en-espera/ con un .txt
que explica el motivo, para que la redacción las revise. Una nota cuyas fotos no se pueden
obtener o leer tampoco se publica sin revisión: también pasa a entrada/en-espera/.

Uso: python3 herramientas/revisar_fotos_entrada.py [--raiz RUTA]
"""
import glob, os, re, shutil, subprocess, sys, tempfile, traceback, urllib.parse, urllib.request, zipfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if '--raiz' in sys.argv:
    RAIZ = os.path.abspath(sys.argv[sys.argv.index('--raiz') + 1])
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)


def slug(s):
    import unicodedata
    s = ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')[:60]


def imagen(b):
    m = re.match(r'!\[[^\]]*\]\(([^)\s]+)', b.strip()) or re.search(r'<img[^>]+src="([^"]+)"', b)
    return m.group(1) if m else None


def fotos_de(archivo, tmp):
    """Devuelve la lista de rutas locales de las fotos de la nota, en orden."""
    rutas = []
    if archivo.lower().endswith('.docx'):
        salida = os.path.join(tmp, 'docx')
        subprocess.run(['pandoc', archivo, '-t', 'markdown-smart', '--wrap=none', '--extract-media=' + salida],
                       capture_output=True, text=True, check=True)
        with zipfile.ZipFile(archivo) as z:
            medios = sorted(n for n in z.namelist() if n.startswith('word/media/'))
        for n in medios:
            p = os.path.join(salida, n)
            if os.path.exists(p):
                rutas.append(p)
        return rutas
    md = subprocess.run(['pandoc', archivo, '-f', 'markdown', '-t', 'markdown-smart', '--wrap=none'],
                        capture_output=True, text=True, check=True).stdout
    for b in (b.strip() for b in re.split(r'\n\s*\n', md)):
        src = imagen(b) if b else None
        if not src:
            continue
        n = len(rutas)
        if re.match(r'https?://', src):
            local = ruta_local_del_repo(src)
            if local and os.path.exists(local):
                rutas.append(local)
                continue
            destino = os.path.join(tmp, f'web-{n}')
            req = urllib.request.Request(src, headers={'User-Agent': 'PoliticaResumida/1.0 (https://politicaresumida.com)'})
            with urllib.request.urlopen(req, timeout=60) as r, open(destino, 'wb') as out:
                out.write(r.read())
            rutas.append(destino)
        else:
            rutas.append(src if os.path.isabs(src) else os.path.join(os.path.dirname(archivo), src))
    return rutas


def ruta_local_del_repo(url):
    """Si la URL apunta a un archivo de este mismo repositorio, devuelve la copia local (evita la caché de GitHub)."""
    m = re.match(r'https?://raw\.githubusercontent\.com/[^/]+/politicaresumida-notas/[^/]+/(.+)$', url)
    if not m:
        m = re.match(r'https?://github\.com/[^/]+/politicaresumida-notas/(?:raw|blob)/[^/]+/(.+)$', url)
    if not m:
        return None
    return os.path.join(RAIZ, urllib.parse.unquote(m.group(1).split('?')[0]))


def a_errores(archivo, motivos):
    nombre = os.path.basename(archivo)
    os.makedirs(os.path.join(RAIZ, 'errores'), exist_ok=True)
    shutil.move(archivo, os.path.join(RAIZ, 'errores', nombre))
    with open(os.path.join(RAIZ, 'errores', nombre + '.txt'), 'w', encoding='utf-8') as f:
        f.write(f'No se pudo publicar {nombre}.\n\nMotivo: tiene fotos repetidas.\n\n' + '\n'.join(motivos) +
                '\n\nCambiá la foto repetida por otra distinta y volvé a subir la nota a la carpeta entrada.\n')


def a_espera(archivo, motivos):
    """Saca la nota de entrada/ y la deja en entrada/en-espera/ (no se publica) para revisión."""
    nombre = os.path.basename(archivo)
    destino = os.path.join(RAIZ, 'entrada', 'en-espera')
    os.makedirs(destino, exist_ok=True)
    shutil.move(archivo, os.path.join(destino, nombre))
    with open(os.path.join(destino, nombre + '.txt'), 'w', encoding='utf-8') as f:
        f.write(f'No se publicó {nombre}: el control de fotos repetidas no pudo revisarla.\n\n' +
                '\n'.join(motivos) +
                '\n\nRevisá a mano que sus fotos no estén repetidas y, si está bien, volvé a subir la nota a la carpeta entrada.\n')

def retener_por_falla(motivo):
    """Ante una falla técnica, mueve todas las notas de entrada/ a entrada/en-espera/."""
    entrada = os.path.join(RAIZ, 'entrada')
    archivos = sorted(glob.glob(os.path.join(entrada, '*.docx')) + glob.glob(os.path.join(entrada, '*.md')))
    for archivo in archivos:
        try:
            a_espera(archivo, ['- ' + motivo])
            print(f'EN ESPERA {os.path.basename(archivo)}: el control de fotos repetidas falló -> entrada/en-espera/')
        except Exception as e:
            print(f'ERROR: no se pudo mover {archivo} a entrada/en-espera/: {e}')
    return archivos


def main():
    entrada = os.path.join(RAIZ, 'entrada')
    archivos = sorted(glob.glob(os.path.join(entrada, '*.docx')) + glob.glob(os.path.join(entrada, '*.md')))
    if not archivos:
        print('Control de fotos repetidas: no hay notas en entrada/.')
        return 0
    try:
        import cv2, numpy  # noqa: F401
    except ImportError:
        # El flujo de publicación instala solo Pillow; se agregan numpy y opencv si faltan.
        print('Control de fotos repetidas: instalando numpy y opencv...')
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'numpy', 'opencv-python-headless'],
                       check=True, timeout=300)
    import control_fotos as cf
    cf.indexar(RAIZ)
    _, pub = cf.leer_indice()

    notas = []
    for archivo in archivos:
        nid = slug(os.path.splitext(os.path.basename(archivo))[0]) or 'nota'
        tmp = tempfile.mkdtemp()
        fotos = []
        problemas = []
        try:
            for i, p in enumerate(fotos_de(archivo, tmp)):
                try:
                    fotos.append({'n': i + 1, 'ruta': p, 'rasgos': cf.rasgos(p)})
                except Exception as e:
                    problemas.append(f'- No se pudo leer la foto {i + 1} ({p}): {e}')
        except Exception as e:
            problemas.append(f'- No se pudieron obtener las fotos de la nota: {e}')
        notas.append({'archivo': archivo, 'nid': nid, 'fotos': fotos, 'motivos': [], 'problemas': problemas})

    def repetida(a, b):
        est, inl, mad = cf.comparar_rasgos(a, b)
        return est.startswith('REPETIDA'), est, inl

    for k, nota in enumerate(notas):
        for f in nota['fotos']:
            for p in pub:
                if p['nota'] == nota['nid']:
                    continue  # republicación de la misma nota: sus fotos viejas se reemplazan
                ok, est, inl = repetida(f['rasgos'], p)
                if ok:
                    nota['motivos'].append(f'- La foto {f["n"]} es la misma imagen que la foto {p["foto"]} de la nota publicada '
                                           f'{p["nota"]} ({est}; coincidencias={inl}). Epígrafe publicado: {p.get("epigrafe", "")[:120]}')
            for j, otra in enumerate(notas):
                for g in otra['fotos']:
                    if otra is nota and g['n'] >= f['n']:
                        continue
                    if otra is not nota and j > k:
                        continue
                    ok, est, inl = repetida(f['rasgos'], g['rasgos'])
                    if ok:
                        if otra is nota:
                            nota['motivos'].append(f'- La foto {f["n"]} es la misma imagen que la foto {g["n"]} de esta misma nota ({est}).')
                        else:
                            nota['motivos'].append(f'- La foto {f["n"]} es la misma imagen que la foto {g["n"]} de la nota '
                                                   f'{os.path.basename(otra["archivo"])}, que también está en entrada/ ({est}).')
                            otra['motivos'].append(f'- La foto {g["n"]} es la misma imagen que la foto {f["n"]} de la nota '
                                                   f'{os.path.basename(nota["archivo"])}, que también está en entrada/ ({est}).')

    frenadas = 0
    espera = 0
    for nota in notas:
        nombre = os.path.basename(nota['archivo'])
        if not nota['motivos'] and nota['problemas']:
            espera += 1
            a_espera(nota['archivo'], nota['problemas'])
            print(f'EN ESPERA {nombre}: no se pudieron revisar sus fotos -> entrada/en-espera/')
            for m in nota['problemas']:
                print('   ' + m)
            continue
        if nota['motivos']:
            frenadas += 1
            a_errores(nota['archivo'], nota['motivos'])
            print(f'FRENADA {nombre}: foto repetida -> errores/')
            for m in nota['motivos']:
                print('   ' + m)
        else:
            print(f'OK {nombre}: ninguna foto repetida ({len(nota["fotos"])} fotos revisadas)')
    if frenadas:
        print(f'{frenadas} nota(s) frenada(s) por fotos repetidas. Mirá errores/.')
    if espera:
        print(f'{espera} nota(s) en entrada/en-espera/ porque no se pudieron revisar sus fotos.')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as e:
        traceback.print_exc()
        print(f'AVISO: el control de fotos repetidas falló ({e}); las notas de entrada/ pasan a entrada/en-espera/ para revisión.')
        try:
            retener_por_falla(f'Falla técnica del control de fotos repetidas: {e}')
        except Exception:
            traceback.print_exc()
        quedan = glob.glob(os.path.join(RAIZ, 'entrada', '*.docx')) + glob.glob(os.path.join(RAIZ, 'entrada', '*.md'))
        sys.exit(3 if quedan else 0)
