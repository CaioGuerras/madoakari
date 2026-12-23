#!/usr/bin/env python3
"""Desenha a capa do README: um prédio à noite, com as janelas acendendo uma a uma.

    python3 docs/desenhar_capa.py

Grava docs/imagens/capa.svg e capa.en.svg (animadas) e, se houver rsvg-convert, a
docs/imagens/social.png, parada, para o cartão do repositório. Sem biblioteca de fora.

Quem pede menos movimento no aparelho vê todas as janelas acesas e paradas.
"""
import json
import random
import shutil
import subprocess
from pathlib import Path

AQUI = Path(__file__).resolve().parent
IMAGENS = AQUI / "imagens"
LETRAS = json.loads((AQUI / "letras.json").read_text("utf-8"))

L, A = 1280, 640
CEU, CEU_ALTO, PREDIO, LINHA, VIDRO, ACESA = (
    "#17264a", "#0f1a38", "#26386a", "#3a4d84", "#1b2b55", "#ffd58a")
GENTE, MOVEL, TELA = "#2a2145", "#c98748", "#bfe3ff"

# o prédio: três colunas, como no ícone, e o chão fica fora do quadro
PX, PY, PL = 676, 96, 544
JL, JA = 140, 98                       # tamanho da janela
COLUNAS = (706, 878, 1050)
ANDARES = (132, 270, 408, 546)
CICLO = 22                             # segundos até recomeçar


def letras(nome, x, y, corpo, cor):
    f = LETRAS[nome]
    return f'<path fill="{cor}" transform="translate({x} {y}) scale({corpo / 100:g})" d="{f["d"]}"/>'


# ── Quem está em cada janela ────────────────────────────────────────────────
# Cada cena cabe em 140 x 98. A parede acesa já vem pintada por baixo.

def tv(x, y, w, h, vez):
    return (f'<rect x="{x - 3}" y="{y - 3}" width="{w + 6}" height="{h + 6}" rx="3" fill="{GENTE}"/>'
            f'<rect class="tv{vez}" x="{x}" y="{y}" width="{w}" height="{h}" fill="{TELA}"/>')


def casal():
    return (tv(43, 22, 54, 31, 1) +
            f'<path fill="{MOVEL}" d="M14 98V74q0-9 9-9h94q9 0 9 9v24z"/>'
            f'<path fill="{GENTE}" d="M38 98V78q0-13 13-15 13 2 14 9 2-10 15-11 15 2 15 17v20z"/>'
            f'<circle cx="54" cy="55" r="10.5" fill="{GENTE}"/>'
            f'<path fill="{GENTE}" d="M66 60q-3-20 12-21 15 1 14 17l-1 9H69z"/>'
            f'<path fill="#e2a45c" d="M14 98V80q0-4 4-4h104q4 0 4 4v18z"/>')


def sofa():
    # de lado: a TV à esquerda, a pessoa esticada no sofá
    return (f'<path class="tv2" fill="{TELA}" opacity=".5" d="M22 36 118 22v66L22 66z"/>'
            f'<path fill="{GENTE}" d="M15 32h6v37h-6zM8 74h26v3H8zM16 69h4v6h-4z"/>'
            f'<path fill="{MOVEL}" d="M6 77h30v21H6zM74 72h58v26H74zM118 46q14-2 14 12v40h-18V56z"/>'
            f'<circle cx="105" cy="41" r="10" fill="{GENTE}"/>'
            f'<path fill="{GENTE}" d="M112 52q8 2 6 14l-3 12H82l-20 7-9 1q-4-1-3-5l5-9 4 1 1 5 '
            f'20-9 14-3 3-12q2-6 9-6z"/>'
            f'<path fill="{GENTE}" d="m101 57-15 9-8-2 1-4 7 1 11-9z"/>')


def gato():
    # o gato na beirada, de frente para a TV do vizinho
    return (tv(16, 26, 46, 28, 3) +
            f'<path fill="{MOVEL}" d="M8 62h62v36H8z"/><path fill="#e2a45c" d="M8 62h62v4H8z"/>'
            f'<path fill="{MOVEL}" d="M78 86h54v12H78z"/>'
            f'<path fill="{GENTE}" d="M86 34l3-11 8 6h8l8-6 3 11q1 9-4 14 12 9 12 25 0 8-3 13H86q-6-8-3-22 '
            f'2-10 8-16-6-5-5-14z"/>'
            f'<path class="rabo" fill="none" stroke="{GENTE}" stroke-width="6" stroke-linecap="round" '
            f'd="M114 83q16 1 14-13-1-7 3-11"/>')


def cozinha():
    return (f'<path fill="{MOVEL}" d="M0 14h140v4H0zM0 68h140v30H0z"/><path fill="#e2a45c" d="M0 64h140v5H0z"/>'
            f'<path fill="{MOVEL}" d="M112 18h2v8h-2zM104 26h18l-2 9h-14zM128 18h2v6h-2zM124 24h10v12h-10z"/>'
            f'<path fill="{GENTE}" d="M24 48h34v13q0 4-4 4H28q-4 0-4-4zM20 50h42v3H20zM38 45h6v3h-6z"/>'
            f'<path class="vapor" fill="none" stroke="#fff3d8" stroke-width="3" stroke-linecap="round" '
            f'd="M34 40q-4-5 0-9t0-9M47 40q-4-5 0-9t0-9"/>'
            f'<circle cx="86" cy="33" r="10.5" fill="{GENTE}"/><circle cx="94" cy="24" r="5" fill="{GENTE}"/>'
            f'<path fill="{GENTE}" d="M74 98V60q0-14 13-15 14 1 14 16v37z"/>'
            f'<path fill="none" stroke="{GENTE}" stroke-width="7" stroke-linecap="round" d="m79 54-14 7-12-12"/>'
            f'<path fill="{GENTE}" d="m112 64 4-22 20 3-4 19z"/>'
            f'<path class="tv1" fill="{TELA}" d="m115 61 3-16 15 2-3 14z"/>')


def leitura():
    # poltrona, luminária e o tablet no colo
    return (f'<path fill="#fff0c9" opacity=".7" d="M96 30h24l16 58H80z"/>'
            f'<path fill="{MOVEL}" d="M99 12h18l7 18H92zM107 30h3v60h-3zM98 90h21v8H98z"/>'
            f'<path fill="{MOVEL}" d="M22 98V52q0-16 15-16t15 14v18h30q8 0 8 8v22z"/>'
            f'<circle cx="48" cy="37" r="10.5" fill="{GENTE}"/>'
            f'<path fill="{GENTE}" d="M36 78V60q0-11 11-12 10 0 13 9l5 11h15q7 0 7 7v23h-9V80H46q-10 0-10-2z"/>'
            f'<path fill="{GENTE}" d="m66 46 17 6-6 18-3-1-14-6z"/>'
            f'<path class="tv3" fill="{TELA}" d="m63 60 5-14-3-1-5 14z"/>'
            f'<path fill="none" stroke="{GENTE}" stroke-width="6" stroke-linecap="round" d="m50 58 12 8 10-3"/>')


def mesinha():
    # luminária de papel, mesa baixa e um notebook aberto
    return (f'<path fill="{MOVEL}" d="M69 0h2v10h-2z"/><ellipse cx="70" cy="24" rx="20" ry="16" fill="#fff6df"/>'
            f'<path fill="none" stroke="#f0c98a" stroke-width="1.5" d="M51 19h38M50 25h40M53 32h34"/>'
            f'<path fill="{MOVEL}" d="M44 74h82v6H44zM50 80h6v18h-6zM114 80h6v18h-6z"/>'
            f'<path fill="{GENTE}" d="M12 98q-2-34 14-39 15 1 18 13l3 8 14 0v6H44l2 12z"/>'
            f'<circle cx="32" cy="48" r="10.5" fill="{GENTE}"/>'
            f'<path fill="{GENTE}" d="M68 71h34v3H68zM98 71l9-23 3 1-8 23z"/>'
            f'<path class="tv2" fill="{TELA}" opacity=".55" d="m98 70 8-21-58-8v24z"/>')


def cama():
    return (f'<path fill="{MOVEL}" d="M122 38h8v60h-8zM10 78h116v20H10zM8 66h6v32H8z"/>'
            f'<path fill="#fff0c9" d="M100 58q0-7 7-7h15v24h-22z"/>'
            f'<circle cx="101" cy="47" r="10.5" fill="{GENTE}"/>'
            f'<path fill="{GENTE}" d="M98 57q14 0 15 12v9H78l4-10z"/>'
            f'<path fill="#e2a45c" d="M10 80q0-12 14-13l34-3q8-12 18 0l12 5q10 2 10 11z"/>'
            f'<path fill="{GENTE}" d="m62 62-7-24 3-1 8 24zM62 61h24v3H62z"/>'
            f'<path class="tv1" fill="{TELA}" opacity=".6" d="m59 38 6 22 26-9-1-12z"/>')


def cortina():
    # só a luz da TV passando pela fresta
    dobras = "".join(f'<path fill="#2b3f78" d="M{x} 0h7v98h-7z"/>' for x in (6, 24, 100, 118, 134))
    return (f'<rect width="140" height="98" fill="#7fb2e6"/>'
            f'<rect class="tv2" width="140" height="98" fill="{TELA}"/>'
            f'<path fill="{GENTE}" d="M52 98q0-24 17-26 18 2 18 26z"/><circle cx="69" cy="62" r="11" fill="{GENTE}"/>'
            f'<path fill="#34488a" d="M0 0h50q-3 52-10 98H0zM90 0h50v98H98Q92 50 90 0z"/>' + dobras)


# (cena, coluna, andar, acende em, apaga em) — None quer dizer que já começa acesa
JANELAS = [
    (casal, 1, 1, None, None),
    (cortina, 2, 0, None, 19.6),
    (gato, 0, 0, 1.2, 18.4),
    (leitura, 2, 2, 2.3, 17.6),
    (sofa, 0, 2, 3.1, 19.0),
    (cozinha, 0, 3, 4.3, 16.8),
    (cama, 1, 3, 5.4, 20.3),
    (mesinha, 2, 1, 6.3, 18.0),
]


def lugar(coluna, andar):
    return COLUNAS[coluna], ANDARES[andar]


def movimento():
    """O CSS da animação. Tudo mora dentro do media query: fora dele, janela acesa e parada."""
    css = []
    for i, (_, _, _, acende, apaga) in enumerate(JANELAS):
        if apaga is None:
            continue
        b = apaga / CICLO * 100
        if acende is None:                      # começa acesa, apaga e volta no fim do ciclo
            css.append(f"@keyframes j{i}{{0%,{b:.2f}%{{opacity:1}}{b + .9:.2f}%,98%{{opacity:0}}"
                       f"98.6%{{opacity:.7}}99%{{opacity:.3}}100%{{opacity:1}}}}")
        else:                                   # o pisca-pisca da lâmpada antes de firmar
            a = acende / CICLO * 100
            css.append(f"@keyframes j{i}{{0%,{a:.2f}%{{opacity:0}}{a + .5:.2f}%{{opacity:.75}}"
                       f"{a + 1:.2f}%{{opacity:.3}}{a + 2.2:.2f}%,{b:.2f}%{{opacity:1}}"
                       f"{b + .9:.2f}%,100%{{opacity:0}}}}")
        css.append(f".j{i}{{animation:j{i} {CICLO}s linear infinite}}")
    css.append("@keyframes tv{0%,100%{fill-opacity:1}18%{fill-opacity:.72}24%{fill-opacity:.95}"
               "46%{fill-opacity:.6}52%{fill-opacity:.9}78%{fill-opacity:.78}}"
               ".tv1{animation:tv 4.1s ease-in-out infinite}.tv2{animation:tv 5.3s ease-in-out -2s infinite}"
               ".tv3{animation:tv 3.7s ease-in-out -1s infinite}")
    css.append("@keyframes rabo{0%,60%,100%{transform:rotate(0)}72%{transform:rotate(9deg)}"
               "84%{transform:rotate(-7deg)}}"
               ".rabo{transform-origin:114px 83px;animation:rabo 5s ease-in-out infinite}")
    css.append("@keyframes vapor{0%{transform:translateY(5px);opacity:0}40%{opacity:.8}"
               "100%{transform:translateY(-6px);opacity:0}}.vapor{animation:vapor 3.2s linear infinite}")
    return "@media (prefers-reduced-motion:no-preference){" + "".join(css) + "}"


def estrelas():
    sorte = random.Random(23)
    pontos = []
    for _ in range(120):
        x, y = sorte.uniform(20, L - 20), sorte.uniform(16, 470)
        if PX - 60 < x < PX + PL + 6 and y > PY - 70:
            continue                            # atrás do prédio
        if 60 < x < 610 and 176 < y < 462:
            continue                            # atrás das letras
        pontos.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{sorte.choice((1, 1.2, 1.7)):g}" '
                      f'opacity="{sorte.uniform(.35, .9) * (1 - y / 700):.2f}"/>')
    return f'<g fill="#dfe8ff">{"".join(pontos)}</g>'


def bairro():
    """Os telhados do fundo, com uma ou outra luz bem longe."""
    sorte = random.Random(8)
    casas, luzes, x = [], [], -10
    while x < PX + 10:
        w, h = sorte.randrange(54, 112, 6), sorte.randrange(44, 118, 6)
        topo = A - h
        if sorte.random() < .45:                # telhado de duas águas
            casas.append(f"M{x} {A}V{topo + 18}l{w / 2:g}-18 {w / 2:g} 18V{A}z")
        else:
            casas.append(f"M{x} {A}V{topo}h{w}V{A}z")
        for lx in sorte.sample(range(x + 12, x + w - 14, 14), k=sorte.choice((0, 1, 1, 2))):
            ly = topo + sorte.randrange(26, max(30, h - 8), 4)
            luzes.append(f"M{lx} {ly}h7v9h-7z")
        x += w + sorte.choice((0, 0, 8))
    x = PX + PL
    casas.append(f"M{x} {A}V560h{L - x}V{A}z")
    return f'<path fill="#1a2a55" d="{"".join(casas)}"/><path fill="#d8a964" opacity=".55" d="{"".join(luzes)}"/>'


def predio():
    d = [f'<path fill="{LINHA}" d="M{PX + 372} 30h66v44h-66zM{PX + 380} 74h6v18h-6zM{PX + 424} 74h6v18h-6z"/>',
         f'<path fill="{PREDIO}" d="M{PX + 372} 30h66v7h-66zM{PX + 372} 50h66v3h-66z"/>',
         f'<path fill="none" stroke="{LINHA}" stroke-width="3" d="M{PX + 96} 92V34M{PX + 76} 44h40M{PX + 82} 56h28"/>',
         f'<path fill="{PREDIO}" d="M{PX} {PY}h{PL}v{A - PY}H{PX}z"/>',
         f'<path fill="{LINHA}" d="M{PX - 10} {PY - 8}h{PL + 20}v12H{PX - 10}z"/>']
    for y in ANDARES[1:]:                       # a linha de cada laje
        d.append(f'<path fill="#304479" d="M{PX} {y - 20}h{PL}v3H{PX}z"/>')
    for coluna, andar in ((c, a) for a in range(4) for c in range(3)):
        x, y = lugar(coluna, andar)
        d.append(f'<path fill="{VIDRO}" d="M{x} {y}h{JL}v{JA}h-{JL}z"/>'
                 f'<path fill="#22356a" d="M{x + 10} {y + JA - 26} {x + 52} {y + 8}h16L{x + 10} {y + JA - 8}z"/>')
    return "".join(d)


def moldura(x, y):
    return (f'<path fill="none" stroke="{LINHA}" stroke-width="5" d="M{x} {y}h{JL}v{JA}h-{JL}z"/>'
            f'<path fill="{LINHA}" d="M{x - 8} {y + JA}h{JL + 16}v7H{x - 8}z"/>')


def placa():
    """窓明かり numa placa em pé, dessas presas na lateral do prédio."""
    x, y, w, h = PX - 50, 150, 44, 188
    d = (f'<ellipse cx="{x + w / 2:g}" cy="{y + h / 2:g}" rx="70" ry="130" fill="url(#halo)" opacity=".55"/>'
         f'<path fill="{LINHA}" d="M{x + w} {y + 24}h8v5h-8zM{x + w} {y + h - 29}h8v5h-8z"/>'
         f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{ACESA}"/>')
    corpo = 36
    for i, parte in enumerate(kanji()):
        d += (f'<path fill="#17264a" transform="translate({x + 4} {y + 41 + i * 43}) '
              f'scale({corpo / 100:g}) translate({-112 * i})" d="{parte}"/>')
    return d


def kanji():
    """Separa o caminho único nos quatro sinais, pela posição de cada traço."""
    partes = ["", "", "", ""]
    for traco in LETRAS["kanji"]["d"].split("M")[1:]:
        partes[min(3, int(float(traco.split()[0]) // 112))] += "M" + traco
    return partes


def capa(lingua, animada=True, cantos=22):
    en = lingua == "en"
    titulo = ("Madoakari: a building at night, its windows lighting up one by one. "
              "Every lit window is someone watching." if en else
              "Madoakari: um prédio à noite, com as janelas acendendo uma a uma. "
              "Cada janela acesa é alguém assistindo.")
    acesas = []
    for i, (cena, coluna, andar, _, _) in enumerate(JANELAS):
        x, y = lugar(coluna, andar)
        frio = ' fill="url(#haloFrio)"' if cena is cortina else ' fill="url(#halo)"'
        acesas.append(
            f'<g class="j{i}"><ellipse cx="{x + JL / 2:g}" cy="{y + JA / 2:g}" rx="132" ry="104"{frio}/>'
            f'<svg x="{x}" y="{y}" width="{JL}" height="{JA}" viewBox="0 0 {JL} {JA}">'
            f'<rect width="{JL}" height="{JA}" fill="url(#parede)"/>{cena()}</svg></g>')
    molduras = "".join(moldura(*lugar(c, a)) for a in range(4) for c in range(3))
    estilo = f"<style>{movimento()}</style>" if animada else ""
    p = lingua
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {L} {A}" width="{L}" height="{A}" role="img" '
        f'aria-labelledby="t"><title id="t">{titulo}</title>{estilo}<defs>'
        f'<linearGradient id="ceu" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{CEU_ALTO}"/>'
        f'<stop offset=".62" stop-color="{CEU}"/><stop offset="1" stop-color="#2a3d74"/></linearGradient>'
        f'<linearGradient id="parede" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#ffe2a6"/>'
        f'<stop offset="1" stop-color="#ffc670"/></linearGradient>'
        f'<radialGradient id="halo"><stop offset=".3" stop-color="{ACESA}" stop-opacity=".42"/>'
        f'<stop offset="1" stop-color="{ACESA}" stop-opacity="0"/></radialGradient>'
        f'<radialGradient id="haloFrio"><stop offset=".3" stop-color="{TELA}" stop-opacity=".3"/>'
        f'<stop offset="1" stop-color="{TELA}" stop-opacity="0"/></radialGradient>'
        f'<clipPath id="q"><rect width="{L}" height="{A}" rx="{cantos}"/></clipPath></defs>'
        f'<g clip-path="url(#q)"><rect width="{L}" height="{A}" fill="url(#ceu)"/>'
        f'{estrelas()}<path fill="#ffe9bd" d="M112 74a30 30 0 1 0 31 41 25 25 0 0 1-31-41z"/>'
        f'{bairro()}{predio()}{"".join(acesas)}{molduras}{placa()}'
        f'{letras("titulo", 76, 272, 101, "#f3f6ff")}'
        f'{letras(p + "1", 80, 340, 42, ACESA)}{letras(p + "2", 80, 392, 42, ACESA)}'
        f'{letras(p + "3", 80, 448, 25, "#b9c7f0")}</g></svg>\n')


def principal():
    IMAGENS.mkdir(exist_ok=True)
    for lingua, nome in (("pt", "capa.svg"), ("en", "capa.en.svg")):
        (IMAGENS / nome).write_text(capa(lingua), "utf-8")
        print(nome, (IMAGENS / nome).stat().st_size // 1024, "KB")
    if shutil.which("rsvg-convert"):
        subprocess.run(["rsvg-convert", "-o", str(IMAGENS / "social.png")],
                       input=capa("en", animada=False, cantos=0).encode(), check=True)
        print("social.png", (IMAGENS / "social.png").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    principal()
