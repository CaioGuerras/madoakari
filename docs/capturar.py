"""Tira as fotos do README a partir da demonstração (demo.py). Nunca usa dado de verdade.

    pip install playwright && playwright install chromium      (e o pacote libwebp, que traz cwebp e img2webp)
    python3 docs/capturar.py                 todas as fotos e a animação
    python3 docs/capturar.py mapa hoje       só estas telas

Sobe a demonstração numa porta livre, num fuso em que já é noite (as janelas só têm graça à noite), abre o Chromium sem
janela e grava em docs/imagens/. A animação (acende.webp) é a tela Agora no instante em que Iara começa a assistir e, depois,
no instante em que alguém encerra essa sessão. Confira cada imagem com os olhos antes de publicar.

A demonstração roda com o Python de PAINEL_PYTHON (padrão: o mesmo deste script).
"""
import datetime
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import zoneinfo

from playwright.sync_api import sync_playwright

RAIZ = pathlib.Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "docs" / "imagens"
PC, CEL = {"width": 1280, "height": 800}, {"width": 390, "height": 844}
TELAS = {"agora": 800, "hoje": 800, "historico": 800, "numeros": 800, "mapa": 768, "servidor": 670, "ajustes": 676}       # altura do recorte
NO_CELULAR = ("agora", "historico", "mapa")
FUSOS = ("America/Sao_Paulo", "America/New_York", "America/Los_Angeles", "Pacific/Honolulu", "Pacific/Midway", "Pacific/Auckland", "Pacific/Noumea",
         "Australia/Brisbane", "Asia/Tokyo", "Asia/Singapore", "Asia/Bangkok", "Asia/Dhaka", "Asia/Karachi", "Asia/Dubai", "Europe/Moscow",
         "Africa/Cairo", "Europe/London", "Atlantic/Azores", "Atlantic/Cape_Verde", "Asia/Kolkata", "America/Halifax", "America/Chicago", "America/Denver")


def fuso_da_noite():
    return next((f for f in FUSOS if datetime.datetime.now(zoneinfo.ZoneInfo(f)).hour in (20, 21)), FUSOS[0])


def porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def abrir(navegador, fuso, tamanho, escala):
    cel = tamanho is CEL
    pagina = navegador.new_context(viewport=tamanho, device_scale_factor=escala, timezone_id=fuso, locale="pt-BR", service_workers="block",
                                   is_mobile=cel, has_touch=cel).new_page()
    pagina.on("pageerror", lambda e: sys.exit(f"erro na página: {e}"))
    return pagina


def ir(pagina, porta, tela):
    pagina.goto(f"http://localhost:{porta}/#{tela}")
    pagina.wait_for_selector(f"#tela[data-pronto={tela}]", timeout=15000)
    pagina.wait_for_timeout(1300)


def webp(png, destino, qualidade=86):
    subprocess.run(["cwebp", "-quiet", "-m", "6", "-q", str(qualidade), "-sharp_yuv", str(png), "-o", str(destino)], check=True)


def pessoas(pagina):
    return int(pagina.inner_text("h1").split()[0])


def filmar(navegador, porta, fuso, pasta):
    """Quadros da tela Agora, cada um com o tempo que ficou de pé: antes, Iara acende, uma pausa, Iara apaga."""
    ve, mexe = abrir(navegador, fuso, PC, 1.5), abrir(navegador, fuso, PC, 1)
    ir(ve, porta, "agora")
    antes, quadros = pessoas(ve), []

    def quadro(ms):
        arq = pasta / f"q{len(quadros):03}.png"
        ve.screenshot(path=arq)
        quadros.append((arq, ms))

    def esperar(quantos):
        ate = time.monotonic() + 60
        while pessoas(ve) != quantos:
            if time.monotonic() > ate:
                sys.exit("a animação não chegou ao ponto esperado")
            time.sleep(.03)
        for _ in range(7):
            quadro(90)

    quadro(1800)
    esperar(antes + 1)
    for _ in range(3):
        ve.wait_for_timeout(850)
        quadro(1000)
    ir(mexe, porta, "agora")
    ficha = mexe.locator("article, section, li", has=mexe.get_by_text("Cartas para Júpiter")).last
    alvo = ficha.get_by_role("button", name="Encerrar", exact=True)
    (alvo if alvo.count() else mexe.get_by_role("button", name="Encerrar", exact=True).last).click()
    mexe.get_by_role("button", name="Encerrar agora").click()
    esperar(antes)
    quadro(1200)
    lista = [p for arq, ms in quadros for p in ("-d", str(ms), "-lossy", "-q", "80", "-m", "6", str(arq))]
    subprocess.run(["img2webp", "-loop", "0", *lista, "-o", str(SAIDA / "acende.webp")], check=True, stdout=subprocess.DEVNULL)


def principal(pedidas):
    porta, fuso = porta_livre(), fuso_da_noite()
    SAIDA.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as pasta, sync_playwright() as p:
        pasta = pathlib.Path(pasta)
        demo = subprocess.Popen([os.environ.get("PAINEL_PYTHON") or sys.executable, str(RAIZ / "demo.py"), "--porta", str(porta), "--fuso", fuso],
                                stdout=subprocess.PIPE, text=True)
        try:
            demo.stdout.readline()      # a linha "Demonstração em …" sai quando ela já atende
            navegador = p.chromium.launch()
            if not pedidas or "acende" in pedidas:
                filmar(navegador, porta, fuso, pasta)
            for tamanho, antes, telas in ((PC, "", TELAS), (CEL, "celular-", NO_CELULAR)):
                pagina = abrir(navegador, fuso, tamanho, 2)
                for tela in telas:
                    if not pedidas or antes + tela in pedidas:
                        ir(pagina, porta, tela.replace("ajustes", "aparelhos"))
                        pagina.screenshot(path=pasta / "foto.png", clip={"x": 0, "y": 0, **tamanho, **({} if antes else {"height": TELAS[tela]})})
                        webp(pasta / "foto.png", SAIDA / f"{antes}{tela}.webp")
            navegador.close()
        finally:
            demo.terminate()
            demo.wait(10)
    for arq in sorted(SAIDA.glob("*.webp")):
        print(f"{arq.name:26} {arq.stat().st_size / 1024:6.0f} KB")


if __name__ == "__main__":
    principal(set(sys.argv[1:]))
