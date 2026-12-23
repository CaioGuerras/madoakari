"""Gera telas/contorno.js: o desenho do mapa, em casa, sem pedir nada a serviço de mapa.

Fonte: Natural Earth (domínio público), dois arquivos .geojson:
  ne_10m_admin_1_states_provinces_lakes  (estados do Brasil)
  ne_50m_admin_0_countries_lakes         (os outros países, mais simples)
Uso: python3 -I contorno.py PASTA_DOS_GEOJSON SAIDA.js

Cada divisa é simplificada uma vez só, para os vizinhos continuarem encostados. Sai em Mercator, 100 unidades por grau."""
import json
import math
import sys
from pathlib import Path

SUL, NORTE = -58, 80


def xy(p):
    lat = max(-85, min(85, p[1]))
    return p[0] * 100, -100 * math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def aneis(f):
    g = f["geometry"]
    for pol in g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]:
        yield from ([tuple(p[:2]) for p in a[:-1]] for a in pol)


def area(a):
    return abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(a, a[1:] + a[:1]))) / 2


def reduz(l, tol):
    """Douglas-Peucker, sem recursão."""
    fica, pilha = {0, len(l) - 1}, [(0, len(l) - 1)]
    while pilha:
        i, j = pilha.pop()
        (x1, y1), (x2, y2) = l[i], l[j]
        dx, dy = x2 - x1, y2 - y1
        d2, pior, k = dx * dx + dy * dy, tol * tol, None
        for m in range(i + 1, j):
            px, py = l[m][0] - x1, l[m][1] - y1
            t = max(0, min(1, (px * dx + py * dy) / d2)) if d2 else 0
            e = (px - t * dx) ** 2 + (py - t * dy) ** 2
            if e > pior:
                pior, k = e, m
        if k is not None:
            fica.add(k)
            pilha += [(i, k), (k, j)]
    return [l[i] for i in sorted(fica)]


def simplifica(feicoes, tol, menor):
    """{nome: [anel já em Mercator e simplificado]}, com as divisas comuns iguais dos dois lados."""
    todos = {n: [a for a in map(list, l) if len(a) > 3] for n, l in feicoes.items()}
    viz = {}
    for l in todos.values():
        for a in l:
            for i, p in enumerate(a):
                viz.setdefault(p, set()).update((a[i - 1], a[(i + 1) % len(a)]))
    feito, r = {}, {}
    for n, l in todos.items():
        for a in l:
            nos = [i for i, p in enumerate(a) if len(viz[p]) != 2]
            if not nos:      # ilha: dois nós quaisquer, longe um do outro
                i = a.index(min(a))
                nos = sorted({i, max(range(len(a)), key=lambda k: math.dist(a[k], a[i]))})
            a, nos = a[nos[0]:] + a[:nos[0]], [i - nos[0] for i in nos] + [len(a)]
            saida = []
            for i, j in zip(nos, nos[1:]):
                arco = tuple((a + a[:1])[i:j + 1])
                chave = min(arco, arco[::-1])
                if chave not in feito:
                    feito[chave] = reduz([xy(p) for p in chave], tol)
                parte = feito[chave] if chave == arco else feito[chave][::-1]
                saida += parte[:-1]
            if len(saida) > 2 and area(saida) >= menor:
                r.setdefault(n, []).append(saida)
    return r


def traco(aneis_):
    """Caminho de SVG em números inteiros, cada ponto contado a partir do anterior."""
    s, ax, ay = [], 0, 0
    for a in aneis_:
        pts = [(round(x), round(y)) for x, y in a]
        pts = [p for i, p in enumerate(pts) if p != pts[i - 1]]
        if len(pts) < 3:
            continue
        for i, (x, y) in enumerate(pts):
            dx, dy = x - ax, y - ay
            s.append(("m" if i == 0 else "l" if i == 1 else "" if dx < 0 else " ") + f"{dx}{'' if dy < 0 else ' '}{dy}")
            ax, ay = x, y
        s.append("z")
        ax, ay = pts[0]
    return "".join(s)


def meio(a):
    """Centro do anel (para a sigla do estado)."""
    ar = x = y = 0
    for (x1, y1), (x2, y2) in zip(a, a[1:] + a[:1]):
        c = x1 * y2 - x2 * y1
        ar, x, y = ar + c, x + (x1 + x2) * c, y + (y1 + y2) * c
    return [round(x / (3 * ar)), round(y / (3 * ar))]


def main(pasta, saida):
    le = lambda n: json.loads((Path(pasta) / n).read_text())["features"]
    brasil = {f["properties"]["postal"]: aneis(f) for f in le("ne_10m_admin_1_states_provinces_lakes.geojson") if f["properties"]["iso_a2"] == "BR"}
    mundo = {f["properties"]["ADMIN"]: [a for a in aneis(f) if SUL < sum(p[1] for p in a) / len(a) < NORTE]
             for f in le("ne_50m_admin_0_countries_lakes.geojson") if f["properties"]["ADMIN"] not in ("Brazil", "Antarctica")}
    ufs, paises = simplifica(brasil, 2, 3), simplifica(mundo, 20, 900)
    assert len(ufs) == 27
    estados = {n: [traco(l), *meio(max(l, key=area))] for n, l in sorted(ufs.items())}
    texto = ("// Gerado por ferramentas/contorno.py a partir do Natural Earth (domínio público). Não editar à mão.\n"
             f"export const ESTADOS = {json.dumps(estados, separators=(',', ':'))};\n"
             f"export const PAISES = {json.dumps(traco([a for l in paises.values() for a in l]))};\n")
    Path(saida).write_text(texto)
    print(len(texto) // 1024, "KB;", sum(len(a) for l in ufs.values() for a in l), "pontos no Brasil,", sum(len(a) for l in paises.values() for a in l), "no mundo")


if __name__ == "__main__":
    main(*sys.argv[1:])
