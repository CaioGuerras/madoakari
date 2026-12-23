"""Desenha os cartazes das obras inventadas da demonstração. Só é preciso rodar para mudar um desenho.

    pip install playwright && playwright install chromium      (e o cwebp, do pacote webp)
    python3 demo/desenhar.py [nome da capa]

Cada cena é uma função que recebe a largura: 600 dá o cartaz (com título) e 1600 dá o fundo (sem título)."""
import math
import os
import random
import subprocess
import sys

AQUI = os.path.dirname(os.path.realpath(__file__))
A = 900      # altura das duas versões


def grade(nome, *cores, x2=0, y2=1):
    paradas = "".join(f'<stop offset="{i / (len(cores) - 1):.3f}" stop-color="{c}"/>' for i, c in enumerate(cores))
    return f'<linearGradient id="{nome}" x1="0" y1="0" x2="{x2}" y2="{y2}">{paradas}</linearGradient>'


def halo(nome, cor, forca=.9):
    return f'<radialGradient id="{nome}"><stop offset="0" stop-color="{cor}" stop-opacity="{forca}"/><stop offset="1" stop-color="{cor}" stop-opacity="0"/></radialGradient>'


def ret(x, y, l, a, cor, **k):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{l:.1f}" height="{a:.1f}" fill="{cor}" {_a(k)}/>'


def roda(x, y, r, cor, **k):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{cor}" {_a(k)}/>'


def forma(pontos, cor, **k):
    return f'<path d="{pontos}" fill="{cor}" {_a(k)}/>'


def risco(pontos, cor, largura, **k):
    return f'<path d="{pontos}" fill="none" stroke="{cor}" stroke-width="{largura}" stroke-linecap="round" stroke-linejoin="round" {_a(k)}/>'


def _a(k):
    return " ".join(f'{n.replace("_", "-")}="{v}"' for n, v in k.items())


def estrelas(l, n, ate, cor="#fff", semente=1):
    s = random.Random(semente)
    return "".join(roda(s.uniform(0, l), s.uniform(0, ate), s.choice((1, 1.4, 1.8, 2.6)), cor, opacity=round(s.uniform(.25, .95), 2)) for _ in range(int(n * l / 600)))


def serra(l, base, alto, passo, cor, semente, macio=False):
    """Recorte de montanha (pontudo) ou de duna e colina (macio)."""
    s, x, p = random.Random(semente), -passo, []
    while x < l + 2 * passo:
        p.append((x, base - s.uniform(.25, 1) * alto))
        x += passo * s.uniform(.7, 1.3)
    if macio:
        d = f"M{p[0][0]:.0f},{p[0][1]:.0f}" + "".join(f" Q{a[0]:.0f},{a[1]:.0f} {(a[0] + b[0]) / 2:.0f},{(a[1] + b[1]) / 2:.0f}" for a, b in zip(p, p[1:]))
    else:
        d = "M" + " L".join(f"{a:.0f},{b:.0f}" for a, b in p)
    return forma(f"{d} L{l + 300},{A} L-300,{A} Z", cor)


def ondas(l, y, alto, comp, cor, fase=0):
    d = f"M{-comp + fase:.0f},{y}"
    x = -comp + fase
    while x < l + comp:
        d += f" q{comp / 4:.0f},{-alto} {comp / 2:.0f},0 t{comp / 2:.0f},0"
        x += comp
    return forma(f"{d} L{l + comp * 2},{A} L{-comp * 2},{A} Z", cor)


def farol(l):
    c = l / 2 + (70 if l == 600 else 260)
    neve = random.Random(4)
    return (grade("ceu", "#0d2436", "#1f5a6b", "#86b7ad"), "".join((
        ret(0, 0, l, A, "url(#ceu)"), estrelas(l, 40, 320),
        forma(f"M{c},300 L{c - 1500},90 L{c - 1500},420 Z", "#ffe7a8", opacity=.26), forma(f"M{c},300 L{c - 1500},190 L{c - 1500},340 Z", "#fff3cf", opacity=.32),
        forma(f"M{c},300 L{c + 1500},120 L{c + 1500},400 Z", "#ffe7a8", opacity=.14),
        serra(l, 640, 90, 150, "#17404f", 3), ret(0, 640, l, 260, "#0f3342"), ondas(l, 670, 9, 90, "#134151"), ondas(l, 720, 10, 120, "#0d3040", 40),
        forma(f"M{c - 330},{A} Q{c - 200},690 {c - 60},664 L{c + 90},660 Q{c + 260},700 {c + 420},{A} Z", "#e9f1ee"),
        forma(f"M{c - 330},{A} Q{c - 170},760 {c + 10},740 Q{c + 200},760 {c + 420},{A} Z", "#c4d9d6"),
        forma(f"M{c - 34},340 L{c + 34},340 L{c + 54},690 L{c - 54},690 Z", "#f4f1ea"), forma(f"M{c},340 L{c + 34},340 L{c + 54},690 L{c},690 Z", "#cfd9d8"),
        forma(f"M{c - 40},430 L{c + 40},430 L{c + 44},498 L{c - 44},498 Z", "#c8463c"), forma(f"M{c - 47},565 L{c + 47},565 L{c + 51},635 L{c - 51},635 Z", "#c8463c"),
        ret(c - 46, 326, 92, 16, "#24323a"), ret(c - 26, 276, 52, 50, "#fff0bd"), roda(c, 300, 90, "url(#luz)"), forma(f"M{c - 34},278 L{c},240 L{c + 34},278 Z", "#c8463c"),
        ret(c - 9, 650, 18, 38, "#24323a"), "".join(roda(neve.uniform(0, l), neve.uniform(0, A), neve.uniform(1.5, 4.5), "#fff", opacity=.75) for _ in range(int(l / 8))))) , halo("luz", "#fff4cc"))


def vizinhos(l):
    c, cores = l / 2, ("#d99a2b", "#2f7f79", "#c4513f", "#6b5a8e", "#3f6fa3")
    p = [ret(0, 0, l, A, "#f0d9b5"), ret(0, 560, l, 340, "#a8643f"), ret(0, 552, l, 12, "#7c452a")]
    for i in range(-3, 4):
        x, cor = c + i * 230 - 85, cores[(i + 6) % 5]
        p += [ret(x - 12, 218, 194, 342, "#7c452a"), ret(x, 230, 170, 330, cor), ret(x + 22, 262, 126, 104, "#000", opacity=.13), ret(x + 22, 392, 126, 140, "#000", opacity=.13),
              roda(x + 148, 402, 8, "#f7dc93"), roda(x + 85, 246, 5, "#1f1a17")]
        p.append(f'<text x="{x + 85}" y="204" font-family="Jost" font-weight="600" font-size="30" text-anchor="middle" fill="#7c452a">{302 + i}</text>')
    p += [ret(c - 85, 230, 170, 330, "#2b2433"), forma(f"M{c - 85},230 L{c - 30},256 L{c - 30},590 L{c - 85},560 Z", "#2f7f79"), ret(c - 30, 230, 115, 330, "#ffdf8f"),
          forma(f"M{c - 30},560 L{c + 85},560 L{c + 190},760 L{c - 90},760 Z", "#ffdf8f", opacity=.5),
          roda(c + 24, 372, 27, "#2b2433"), forma(f"M{c - 16},560 Q{c - 20},408 {c + 24},404 Q{c + 68},408 {c + 64},560 Z", "#2b2433"),
          ret(c - 92, 610, 184, 34, "#5d3220", rx=4), forma(f"M{c + 128},640 q-4,-52 26,-58 l2,-18 l12,12 h12 l12,-12 l2,22 q22,40 4,54 Z", "#1f1a17"), risco(f"M{c + 200},636 q34,-6 22,-44", "#1f1a17", 9)]
    return "", "".join(p)


def rota9(l):
    c, h = l / 2, 520
    faixas = "".join(ret(c - 190, h - 6 - i * 34, 380, 8 + i * 1.5, "#ff8a4c" if i < 3 else "#ffa35a") for i in range(0))
    return grade("ceu", "#3b1f56", "#b43f63", "#ff8b4a", "#ffd07a"), "".join((
        ret(0, 0, l, h, "url(#ceu)"), roda(c, h - 70, 170, "#ffe9a6"), "".join(ret(c - 180, h - 40 - i * 36, 360, 14 - i * 2.6, "#ff9a52") for i in range(5)), faixas,
        serra(l, h + 10, 120, 210, "#5a2450", 8), ret(0, h, l, A - h, "#2c1533"),
        forma(f"M{c - 9},{h} L{c + 9},{h} L{c + 330},{A} L{c - 330},{A} Z", "#1a0d21"), risco(f"M{c - 10},{h} L{c - 318},{A}", "#ffd07a", 4, opacity=.7), risco(f"M{c + 10},{h} L{c + 318},{A}", "#ffd07a", 4, opacity=.7),
        "".join(forma(f"M{c - w},{y} L{c + w},{y} L{c + w * 1.35},{y + a} L{c - w * 1.35},{y + a} Z", "#ffd07a") for y, a, w in ((548, 14, 1.4), (582, 24, 2.6), (632, 40, 4.6), (712, 66, 8), (832, 90, 13))),
        ret(c + 168, 470, 9, 260, "#140a1a"), forma(f"M{c + 112},392 q60,-26 120,0 q22,66 -60,118 q-82,-52 -60,-118 Z", "#f6efe2"), forma(f"M{c + 122},402 q50,-20 100,0 q16,54 -50,96 q-66,-42 -50,-96 Z", "#2c1533"),
        f'<text x="{c + 172}" y="476" font-family="Jost" font-weight="800" font-size="76" text-anchor="middle" fill="#f6efe2">9</text>',
        forma(f"M{c - 250},{h + 90} v-120 q0,-16 14,-16 t14,16 v50 h22 v-34 q0,-12 11,-12 t11,12 v44 q0,16 -16,16 h-28 v44 Z", "#140a1a")))


def cozinha(l):
    c = l / 2
    azul = "".join(ret(x, y, 56, 56, "#1d3a5c" if (x // 60 + y // 60) % 2 else "#214266", rx=3) for x in range(0, int(l), 60) for y in range(60, 540, 60))
    vapor = "".join(risco(f"M{c + d},{430 - i * 10} q-26,-44 0,-84 t0,-84", "#fff", 7, opacity=.28) for i, d in enumerate((-64, -14, 38)))
    return halo("luz", "#ffcf6e", .75), "".join((
        ret(0, 0, l, A, "#162d4a"), azul, ret(c - 235, 120, 180, 230, "#0c1a2f"), roda(c - 130, 205, 40, "#f6edcf"), roda(c - 112, 194, 36, "#0c1a2f"), estrelas(0, 0, 0), ret(c - 149, 120, 8, 230, "#e8dcc3"), ret(c - 235, 232, 180, 8, "#e8dcc3"),
        f'<rect x="{c - 235}" y="120" width="180" height="230" fill="none" stroke="#e8dcc3" stroke-width="10"/>',
        roda(c + 95, 250, 330, "url(#luz)"), ret(c + 92, 0, 6, 170, "#0c1a2f"), forma(f"M{c + 20},236 Q{c + 26},166 {c + 95},162 Q{c + 164},166 {c + 170},236 Z", "#e2583e"), forma(f"M{c + 58},236 a37,30 0 0 0 74,0 Z", "#fff1c4"),
        vapor, ret(0, 600, l, 26, "#e8dcc3"), ret(0, 626, l, 274, "#0f2036"), ret(c - 210, 574, 420, 26, "#0c1a2f", rx=6),
        "".join(forma(f"M{c + d},574 q-11,-18 0,-40 q11,22 0,40 Z", "#5cc7ff") for d in range(-110, 111, 44)),
        forma(f"M{c - 172},436 H{c + 172} V500 Q{c + 160},536 {c + 110},536 H{c - 110} Q{c - 160},536 {c - 172},500 Z", "#e2583e"), ret(c - 184, 424, 368, 20, "#f3765a", rx=8),
        ret(c - 222, 446, 50, 16, "#0c1a2f", rx=8), ret(c + 172, 446, 50, 16, "#0c1a2f", rx=8), "".join(ret(c + i * 190 - 80, 670, 160, 230, "#162d4a", rx=6) + roda(c + i * 190 + 60, 690, 7, "#e8dcc3") for i in range(-5, 6))))


def orbita(l):
    c = l / 2
    return grade("terra", "#58c4e8", "#1c5fa8", "#0a1f4d") + halo("ar", "#7fd8ff", .55), "".join((
        ret(0, 0, l, A, "#060b1d"), estrelas(l, 130, A, semente=7), roda(c, 1500, 960, "url(#ar)"), roda(c, 1500, 860, "url(#terra)"),
        f'<clipPath id="t"><circle cx="{c}" cy="1500" r="860"/></clipPath><g clip-path="url(#t)" fill="#e9fbff" opacity=".6">',
        "".join(f'<ellipse cx="{c + x}" cy="{y}" rx="{r}" ry="{r / 9:.0f}" transform="rotate({x / 14:.1f} {c + x} {y})"/>' for x, y, r in ((-230, 730, 150), (-90, 780, 210), (190, 716, 130), (260, 790, 180), (-420, 850, 160), (520, 880, 200), (30, 850, 260))), "</g>",
        f'<path d="M{c - 1000},{560} Q{c},{250} {c + 1000},{560}" fill="none" stroke="#ffb45c" stroke-width="3" stroke-dasharray="2 14" stroke-linecap="round"/>',
        f'<g transform="translate({c + 20} 392) rotate(-18)">', ret(-190, -26, 120, 52, "#ffb45c"), ret(70, -26, 120, 52, "#ffb45c"), "".join(ret(x, -26, 3, 52, "#a75e1d") for x in (-160, -130, -100, 100, 130, 160)), ret(-190, -2, 380, 4, "#a75e1d"),
        forma("M-46,-52 H46 L56,40 Q0,66 -56,40 Z", "#eef3f7"), forma("M4,-52 H46 L56,40 Q30,54 4,56 Z", "#c0cbd8"), forma("M-30,-52 L-18,-86 H18 L30,-52 Z", "#8b9bb0"), roda(0, -10, 19, "#0a1f4d"), roda(-6, -16, 6, "#7fd8ff"), "</g>"))


def bambu(l):
    c, s, p = l / 2, random.Random(11), [ret(0, 0, l, A, "url(#ceu)"), roda(l / 2, 330, 210, "#f6f2c8", opacity=.95)]
    for fundo, cor, no, n in ((0, "#7fb77a", "#6aa468", 15), (1, "#3f8a55", "#2f7345", 9), (2, "#1c5a3c", "#134730", 6)):
        for i in range(int(n * l / 600)):
            x, w = (i + s.uniform(.1, .9)) * l / int(n * l / 600), 10 + fundo * 11
            if fundo == 2 and abs(x - c) < 185:
                continue
            p.append(ret(x, 0, w, A, cor))
            p += [ret(x - 2, y, w + 4, 5, no) for y in range(int(s.uniform(20, 120)), A, 118 + fundo * 22)]
            if fundo:
                y = s.uniform(80, 420)
                p += [forma(f"M{x + w},{y} q{40 + 20 * fundo},{-34} {92 + 26 * fundo},{-6} q{-50},{24} {-92 - 26 * fundo},6 Z", cor), forma(f"M{x},{y + 60} q{-40 - 16 * fundo},{-30} {-88 - 20 * fundo},{4} q46,20 {88 + 20 * fundo},0 Z", cor)]
    y = 610
    p += [roda(c - 118, y - 128, 52, "#16241d"), roda(c + 118, y - 128, 52, "#16241d"), forma(f"M{c - 210},{A} Q{c - 220},{y + 130} {c - 110},{y + 96} H{c + 110} Q{c + 220},{y + 130} {c + 210},{A} Z", "#16241d"),
          f'<ellipse cx="{c}" cy="{y}" rx="172" ry="150" fill="#fbf8ee"/>', f'<ellipse cx="{c - 72}" cy="{y - 2}" rx="42" ry="52" fill="#16241d" transform="rotate(28 {c - 72} {y})"/>', f'<ellipse cx="{c + 72}" cy="{y - 2}" rx="42" ry="52" fill="#16241d" transform="rotate(-28 {c + 72} {y})"/>',
          roda(c - 64, y - 8, 15, "#fff"), roda(c + 64, y - 8, 15, "#fff"), roda(c - 62, y - 6, 8, "#16241d"), roda(c + 62, y - 6, 8, "#16241d"), f'<ellipse cx="{c}" cy="{y + 48}" rx="22" ry="14" fill="#16241d"/>', risco(f"M{c},{y + 62} q-4,24 -30,20 M{c},{y + 62} q4,24 30,20", "#16241d", 6),
          forma(f"M{c - 176},{y - 66} Q{c},{y - 130} {c + 176},{y - 66} L{c + 170},{y - 36} Q{c},{y - 100} {c - 170},{y - 36} Z", "#d8433b"), roda(c, y - 92, 17, "#f8d35b"), forma(f"M{c + 170},{y - 60} l70,-26 l-14,40 l22,30 l-78,-18 Z", "#d8433b")]
    return grade("ceu", "#cfe7b0", "#a5d3a0", "#5fa574"), "".join(p)


def balsa(l):
    c = l / 2
    return grade("ceu", "#e8c9a8", "#e2a07a", "#b9606a"), "".join((
        ret(0, 0, l, 560, "url(#ceu)"), roda(c + 40, 360, 150, "#d13c3a"), serra(l, 560, 190, 190, "#9c5566", 21, True), serra(l, 566, 100, 150, "#6d3f58", 5, True), ret(0, 556, l, 344, "#4a2f4c"),
        "".join(ret(c + 40 - w / 2, y, w, 9, "#d13c3a", rx=4, opacity=o) for y, w, o in ((582, 290, .95), (606, 220, .85), (632, 260, .7), (660, 150, .6), (690, 190, .45), (724, 100, .35))),
        "".join(ret((i * 197 + 30) % l, 590 + (i * 71) % 290, 70 + (i * 37) % 90, 3, "#7d5470", rx=2) for i in range(int(l / 34))),
        forma(f"M{c - 210},590 H{c + 200} L{c + 172},636 H{c - 180} Z", "#1e1426"), ret(c - 120, 520, 130, 70, "#1e1426"), forma(f"M{c - 138},522 H{c + 28} L{c + 12},502 H{c - 122} Z", "#1e1426"), ret(c - 100, 540, 26, 24, "#ffd98a"), ret(c - 56, 540, 26, 24, "#ffd98a"),
        ret(c + 90, 440, 6, 150, "#1e1426"), roda(c + 93, 436, 8, "#ffd98a"), roda(c + 140, 542, 12, "#1e1426"), forma(f"M{c + 124},590 q0,-36 16,-38 q16,2 16,38 Z", "#1e1426"), risco(f"M{c + 93},446 L{c + 190},588", "#1e1426", 2.5), "".join(ret(0, y, l, 40, "#f3dcc4", opacity=o) for y, o in ((470, .22), (540, .16)))))


def jupiter(l):
    c = l / 2
    listras = ((-250, 60, "#e9c39b"), (-190, 40, "#b9734d"), (-150, 74, "#f1d7b4"), (-76, 34, "#c98558"), (-42, 90, "#f6e3c6"), (48, 46, "#b56a47"), (94, 62, "#ebc49c"), (156, 30, "#9c5639"), (186, 80, "#dcb088"))
    y = 330
    return halo("ar", "#ffcf9e", .35), "".join((
        ret(0, 0, l, A, "#1a1638"), estrelas(l, 110, A, "#fff", 13), roda(c, y, 390, "url(#ar)"), f'<clipPath id="j"><circle cx="{c}" cy="{y}" r="258"/></clipPath><g clip-path="url(#j)"><g transform="rotate(-14 {c} {y})">',
        roda(c, y, 300, "#e9c39b"), "".join(ret(c - 330, y + t, 660, a, cor) for t, a, cor in listras), f'<ellipse cx="{c + 96}" cy="{y + 74}" rx="62" ry="32" fill="#c4452f"/><ellipse cx="{c + 96}" cy="{y + 74}" rx="40" ry="18" fill="#e06a4a"/>', "</g>",
        roda(c - 80, y - 60, 330, "none", stroke="#1a1638", stroke_width=130, opacity=.32), "</g>",
        roda(c - 220, 130, 20, "#d9dbe8"), roda(c + 246, 560, 11, "#d9dbe8"),
        risco(f"M{c - 330},560 C{c - 250},700 {c - 60},720 {c + 36},676", "#fff", 3, stroke_dasharray="2 13", opacity=.8),
        f'<g transform="translate({c + 80} 634) rotate(-24)">', forma("M-92,0 L112,-34 L-40,30 Z", "#f7f4ea"), forma("M-40,30 L112,-34 L-8,58 Z", "#cfc9da"), forma("M-40,30 L-34,74 L-8,42 Z", "#a49db8"), "</g>"))


def relojoeiro(l):
    c, y, p = l / 2, 390, [ret(0, 0, l, A, "#12302b")]

    def dente(x, yy, r, n, cor):
        return f'<circle cx="{x}" cy="{yy}" r="{r}" fill="none" stroke="{cor}" stroke-width="{r * .3:.0f}"/><circle cx="{x}" cy="{yy}" r="{r * 1.17:.0f}" fill="none" stroke="{cor}" stroke-width="{r * .16:.0f}" stroke-dasharray="{2 * math.pi * r * 1.17 / n / 2:.2f}"/><circle cx="{x}" cy="{yy}" r="{r * .22:.0f}" fill="{cor}"/>' + "".join(risco(f"M{x},{yy} L{x + r * math.cos(a):.0f},{yy + r * math.sin(a):.0f}", cor, r * .09) for a in (0, 1.05, 2.09, 3.14, 4.19, 5.24))
    p += [dente(c - 260, 130, 120, 22, "#1d4840"), dente(c + 280, 690, 160, 28, "#1d4840"), dente(c + 250, 90, 80, 16, "#1b433b"), dente(c - 250, 760, 110, 20, "#1b433b")]
    if l > 600:
        p += [dente(c - 560, 420, 190, 30, "#1d4840"), dente(c + 610, 330, 170, 28, "#1d4840")]
    p += [roda(c, y, 236, "#b98a3e"), roda(c, y, 214, "#f2e6c8"), roda(c, y, 206, "#efe0bd")]
    for i in range(60):
        a, r = i * math.pi / 30, (176 if i % 5 == 0 else 190)
        p.append(risco(f"M{c + r * math.sin(a):.1f},{y - r * math.cos(a):.1f} L{c + 198 * math.sin(a):.1f},{y - 198 * math.cos(a):.1f}", "#2a2018", 7 if i % 5 == 0 else 2))
    p += [f'<g transform="translate({c} {y + 78}) scale(.9)">', dente(0, 0, 44, 14, "#b98a3e"), "</g>", risco(f"M{c + 14},{y + 26} L{c - 62},{y - 112}", "#2a2018", 13), risco(f"M{c - 24},{y + 20} L{c + 120},{y - 100}", "#2a2018", 8), risco(f"M{c},{y + 46} L{c},{y - 168}", "#c4452f", 3), roda(c, y, 14, "#c4452f"),
          ret(c - 24, y - 276, 48, 44, "#b98a3e", rx=6), f'<circle cx="{c}" cy="{y - 300}" r="30" fill="none" stroke="#b98a3e" stroke-width="10"/>']
    return "", "".join(p)


def mare(l):
    c = l / 2
    p = [ret(0, 0, l, A, "#f7e3c3"), roda(c + 90, 260, 120, "#ef6a4b")]
    for i, cor in enumerate(("#9fd0c8", "#5db0ad", "#2c8791", "#176074", "#0e4257")):
        p.append(ondas(l, 470 + i * 78, 46 + i * 5, 330 - i * 14, cor, -i * 96))
        p.append(f'<g transform="translate(0 {-9})" opacity=".0"></g>')
    x, y = c - 330, 640
    p += [forma(f"M{x - 700},{A} V{y - 40} C{x - 200},{y - 60} {x - 40},{y - 330} {x + 210},{y - 340} C{x + 380},{y - 336} {x + 440},{y - 200} {x + 372},{y - 128} C{x + 384},{y - 214} {x + 300},{y - 262} {x + 236},{y - 226} C{x + 130},{y - 150} {x + 210},{y + 90} {x + 560},{y + 150} L{x + 700},{A} Z", "#0e4257"),
          risco(f"M{x - 300},{y - 60} C{x - 40},{y - 110} {x + 20},{y - 300} {x + 212},{y - 318} C{x + 350},{y - 316} {x + 410},{y - 214} {x + 372},{y - 128}", "#fbf6ea", 15), "".join(roda(x + a, y + b, r, "#fbf6ea") for a, b, r in ((372, -116, 17), (398, -146, 12), (346, -92, 11), (410, -100, 8), (426, -186, 9), (324, -62, 7), (440, -136, 6), (384, -62, 6))),
          *(risco(f"M{x + d},{y + 40 + d * .1} C{x + 60 + d * .5},{y - 60} {x + 60 + d * .5},{y - 190} {x + 180 + d * .2},{y - 252 + d * .14}", "#2c8791", 7) for d in (-60, 0, 60, 120)), ondas(l, 806, 24, 210, "#0a2f42", 20)]
    x = c + 172
    p += [forma(f"M{x - 60},520 H{x + 60} L{x + 40},552 H{x - 42} Z", "#6d2c2a"), forma(f"M{x - 4},510 V398 L{x + 58},510 Z", "#fbf6ea"), forma(f"M{x - 12},510 V416 L{x - 50},510 Z", "#ef6a4b")]
    return "", "".join(p)


def estacao(l):
    c, y, p = l / 2, 400, [ret(0, 0, l, A, "#101820")]
    for i in range(13, 0, -1):
        w = 62 * (1.235 ** i)
        cor = ("#1b2a35", "#243947", "#f2b632")[2 if i % 4 == 0 else i % 2]
        p.append(ret(c - w, y - w * .8, 2 * w, 1.75 * w, cor, rx=f"{w * .55:.0f}"))
    p += [forma(f"M{c - 40},{y + 48} H{c + 40} L{c + 420},{A} H{c - 420} Z", "#0b1117"), *(risco(f"M{c + d * 22},{y + 50} L{c + d * 200},{A}", "#93a7b5", 5) for d in (-1, 1)),
          *(ret(c - w, yy, 2 * w, a, "#2d3f4c") for yy, w, a in ((476, 40, 5), (506, 62, 7), (548, 92, 10), (606, 134, 14), (690, 194, 20), (806, 280, 28))),
          ret(c - 66, y - 62, 132, 122, "#dfe7ea", rx=20), ret(c - 52, y - 46, 104, 50, "#142029", rx=8), ret(c - 66, y + 14, 132, 12, "#f2b632"), roda(c - 44, y + 42, 10, "#fff7d6"), roda(c + 44, y + 42, 10, "#fff7d6"), roda(c - 44, y + 42, 80, "url(#luz)"), roda(c + 44, y + 42, 80, "url(#luz)"),
          f'<text x="{c}" y="{y - 10}" font-family="Jost" font-weight="700" font-size="36" text-anchor="middle" fill="#f2b632">40</text>']
    return halo("luz", "#fff1b8", .8), "".join(p)


def raposa(l):
    c, y, s, p = l / 2, 520, random.Random(3), [ret(0, 0, l, A, "url(#ceu)"), roda(l / 2 - 130, 210, 74, "#fff6d8")]
    for cor, base, n, alto in (("#8dbab0", 620, 13, 330), ("#4c8a86", 700, 9, 380), ("#235a60", 800, 7, 420)):
        for i in range(int(n * l / 600)):
            x, h = (i + s.uniform(0, 1)) * l / int(n * l / 600), alto * s.uniform(.7, 1)
            p.append(forma(f"M{x},{base - h:.0f} L{x + h * .2:.0f},{A} H{x - h * .2:.0f} Z", cor))
    p += [forma(f"M{c - 700},{A} Q{c},{690} {c + 700},{A} Z", "#163e46"), ret(0, 880, l, 20, "#163e46"),
          forma(f"M{c + 80},820 Q{c + 290},800 {c + 262},620 Q{c + 360},790 {c + 200},{A} H{c + 40} Z", "#e8702a"), forma(f"M{c + 262},620 Q{c + 322},700 {c + 288},770 Q{c + 262},716 {c + 262},620 Z", "#fff6e6"),
          forma(f"M{c - 118},{A} Q{c - 130},700 {c},660 Q{c + 130},700 {c + 118},{A} Z", "#e8702a"), forma(f"M{c - 54},{A} Q{c - 60},740 {c},700 Q{c + 60},740 {c + 54},{A} Z", "#fff6e6"),
          forma(f"M{c - 168},{y - 190} L{c - 40},{y - 96} L{c - 150},{y + 6} Z", "#e8702a"), forma(f"M{c + 168},{y - 190} L{c + 40},{y - 96} L{c + 150},{y + 6} Z", "#e8702a"), forma(f"M{c - 146},{y - 146} L{c - 76},{y - 92} L{c - 134},{y - 34} Z", "#40231c"), forma(f"M{c + 146},{y - 146} L{c + 76},{y - 92} L{c + 134},{y - 34} Z", "#40231c"),
          forma(f"M{c - 172},{y - 20} Q{c - 110},{y - 130} {c},{y - 126} Q{c + 110},{y - 130} {c + 172},{y - 20} L{c},{y + 176} Z", "#e8702a"), forma(f"M{c - 172},{y - 20} Q{c - 80},{y - 6} {c - 30},{y + 60} L{c},{y + 176} Z", "#fff6e6"), forma(f"M{c + 172},{y - 20} Q{c + 80},{y - 6} {c + 30},{y + 60} L{c},{y + 176} Z", "#fff6e6"),
          risco(f"M{c - 98},{y + 12} q22,-20 44,2", "#40231c", 9), risco(f"M{c + 98},{y + 12} q-22,-20 -44,2", "#40231c", 9), forma(f"M{c - 24},{y + 148} Q{c},{y + 132} {c + 24},{y + 148} L{c},{y + 178} Z", "#40231c")]
    return grade("ceu", "#f8c98b", "#f3dcb0", "#b9d8c6"), "".join(p)


def areia(l):
    c = l / 2
    return grade("ceu", "#2a0f1e", "#7c1f2a", "#d8542f") + grade("lua", "#ffe9cf", "#f7b98a"), "".join((
        ret(0, 0, l, A, "url(#ceu)"), estrelas(l, 40, 300, "#ffe9cf", 9), roda(c, 340, 178, "url(#lua)"), roda(c - 60, 300, 26, "#f0a878", opacity=.5), roda(c + 50, 380, 38, "#f0a878", opacity=.45), roda(c + 40, 260, 15, "#f0a878", opacity=.5),
        forma(f"M{c - 1000},640 Q{c - 500},470 {c - 60},560 T{c + 1000},520 V{A} H{c - 1000} Z", "#a8321f"), forma(f"M{c - 60},560 Q{c + 150},606 {c + 260},720 Q{c + 60},650 {c - 300},720 Q{c - 160},610 {c - 60},560 Z", "#7c1f1b"),
        forma(f"M{c - 1000},760 Q{c - 300},610 {c + 120},716 T{c + 1000},680 V{A} H{c - 1000} Z", "#c9462a"), forma(f"M{c + 120},716 Q{c + 330},760 {c + 420},{A} H{c - 120} Q{c + 110},800 {c + 120},716 Z", "#8f2a1e"), forma(f"M{c - 1000},870 Q{c - 200},760 {c + 1000},880 V{A} H{c - 1000} Z", "#4e1418"),
        "".join(roda(c + x, 540 + d, 7, "#1c0a12") + forma(f"M{c + x - 9},{578 + d} q2,-32 9,-32 t9,32 Z", "#1c0a12") for x, d in ((-150, -5), (-116, 0), (-82, 6))), risco(f"M{c - 160},{578} L{c - 168},{520}", "#1c0a12", 3), forma(f"M{c - 168},520 l-34,8 l34,14 Z", "#ffcf9e")))


def neon(l):
    c, s, p = l / 2, random.Random(5), [ret(0, 0, l, A, "url(#ceu)")]
    for i in range(int(l / 88) + 1):
        x, h, lado = i * 88 - 10, 380 + s.uniform(0, 250), abs(i * 88 - c) < 90
        if not lado:
            p.append(ret(x, 640 - h, 92, h, s.choice(("#171233", "#1d163f", "#120e2a"))))
            p += [ret(x + 12 + 24 * a, 664 - h + 34 * b, 13, 17, s.choice(("#ff4fa3", "#37d5e8", "#ffd166", "#2a2158", "#2a2158", "#2a2158"))) for a in range(3) for b in range(int((h - 60) / 34))]
    placa = lambda x, y, w, h, cor, t, f=34: f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#0d0a20" stroke="{cor}" stroke-width="5"/>' + "".join(f'<text x="{x + w / 2}" y="{y + f + 6 + i * (f + 6)}" font-family="WenQuanYi Zen Hei" font-size="{f}" text-anchor="middle" fill="{cor}">{k}</text>' for i, k in enumerate(t))  # noqa: E731
    p += [placa(c - 246, 170, 58, 178, "#ff4fa3", "雨の街"), placa(c + 176, 120, 58, 138, "#37d5e8", "映画"), placa(c + 190, 330, 52, 92, "#ffd166", "茶屋", 30), ret(0, 640, l, 260, "#0d0a20"),
          *(ret(x, 640, w, h, cor, opacity=.35) for x, w, h, cor in ((c - 236, 40, 190, "#ff4fa3"), (c + 186, 38, 210, "#37d5e8"), (c - 40, 80, 230, "#ffd166"), (c + 90, 26, 120, "#ff4fa3"), (c - 130, 22, 150, "#37d5e8"))),
          roda(c, 560, 230, "url(#luz)"), forma(f"M{c - 150},490 Q{c - 140},366 {c},360 Q{c + 140},366 {c + 150},490 Q{c + 112},462 {c + 75},488 Q{c + 38},462 {c},488 Q{c - 38},462 {c - 75},488 Q{c - 112},462 {c - 150},490 Z", "#ff4fa3"), forma(f"M{c},360 Q{c + 140},366 {c + 150},490 Q{c + 112},462 {c + 75},488 Q{c + 60},410 {c},360 Z", "#c42f7f"),
          risco(f"M{c},352 V640", "#f6efff", 5), roda(c - 26, 540, 24, "#07050f"), forma(f"M{c - 72},740 Q{c - 76},572 {c - 26},568 Q{c + 24},572 {c + 20},740 Z", "#07050f"), ret(c - 50, 730, 17, 62, "#07050f"), ret(c - 20, 730, 17, 62, "#07050f"),
          *(risco(f"M{x:.0f},{y:.0f} l-9,44", "#cfe9ff", 2, opacity=.45) for x, y in ((s.uniform(0, l), s.uniform(0, A)) for _ in range(int(l / 5))))]
    return grade("ceu", "#1a1040", "#4b1d6b", "#a32c7c") + halo("luz", "#ffd166", .5), "".join(p)


def jardim(l):
    c, s, p = l / 2, random.Random(17), [ret(0, 0, l, A, "#f3b9b0"), roda(l / 2, 420, 232, "#fdf1dc"), roda(l / 2, 420, 232, "none", stroke="#8a2f4c", stroke_width=16)]

    def folha(x, y, t, ang, cor, veia):
        return f'<g transform="translate({x:.0f} {y:.0f}) rotate({ang:.0f}) scale({t:.2f})">' + forma("M0,0 C-70,-70 -62,-190 0,-260 C62,-190 70,-70 0,0 Z", cor) + risco("M0,0 V-226 M0,-60 L-34,-96 M0,-60 L34,-96 M0,-116 L-34,-150 M0,-116 L34,-150", veia, 4) + "</g>"

    def flor(x, y, r, cor, miolo):
        return "".join(f'<ellipse cx="{x}" cy="{y - r * .62:.0f}" rx="{r * .36:.0f}" ry="{r * .6:.0f}" fill="{cor}" transform="rotate({a} {x} {y})"/>' for a in range(0, 360, 45)) + roda(x, y, r * .3, miolo)
    p += [roda(c, 372, 40, "#40231c"), forma(f"M{c - 54},404 Q{c - 70},330 {c},322 Q{c + 70},330 {c + 54},404 L{c + 62},452 H{c - 62} Z", "#40231c"), roda(c, 378, 33, "#d99a72"), forma(f"M{c - 88},646 Q{c - 80},452 {c},438 Q{c + 80},452 {c + 88},646 Z", "#2f7f79"), ret(c - 11, 404, 22, 40, "#d99a72"), forma(f"M{c - 34},372 Q{c - 20},338 {c + 34},362 Q{c + 20},330 {c},330 Q{c - 34},334 {c - 34},372 Z", "#40231c")]
    for i in range(int(l / 40)):
        x = i * 40 + s.uniform(-14, 14)
        p.append(folha(x, A + 20, s.uniform(.7, 1.15) + min(.5, abs(x - c) / 900), s.uniform(-26, 26), s.choice(("#1f5f4a", "#2f7a58", "#174a3d")), "#0f3a30"))
    for lado in (-1, 1):
        for y in range(130 if l == 600 else 40, 700, 130):
            p.append(folha(c + lado * (l / 2 + 26), y + 130, .82, -lado * s.uniform(48, 84), s.choice(("#1f5f4a", "#2f7a58")), "#0f3a30"))
    p += [flor(c + x, y, r, cor, m) for x, y, r, cor, m in ((-196, 676, 76, "#d8433b", "#f8d35b"), (180, 700, 88, "#f4f0e4", "#e2a12e"), (-20, 768, 66, "#e97f9a", "#8a2f4c"), (-262, 210, 52, "#f4f0e4", "#e2a12e"), (264, 250, 58, "#d8433b", "#f8d35b"), (-560, 620, 96, "#e97f9a", "#8a2f4c"), (520, 560, 90, "#d8433b", "#f8d35b"), (700, 740, 70, "#f4f0e4", "#e2a12e"), (-380, 760, 60, "#f4f0e4", "#e2a12e"))]
    return "", "".join(p)


def contramao(l):
    c = l / 2
    faixas = "".join(forma(f"M{x},{A} l150,-300 h62 l-150,300 Z", "#1a1a1a", opacity=.1) for x in range(-300, int(l) + 200, 150))
    return "", "".join((
        ret(0, 0, l, A, "#f4c430"), faixas, forma(f"M{c - 250},{A} L{c - 70},{0} H{c + 70} L{c + 250},{A} Z", "#22201c"), *(forma(f"M{c - w},{y} h{2 * w} l{w * .3},{a} h{-2.6 * w} Z", "#f7efd8") for y, a, w in ((20, 40, 3), (110, 56, 5), (220, 74, 7), (366, 92, 9), (540, 110, 12), (740, 130, 16))),
        forma(f"M{c - 62},240 h124 l46,120 q10,24 0,50 v62 q0,18 -18,18 h-180 q-18,0 -18,-18 v-62 q-10,-26 0,-50 Z", "#d8342b"), forma(f"M{c - 50},260 h100 l34,84 h-168 Z", "#1b2a35"), roda(c - 78, 402, 21, "#fff7d6"), roda(c + 78, 402, 21, "#fff7d6"), ret(c - 40, 424, 80, 12, "#7c1a16", rx=5), ret(c - 100, 486, 34, 24, "#0f0e0c", rx=4), ret(c + 66, 486, 34, 24, "#0f0e0c", rx=4),
        forma(f"M{c - 96},414 L{c - 330},{A} H{c - 30} Z", "#fff7d6", opacity=.38), forma(f"M{c + 96},414 L{c + 330},{A} H{c + 30} Z", "#fff7d6", opacity=.38),
        roda(c, 636, 96, "#d8342b", stroke="#f7efd8", stroke_width=12), ret(c - 62, 617, 124, 38, "#f7efd8", rx=4), ret(0, 768, l, 132, "#f4c430") if l == 600 else ""))


# nome do arquivo: (cena, linhas do título, fonte, tamanho, y da 1ª linha, cor, extra)
CARTAZES = {
    "farol-de-inverno": (farol, ("Farol de", "Inverno"), "Bodoni Moda", 82, 118, "#f7f3e6", ""),
    "os-vizinhos-do-302": (vizinhos, ("Os Vizinhos", "do 302"), "Jost", 82, 96, "#7c452a", "font-weight:700"),
    "rota-9": (rota9, ("Rota 9",), "Jost", 138, 160, "#ffe9a6", "font-weight:800;letter-spacing:-4px"),
    "cozinha-da-madrugada": (cozinha, ("Cozinha da", "Madrugada"), "Z003", 98, 772, "#fff1c4", ""),
    "orbita-baixa": (orbita, ("ÓRBITA", "BAIXA"), "Jost", 104, 134, "#eaf8ff", "font-weight:300;letter-spacing:14px"),
    "guardioes-do-bambu": (bambu, ("Guardiões", "do Bambu"), "Jost", 98, 122, "#fffbe6", "font-weight:900;letter-spacing:-2px;paint-order:stroke;stroke:#134730;stroke-width:22px;stroke-linejoin:round"),
    "a-ultima-balsa": (balsa, ("A Última Balsa",), "P052", 74, 122, "#4a2f4c", "font-style:italic"),
    "cartas-para-jupiter": (jupiter, ("Cartas para", "Júpiter"), "Bodoni Moda", 80, 764, "#fbe9d2", "font-style:italic"),
    "o-relojoeiro": (relojoeiro, ("O Relojoeiro",), "Bodoni Moda", 82, 792, "#f2e6c8", ""),
    "mare-alta": (mare, ("Maré Alta",), "URW Bookman", 90, 118, "#0e4257", "font-weight:600"),
    "estacao-quarenta": (estacao, ("Estação", "Quarenta"), "Jost", 96, 748, "#f2b632", "font-weight:700"),
    "pequena-raposa": (raposa, ("Pequena", "Raposa"), "URW Bookman", 88, 104, "#40231c", "font-weight:600;font-style:italic"),
    "areia-vermelha": (areia, ("AREIA", "VERMELHA"), "Jost", 88, 792, "#ffe9cf", "font-weight:500;letter-spacing:8px"),
    "chuva-em-neon": (neon, ("Chuva em Neon",), "Jost", 76, 846, "#ff7fc0", "font-weight:600"),
    "o-jardim-de-ines": (jardim, ("O Jardim de Inês",), "P052", 72, 104, "#8a2f4c", "font-style:italic;font-weight:700"),
    "contramao": (contramao, ("CONTRAMÃO",), "Jost", 82, 860, "#1a1a1a", "font-weight:900;letter-spacing:-4px"),
}


def svg(nome, largura):
    cena, linhas, fonte, tam, y, cor, estilo = CARTAZES[nome]
    defs, miolo = (lambda r: ("".join((r[0], *r[2:])), r[1]))(cena(largura))
    titulo = "" if largura > 600 else "".join(
        f'<text x="300" y="{y + i * tam * .98:.0f}" text-anchor="middle" font-family="{fonte}" font-size="{tam}" fill="{cor}" style="{estilo}">{t}</text>' for i, t in enumerate(linhas))
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" height="{A}" viewBox="0 0 {largura} {A}"><defs>{defs}</defs>{miolo}{titulo}</svg>'


def main():
    from playwright.sync_api import sync_playwright
    quais = [n for n in CARTAZES if not sys.argv[1:] or n in sys.argv[1:]]
    with sync_playwright() as p:
        nav = p.chromium.launch()
        for largura, nome_, reduz in ((600, "capa", (480, 720)), (1600, "fundo", (1280, 720))):
            pg = nav.new_page(viewport={"width": largura, "height": A})
            for n in quais:
                pg.set_content(f"<style>body{{margin:0}}svg{{display:block}}</style>{svg(n, largura)}")
                subprocess.run(["cwebp", "-quiet", "-q", "84", "-m", "6", "-resize", *map(str, reduz), "-o", f"{AQUI}/capas/{n}-{nome_}.webp", "--", "-"], input=pg.screenshot(), check=True)
        nav.close()


if __name__ == "__main__":
    main()
