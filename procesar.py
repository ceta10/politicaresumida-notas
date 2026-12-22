#!/usr/bin/env python3
"""Convierte los Word (.docx) y los textos (.md) de la carpeta entrada/ en notas del sitio.

Lee cada .docx de entrada/, arma la nota (título, bajada, fotos con epígrafe
y crédito, subtítulos, texto y fuentes), guarda las fotos en img/, actualiza
propias.json y mueve el Word a procesadas/. Si un Word no se puede leer, lo
mueve a errores/ con un .txt que explica el problema y termina con error.
"""
import datetime, glob, json, os, re, shutil, subprocess, sys, tempfile, unicodedata, urllib.request
from PIL import Image

RAIZ = os.path.dirname(os.path.abspath(__file__))
NOTAS = os.path.join(RAIZ, 'propias.json')

PAISES = {  # nombre en mayúsculas sin tildes -> nombre del sitio
    'ARGENTINA': 'Argentina', 'BOLIVIA': 'Bolivia', 'BRASIL': 'Brasil', 'CHILE': 'Chile',
    'COLOMBIA': 'Colombia', 'CUBA': 'Cuba', 'ECUADOR': 'Ecuador', 'EL SALVADOR': 'El Salvador',
    'GUATEMALA': 'Guatemala', 'MEXICO': 'México', 'PARAGUAY': 'Paraguay', 'PERU': 'Perú',
    'URUGUAY': 'Uruguay', 'VENEZUELA': 'Venezuela', 'ESTADOS UNIDOS': 'Estados Unidos',
    'EE.UU.': 'Estados Unidos', 'EEUU': 'Estados Unidos', 'ESPANA': 'España', 'ALEMANIA': 'Alemania',
    'ISRAEL': 'Israel', 'REINO UNIDO': 'Reino Unido', 'INGLATERRA': 'Reino Unido',
    'FRANCIA': 'Francia', 'IRAN': 'Irán', 'LIBANO': 'Líbano', 'SIRIA': 'Siria', 'ARABIA SAUDITA': 'Arabia Saudita',
}


def sin_tildes(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', sin_tildes(s).lower()).strip('-')[:60]


def limpiar(s):
    s = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', s)          # enlaces -> texto
    s = re.sub(r'\{[^}]*\}', '', s)                          # atributos {...}
    s = s.replace('**', '').replace('__', '')
    s = re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'\1', s)  # *itálica*
    s = re.sub(r'\\(.)', r'\1', s)                           # escapes de pandoc
    s = re.sub(r'\s*\n\s*', ' ', s)
    return s.strip()


def nombre_pais(s):
    k = sin_tildes(s).upper().strip()
    return PAISES.get(k, s.strip().title())


def seccion(pais, volanta):
    resto = [x.strip() for x in re.split(r'[·|]', volanta)[1:] if x.strip()]
    chicas = {'a', 'al', 'con', 'de', 'del', 'el', 'en', 'la', 'las', 'los', 'o', 'para', 'por', 'sin', 'y', 'e', 'u'}
    def frase(x):
        if not x.isupper(): return x
        ps = x.lower().split()
        return ' '.join(p if (k and p in chicas) else p.capitalize() for k, p in enumerate(ps))
    resto = [frase(x) for x in resto]
    return ' · '.join([pais] + resto)


def es_negrita(b):
    return bool(re.fullmatch(r'\*\*[^\n]+\*\*', b.strip()))


def imagen(b):
    m = re.match(r'!\[[^\]]*\]\(([^)\s]+)', b.strip()) or re.search(r'<img[^>]+src="([^"]+)"', b)
    return m.group(1) if m else None


def procesar(docx, previas):
    base = os.path.splitext(os.path.basename(docx))[0]
    nid = slug(base) or 'nota'
    tmp = tempfile.mkdtemp()
    fmt = ['-f', 'markdown'] if docx.lower().endswith('.md') else []
    extraer = [] if fmt else ['--extract-media=' + tmp]
    md = subprocess.run(['pandoc', docx] + fmt + ['-t', 'markdown-smart', '--wrap=none'] + extraer,
                        capture_output=True, text=True, check=True).stdout
    bloques = [b.strip() for b in re.split(r'\n\s*\n', md) if b.strip()]

    # Encabezado: volanta (PAÍS · SECCIÓN), título y bajada.
    i = 0
    volanta = limpiar(bloques[i]); i += 1
    if '·' not in volanta and '|' not in volanta:
        raise ValueError('El primer renglón tiene que ser la volanta: "PAÍS · SECCIÓN" (por ejemplo "REINO UNIDO · RELACIÓN CON EUROPA").')
    pais = nombre_pais(re.split(r'[·|]', volanta)[0])
    if i >= len(bloques):
        raise ValueError('Falta el título.')
    titulo = limpiar(re.sub(r'^#+\s*', '', bloques[i])); i += 1
    bajada = ''
    if i < len(bloques) and not imagen(bloques[i]) and not bloques[i].startswith('#'):
        bajada = limpiar(bloques[i]); i += 1
    autor = ''
    if i < len(bloques) and re.match(r'(por|escribe|firma)\s*:?\s+\S', limpiar(bloques[i]), re.I) and len(limpiar(bloques[i])) < 80:
        autor = re.sub(r'^(por|escribe|firma)\s*:?\s+', '', limpiar(bloques[i]), flags=re.I); i += 1

    fotos, partes, fuentes, en_30 = [], [], [], []
    en_fuentes = False
    while i < len(bloques):
        b = bloques[i]; i += 1
        t = limpiar(re.sub(r'^#+\s*', '', b))
        if not en_fuentes and not en_30 and re.fullmatch(r'en\s+30\s+segundos\s*:?', sin_tildes(t).lower()):
            while i < len(bloques):
                sig = bloques[i]
                if re.fullmatch(r'[-*_]{3,}', sig.strip()):
                    i += 1
                    break
                if imagen(sig) or sig.startswith('#'):
                    break
                st = limpiar(re.sub(r'^#+\s*', '', sig))
                if re.fullmatch(r'(fuentes( consultadas)?|fuentes y referencias)\s*:?', sin_tildes(st).lower()):
                    break
                lineas_sig = [l for l in sig.split('\n') if l.strip()]
                es_lista = bool(lineas_sig) and bool(re.match(r'^\s*([•\-*]|\d+[.)])\s+', lineas_sig[0]))
                if es_lista:
                    for linea in lineas_sig:
                        if re.match(r'^\s*([•\-*]|\d+[.)])\s+', linea):
                            item = limpiar(re.sub(r'^\s*([•\-*]|\d+[.)])\s+', '', linea))
                            if item:
                                en_30.append(item)
                        elif en_30:
                            cont = limpiar(linea)
                            if cont:
                                en_30[-1] = en_30[-1] + ' ' + cont
                    i += 1
                elif not en_30:
                    if es_negrita(sig) and len(st) < 90:
                        break
                    if st:
                        en_30.append(st)
                    i += 1
                    if i < len(bloques) and re.fullmatch(r'[-*_]{3,}', bloques[i].strip()):
                        i += 1
                    break
                else:
                    break
            continue
        if re.fullmatch(r'(fuentes( consultadas)?|fuentes y referencias)\s*:?', sin_tildes(t).lower()):
            en_fuentes = True; continue
        if en_fuentes:
            for linea in b.split('\n'):
                linea = limpiar(re.sub(r'^\s*([•\-*]|\d+[.)])\s*', '', linea))
                if linea: fuentes.append(linea)
            continue
        src = imagen(b)
        if src:
            epi = cred = ''
            if i < len(bloques) and not imagen(bloques[i]) and not bloques[i].startswith('#'):
                epi = limpiar(bloques[i]); i += 1
            if i < len(bloques) and re.match(r'(foto|imagen|crédito|credito)\b', sin_tildes(limpiar(bloques[i])).lower()):
                cred = limpiar(bloques[i]); i += 1
            if not cred and re.search(r'\b(foto|wikimedia|licencia|CC BY)\b', epi, re.I) and re.match(r'(foto|imagen)', epi, re.I):
                epi, cred = '', epi
            if re.match(r'https?://', src):
                req = urllib.request.Request(src, headers={'User-Agent': 'PoliticaResumida/1.0 (https://politicaresumida.com)'})
                archivo = os.path.join(tmp, f'web-{len(fotos)}')
                with urllib.request.urlopen(req, timeout=60) as r, open(archivo, 'wb') as out:
                    out.write(r.read())
                src = archivo
            im = Image.open(src if os.path.isabs(src) else os.path.join(tmp, src))
            if im.mode in ('RGBA', 'LA', 'P'):
                im = im.convert('RGBA'); fondo = Image.new('RGB', im.size, 'white'); fondo.paste(im, mask=im.split()[3]); im = fondo
            else:
                im = im.convert('RGB')
            w, h = im.size
            im.thumbnail((1400, 1400))
            nombre = f'img/{nid}-{len(fotos)+1}.jpg'
            im.save(os.path.join(RAIZ, nombre), quality=80, optimize=True, progressive=True)
            fotos.append({'src': nombre, 'epi': epi, 'cred': cred, 'vertical': h > w * 1.15})
            partes.append(f'[[foto:{len(fotos)-1}]]')
            continue
        if b.startswith('#') or (es_negrita(b) and len(t) < 90):
            partes.append('## ' + t); continue
        if t: partes.append(t)

    texto = [p for p in partes if not p.startswith('[[')]
    if not titulo or len(' '.join(texto).split()) < 80:
        raise ValueError('La nota quedó sin título o casi sin texto. Revisá que el Word tenga volanta, título, bajada y párrafos.')

    previa = next((n for n in previas if n['id'] == nid), None)
    hoy = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=3)).strftime('%Y-%m-%d')
    nota = {'id': nid, 'p': pais, 'f': previa['f'] if previa else hoy, 'seccion': seccion(pais, volanta),
            'titulo': titulo, 'bajada': bajada, 'autor': autor, 'fotos': fotos, 'texto': '\n\n'.join(partes), 'fuentes': fuentes}
    if en_30:
        nota['en_30_segundos'] = en_30
    return nota


def _notas_en_entrada():
    return sorted(glob.glob(os.path.join(RAIZ, 'entrada', '*.docx')) + glob.glob(os.path.join(RAIZ, 'entrada', '*.md')))


def _retener_entrada(motivo):
    """Saca de entrada/ las notas que no pudieron pasar el control y las deja en entrada/en-espera/."""
    destino = os.path.join(RAIZ, 'entrada', 'en-espera')
    os.makedirs(destino, exist_ok=True)
    for archivo in _notas_en_entrada():
        nombre = os.path.basename(archivo)
        try:
            shutil.move(archivo, os.path.join(destino, nombre))
            with open(os.path.join(destino, nombre + '.txt'), 'w', encoding='utf-8') as f:
                f.write(f'No se publicó {nombre}: el control de fotos repetidas no pudo revisarla.\n\n- {motivo}\n\n'
                        'Revisá a mano que sus fotos no estén repetidas y, si está bien, volvé a subir la nota a la carpeta entrada.\n')
            print(f'EN ESPERA {nombre}: {motivo} -> entrada/en-espera/')
        except Exception as e:
            print(f'ERROR: no se pudo mover {nombre} a entrada/en-espera/: {e}')


def revisar_fotos_repetidas():
    """Antes de publicar, frena las notas de entrada/ con fotos repetidas (van a errores/).
    Si el control no puede correr o falla, las notas que sigan en entrada/ pasan a
    entrada/en-espera/ y no se publican sin revisión (desde el 22/12/2026)."""
    if not _notas_en_entrada():
        return
    motivo = None
    try:
        ruta = os.path.join(RAIZ, 'herramientas', 'revisar_fotos_entrada.py')
        if not os.path.exists(ruta):
            motivo = 'falta herramientas/revisar_fotos_entrada.py'
        else:
            r = subprocess.run([sys.executable, ruta, '--raiz', RAIZ], timeout=900)
            if r.returncode != 0:
                motivo = f'el control de fotos repetidas terminó con código {r.returncode}'
    except Exception as e:
        motivo = f'el control de fotos repetidas no pudo correr ({e})'
    if motivo and _notas_en_entrada():
        print(f'AVISO: {motivo}; las notas de entrada/ pasan a entrada/en-espera/ para revisión.')
        _retener_entrada(motivo)


def main():
    revisar_fotos_repetidas()
    notas = json.load(open(NOTAS, encoding='utf-8')) if os.path.exists(NOTAS) else []
    os.makedirs(os.path.join(RAIZ, 'img'), exist_ok=True)
    errores = 0
    archivos = glob.glob(os.path.join(RAIZ, 'entrada', '*.docx')) + glob.glob(os.path.join(RAIZ, 'entrada', '*.md'))
    for docx in sorted(archivos):
        nombre = os.path.basename(docx)
        try:
            n = procesar(docx, notas)
        except Exception as e:
            errores += 1
            os.makedirs(os.path.join(RAIZ, 'errores'), exist_ok=True)
            shutil.move(docx, os.path.join(RAIZ, 'errores', nombre))
            with open(os.path.join(RAIZ, 'errores', nombre + '.txt'), 'w', encoding='utf-8') as f:
                f.write(f'No se pudo publicar {nombre}.\n\nMotivo: {e}\n\nCorregí el archivo y volvé a subirlo a la carpeta entrada.\n')
            print(f'ERROR {nombre}: {e}')
            continue
        notas = [x for x in notas if x['id'] != n['id']]
        notas.insert(0, n)
        os.makedirs(os.path.join(RAIZ, 'procesadas'), exist_ok=True)
        shutil.move(docx, os.path.join(RAIZ, 'procesadas', nombre))
        for viejo in glob.glob(os.path.join(RAIZ, 'errores', nombre + '*')):
            os.remove(viejo)
        print(f'OK {nombre} -> {n["p"]}: {n["titulo"]} ({len(n["fotos"])} fotos)')
    notas.sort(key=lambda x: x['f'], reverse=True)
    with open(NOTAS, 'w', encoding='utf-8') as f:
        json.dump(notas, f, ensure_ascii=False, indent=1)
    sys.exit(1 if errores else 0)


if __name__ == '__main__':
    main()
