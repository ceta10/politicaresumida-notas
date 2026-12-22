#!/usr/bin/env python3
"""Control de fotos repetidas de Política Resumida.

Compara imágenes por contenido visual (no por archivo), así detecta también
copias redimensionadas, recomprimidas o recortadas.

Usos:
  python3 control_fotos.py indexar            -> regenera el listado/índice de fotos publicadas
  python3 control_fotos.py comparar FOTO [...] -> compara fotos nuevas contra las publicadas
  python3 control_fotos.py auditar            -> busca repeticiones entre las fotos ya publicadas

Opciones:
  --repo RUTA     repo de notas (por defecto /workspace/repo-prn)
  --actualizar    con 'comparar', vuelve a indexar antes desde el repo (git pull aparte)
  --sensibles     muestra también parecidos dudosos (mismo protagonista, otra foto)

Código de salida de 'comparar': 0 = ninguna repetida; 2 = al menos una repetida o recorte.
"""
import argparse, hashlib, json, os, sys, datetime
import numpy as np
from PIL import Image, ImageOps
import cv2

AQUI = os.path.dirname(os.path.abspath(__file__))
INDICE = os.path.join(AQUI, 'indice_fotos_publicadas.json')
DESC = os.path.join(AQUI, 'descriptores_orb.npz')
LISTADO = os.path.join(AQUI, 'listado_fotos_publicadas.csv')

# Umbrales calibrados el 22/12/2026 sobre las 600 fotos publicadas.
ORB_REPETIDA = 120     # coincidencias geométricas (inliers) a partir de las cuales es la misma imagen o un recorte
ORB_DUDOSA = 60        # entre 60 y 119: revisar a ojo (suele ser el mismo protagonista en otra foto)
MAD_IGUAL = 2.0        # diferencia media de grises 32x32 por debajo de esto: misma imagen (sin recorte)

orb = cv2.ORB_create(nfeatures=800)


def cargar(path):
    im = Image.open(path)
    im = ImageOps.exif_transpose(im).convert('L')
    return im


def gris32(im):
    return np.asarray(im.resize((32, 32), Image.LANCZOS), dtype=np.float32)


def dhash(im):
    a = np.asarray(im.resize((17, 16), Image.LANCZOS), dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    return ''.join('%x' % int(''.join('1' if b else '0' for b in bits[i:i + 4]), 2) for i in range(0, 256, 4))


def phash(im):
    a = np.asarray(im.resize((32, 32), Image.LANCZOS), dtype=np.float32)
    d = cv2.dct(a)[:8, :8]
    bits = (d > np.median(d[1:])).flatten()
    return ''.join('%x' % int(''.join('1' if b else '0' for b in bits[i:i + 4]), 2) for i in range(0, 64, 4))


def rasgos(path):
    im = cargar(path)
    g = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if g is None:
        g = np.asarray(im)
    s = 640 / max(g.shape)
    if s < 1:
        g = cv2.resize(g, None, fx=s, fy=s)
    kp, des = orb.detectAndCompute(g, None)
    pts = np.float32([k.pt for k in kp]) if kp else np.zeros((0, 2), np.float32)
    md5 = hashlib.md5(open(path, 'rb').read()).hexdigest()
    return {'ancho': im.size[0], 'alto': im.size[1], 'md5': md5, 'dhash': dhash(im), 'phash': phash(im),
            'g32': gris32(im), 'pts': pts, 'des': des}


def comparar_rasgos(a, b):
    inl = 0
    if a['des'] is not None and b['des'] is not None and len(a['des']) >= 2 and len(b['des']) >= 2:
        bf = cv2.BFMatcher(cv2.NORM_HAMMING)
        m = bf.knnMatch(a['des'], b['des'], k=2)
        good = [x for x, y in (mm for mm in m if len(mm) == 2) if x.distance < 0.75 * y.distance]
        if len(good) >= 8:
            src = a['pts'][[x.queryIdx for x in good]].reshape(-1, 1, 2)
            dst = b['pts'][[x.trainIdx for x in good]].reshape(-1, 1, 2)
            H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
            inl = int(mask.sum()) if mask is not None else 0
    mad = float(np.abs(a['g32'] - b['g32']).mean())
    if a['md5'] == b['md5']:
        estado = 'REPETIDA (archivo idéntico)'
    elif inl >= ORB_REPETIDA or mad < MAD_IGUAL:
        estado = 'REPETIDA (misma imagen, redimensionada o recortada)'
    elif inl >= ORB_DUDOSA:
        estado = 'DUDOSA (revisar a ojo)'
    else:
        estado = 'distinta'
    return estado, inl, round(mad, 2)


def indexar(repo):
    notas = json.load(open(os.path.join(repo, 'propias.json'), encoding='utf-8'))
    items, pts, des, g32 = [], [], [], []
    for n in notas:
        for i, f in enumerate(n.get('fotos', [])):
            p = os.path.join(repo, f['src'])
            if not os.path.exists(p):
                print('AVISO: falta', p); continue
            r = rasgos(p)
            items.append({'clave': f"{n['id']}#{i + 1}", 'nota': n['id'], 'foto': i + 1, 'fecha': n.get('f'),
                          'archivo': f['src'], 'ancho': r['ancho'], 'alto': r['alto'],
                          'orientacion': 'vertical' if f.get('vertical') else 'horizontal',
                          'md5': r['md5'], 'dhash': r['dhash'], 'phash': r['phash'],
                          'epigrafe': f.get('epi', ''), 'credito': f.get('cred', '')})
            pts.append(r['pts']); des.append(r['des'] if r['des'] is not None else np.zeros((0, 32), np.uint8)); g32.append(r['g32'])
    json.dump({'generado': datetime.datetime.now().isoformat(timespec='seconds'), 'repo': repo, 'fotos': items},
              open(INDICE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    np.savez_compressed(DESC, **{f'p{i}': pts[i] for i in range(len(pts))},
                       **{f'd{i}': des[i] for i in range(len(des))}, g=np.stack(g32))
    import csv
    with open(LISTADO, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['nota', 'foto', 'fecha', 'archivo', 'ancho', 'alto', 'orientacion', 'md5', 'dhash', 'phash', 'epigrafe', 'credito'])
        for it in items:
            w.writerow([it['nota'], it['foto'], it['fecha'], it['archivo'], it['ancho'], it['alto'], it['orientacion'],
                        it['md5'], it['dhash'], it['phash'], it['epigrafe'], it['credito']])
    print(f'Índice generado: {len(items)} fotos publicadas de {len(notas)} notas.')
    print(' ', INDICE); print(' ', LISTADO); print(' ', DESC)
    return items


def leer_indice():
    idx = json.load(open(INDICE, encoding='utf-8'))
    z = np.load(DESC)
    out = []
    for i, it in enumerate(idx['fotos']):
        out.append({**it, 'pts': z[f'p{i}'], 'des': z[f'd{i}'], 'g32': z['g'][i]})
    return idx, out


def comparar(fotos, sensibles=False):
    idx, pub = leer_indice()
    print(f"Índice: {len(pub)} fotos publicadas (generado {idx['generado']})")
    repetidas = 0
    nuevas = []
    for f in fotos:
        r = rasgos(f)
        nuevas.append((f, r))
        res = []
        for p in pub:
            est, inl, mad = comparar_rasgos(r, p)
            if est != 'distinta':
                res.append((est, inl, mad, p))
        # también contra otras fotos nuevas pasadas en la misma llamada
        for f2, r2 in nuevas[:-1]:
            est, inl, mad = comparar_rasgos(r, r2)
            if est != 'distinta':
                res.append((est, inl, mad, {'clave': 'foto nueva ' + f2, 'epigrafe': '', 'fecha': ''}))
        res.sort(key=lambda x: (-x[0].startswith('REPETIDA'), -x[1]))
        rep = [x for x in res if x[0].startswith('REPETIDA')]
        dud = [x for x in res if x[0].startswith('DUDOSA')]
        if rep:
            repetidas += 1
            print(f'\n✗ {f}: REPETIDA')
        else:
            print(f'\n✓ {f}: no coincide con ninguna foto publicada')
        for est, inl, mad, p in rep:
            print(f"    - {p['clave']} ({p.get('fecha') or ''}) coincidencias={inl} dif.gris={mad} | {p['epigrafe'][:90]}")
        if dud and (sensibles or not rep):
            for est, inl, mad, p in dud[:5]:
                print(f"    ? dudosa: {p['clave']} coincidencias={inl} dif.gris={mad} | {p['epigrafe'][:90]}")
    return 2 if repetidas else 0


def auditar(sensibles=False):
    idx, pub = leer_indice()
    pares = []
    for x in range(len(pub)):
        for y in range(x + 1, len(pub)):
            est, inl, mad = comparar_rasgos(pub[x], pub[y])
            if est.startswith('REPETIDA') or (sensibles and est.startswith('DUDOSA')):
                pares.append((est, inl, mad, pub[x]['clave'], pub[y]['clave']))
    pares.sort(key=lambda p: -p[1])
    salida = os.path.join(AQUI, 'auditoria_repeticiones.txt')
    with open(salida, 'w', encoding='utf-8') as fh:
        fh.write(f"Auditoría {datetime.datetime.now().isoformat(timespec='seconds')} - índice {idx['generado']} - {len(pub)} fotos\n")
        for p in pares:
            fh.write(f'{p[0]} | coincidencias={p[1]} | dif.gris={p[2]} | {p[3]} | {p[4]}\n')
    for p in pares:
        print(p[0], p[1], p[2], p[3], '<->', p[4])
    print(f'{len(pares)} pares. Guardado en {salida}')


def main():
    ap = argparse.ArgumentParser(description='Control de fotos repetidas')
    ap.add_argument('accion', choices=['indexar', 'comparar', 'auditar'])
    ap.add_argument('fotos', nargs='*')
    ap.add_argument('--repo', default='/workspace/repo-prn')
    ap.add_argument('--actualizar', action='store_true')
    ap.add_argument('--sensibles', action='store_true')
    a = ap.parse_args()
    if a.accion == 'indexar' or a.actualizar or not os.path.exists(INDICE):
        indexar(a.repo)
        if a.accion == 'indexar':
            return 0
    if a.accion == 'comparar':
        if not a.fotos:
            ap.error('pasá al menos una foto')
        return comparar(a.fotos, a.sensibles)
    auditar(a.sensibles)
    return 0


if __name__ == '__main__':
    sys.exit(main())
