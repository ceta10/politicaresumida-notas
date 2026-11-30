"""Tablero de control de Política Resumida: lee el repo de notas y resume lo publicado y lo pendiente."""
import json, subprocess, os, collections, datetime as dt
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
subprocess.run(['git', '-C', R, 'pull', '-q'], capture_output=True)
notas = json.load(open(f'{R}/propias.json'))
METAS = [('Argentina', ['Argentina']), ('España', ['España']), ('Israel', ['Israel']), ('Estados Unidos', ['Estados Unidos']),
         ('Resto de Medio Oriente', ['Irán', 'Líbano', 'Siria', 'Arabia Saudita']), ('Chile', ['Chile']), ('Uruguay', ['Uruguay']), ('Alemania', ['Alemania'])]
# hora de publicación = commit que agregó el archivo a procesadas/
pub = {}
log = subprocess.run(['git', '-C', R, 'log', '--diff-filter=A', '--name-only', '--format=@%ct', '--', 'procesadas/'], capture_output=True, text=True).stdout
t = None
for l in log.splitlines():
    if l.startswith('@'): t = int(l[1:])
    elif l.strip(): pub.setdefault(os.path.splitext(os.path.basename(l))[0], t)
ahora = dt.datetime.now(dt.timezone.utc).timestamp()
c = collections.Counter(n['p'] for n in notas)
print('## Metas')
tot = 0
for s, ps in METAS:
    k = sum(c[p] for p in ps); tot += min(k, 16)
    print(f'{s}|{k}|{max(0,16-k)}')
print(f'TOTAL|{tot}|{128-tot}')
otras = {p: v for p, v in c.items() if p not in sum([m[1] for m in METAS], [])}
print('OTRAS', otras)
print('## Pendientes')
for f in sorted(os.listdir(f'{R}/entrada')):
    if f.endswith(('.md', '.docx')): print(f)
for sub in ('en-espera',):
    d = f'{R}/entrada/{sub}'
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.endswith(('.md', '.docx')): print(f'{sub}/{f}')
print('## Ultimas')
ult = sorted(notas, key=lambda n: pub.get(n['id'], 0), reverse=True)[:10]
for n in ult:
    h = (ahora - pub[n['id']]) / 3600 if n['id'] in pub else None
    print(f"{n['p']}|{n['titulo'][:90]}|{'%.0f h' % h if h is not None else '?'}")
