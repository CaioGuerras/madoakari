#!/usr/bin/env python3
"""Transforma as frases da capa em curvas, para a imagem não depender de fonte nenhuma.

O GitHub mostra SVG dentro de <img>, e ali não entra fonte de fora. As frases ficam em
docs/letras.json e o docs/desenhar_capa.py só lê esse arquivo: isto aqui roda de novo
apenas quando uma frase muda.

Precisa do Playwright com o Chromium:  python3 docs/letras.py
O 窓明かり foi tirado uma vez, à parte, e é mantido como está no arquivo.
"""
import base64
import json
import re
import zlib
from pathlib import Path

from playwright.sync_api import sync_playwright

AQUI = Path(__file__).resolve().parent
FONTE = AQUI.parent / "telas" / "fontes" / "manrope.woff2"
SAIDA = AQUI / "letras.json"

FRASES = {
    "titulo": (800, "Madoakari"),
    "pt1": (600, "Cada janela acesa"),
    "pt2": (600, "é alguém assistindo."),
    "pt3": (500, "Painel ao vivo do seu Jellyfin e do seu Plex"),
    "en1": (600, "Every lit window"),
    "en2": (600, "is someone watching."),
    "en3": (500, "A live board for your Jellyfin and Plex"),
}


def fluxos(pdf):
    """Os pedaços do PDF por número de objeto, já descomprimidos."""
    saida = {}
    for m in re.finditer(rb"(\d+) 0 obj(.*?)endobj", pdf, re.S):
        partes = re.split(rb"stream\r?\n", m[2], maxsplit=1)
        corpo = b""
        if len(partes) == 2:
            corpo = partes[1].rsplit(b"endstream", 1)[0]
            try:
                corpo = zlib.decompress(corpo)
            except zlib.error:
                pass
        saida[int(m[1])] = (partes[0], corpo)
    return saida


def curvas(desenho, x, escala):
    """Uma letra (operadores do PDF) como caminho de SVG, na posição e no tamanho certos."""
    def par(a, b):
        return f"{float(a) * escala + x:.1f} {float(b) * escala:.1f}"

    pilha, d = [], []
    for t in desenho.split():
        if re.fullmatch(r"[-+.\d]+", t):
            pilha.append(t)
            continue
        if t in ("m", "l", "c"):
            d.append({"m": "M", "l": "L", "c": "C"}[t]
                     + " ".join(par(*pilha[i:i + 2]) for i in range(0, len(pilha), 2)))
        elif t == "re":
            a, b, w, h = map(float, pilha)
            d.append(f"M{par(a, b)}L{par(a + w, b)}L{par(a + w, b + h)}L{par(a, b + h)}Z")
        elif t == "h":
            d.append("Z")
        pilha = []
    return "".join(d)


def frase(pagina, fonte, peso, texto):
    pagina.set_content(
        f"<style>@font-face{{font-family:M;src:url(data:font/woff2;base64,{fonte});"
        f"font-weight:200 800}}p{{font:{peso} 1000px M;margin:0;white-space:nowrap}}"
        f"</style><p>{texto}</p>")
    pagina.evaluate("document.fonts.ready")
    objetos = fluxos(pagina.pdf(width="30000px", height="1600px"))
    tela = next(c for _, c in objetos.values() if b" Tf" in c).decode("latin-1")
    letras = {}
    for cabeca, _ in objetos.values():
        for nome, numero in re.findall(rb"/g([0-9A-F]+) (\d+) 0 R", cabeca):
            letras[int(nome, 16)] = objetos[int(numero)][1].decode("latin-1")
    x, d = 0.0, []
    for passo, codigo in re.findall(r"(?:([-.\d]+) 0 Td )?<([0-9A-F]{2})> Tj", tela):
        x += float(passo or 0)
        # a letra vem numa malha de 2000 por eme; aqui o eme vira 100
        d.append(curvas(letras[int(codigo, 16)], x / 10, 100 / 2000))
    largura = pagina.evaluate(
        "()=>{const r=document.createRange();r.selectNodeContents(document.querySelector('p'));"
        "return r.getBoundingClientRect().width}") / 10
    return {"texto": texto, "largura": round(largura, 1), "d": "".join(d)}


def principal():
    guardado = json.loads(SAIDA.read_text("utf-8")) if SAIDA.exists() else {}
    fonte = base64.b64encode(FONTE.read_bytes()).decode()
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        pagina = navegador.new_page()
        novo = {n: frase(pagina, fonte, *v) for n, v in FRASES.items()}
        navegador.close()
    if "kanji" in guardado:
        novo["kanji"] = guardado["kanji"]
    SAIDA.write_text(json.dumps(novo, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(", ".join(f"{n} {v['largura']}" for n, v in novo.items()))


if __name__ == "__main__":
    principal()
