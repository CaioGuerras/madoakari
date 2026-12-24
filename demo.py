"""Madoakari de demonstração: o painel de verdade, com gente, obras e servidores inventados.

    python3 demo.py                 abre em http://localhost:8302
    python3 demo.py --porta 9000    noutra porta

Não precisa de nada instalado além do Python, não tem login, só atende nesta máquina e não fala com a internet.
Tudo fica numa pasta temporária que some ao fechar (Ctrl+C). Mensagem e encerrar funcionam: a janela apaga mesmo.
"""
import argparse
import json
import os
import pathlib
import secrets
import signal
import sys
import tempfile
import threading
import time
import types

AQUI = pathlib.Path(__file__).resolve().parent


def sem_criptografia():
    """O login usa o pacote `cryptography`. A demonstração não tem login: sem o pacote, entra um módulo vazio no lugar."""
    try:
        import cryptography.hazmat.primitives.asymmetric  # noqa: F401
    except ImportError:
        for nome in ("cryptography", "cryptography.hazmat", "cryptography.hazmat.primitives", "cryptography.hazmat.primitives.asymmetric"):
            sys.modules[nome] = types.ModuleType(nome)
        nada = type("Nada", (), {})      # só os nomes que o módulo do login cita ao abrir: conferir uma passkey aqui dá erro, nunca "certo"
        sys.modules["cryptography.hazmat.primitives"].__dict__.update(hashes=nada, serialization=nada)
        sys.modules["cryptography.hazmat.primitives.asymmetric"].__dict__.update(
            ec=types.SimpleNamespace(EllipticCurvePublicKey=nada), rsa=types.SimpleNamespace(RSAPublicKey=nada),
            ed25519=types.SimpleNamespace(Ed25519PublicKey=nada), padding=nada)


def montar(pasta, porta, fuso):
    """Escreve a configuração na pasta temporária e liga os servidores de mentira. Devolve os que falam a língua do Jellyfin, na ordem da configuração."""
    sys.path[:0] = [str(AQUI), str(AQUI / "demo")]
    import jellyfin_falso
    from plex_falso import CHAVE
    chave = secrets.token_hex(16)
    casa, praia, sitio, porao = [*(jellyfin_falso.Jellyfin(chave, n) for n in ("Casa", "Praia")), jellyfin_falso.Emby(chave, "Sítio"), jellyfin_falso.Plex()]
    for nome, valor in (("jellyfin", chave), ("plex", CHAVE)):
        with open(os.open(pasta / nome, os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
            f.write(valor)

    def ficha(nome, servidor, segredo="jellyfin"):
        return {"nome": nome, "endereco": servidor.endereco, "segredo": str(pasta / segredo)}

    (pasta / "config.json").write_text(json.dumps({
        "nome": "Madoakari", "origem": f"http://localhost:{porta}", "porta": porta, "pasta": str(pasta / "dados"), "fuso": fuso, "dono": "Ana",
        "jellyfin": [ficha("Casa", casa), ficha("Praia", praia)], "emby": [ficha("Sítio", sitio)], "plex": [ficha("Porão", porao, "plex")]}))
    os.environ |= {"PAINEL_CONFIG": str(pasta / "config.json"), "TZ": fuso}
    time.tzset()
    return casa, praia, sitio


def carga_de_mentira(mundo, sessoes):
    def ler(self, relogio=None):
        conv = sum("TranscodingInfo" in s and not s["TranscodingInfo"]["IsVideoDirect"] for s in sessoes())
        onda = .12 * ((time.time() / 7) % 2 - 1)
        return {"programa": "Jellyfin", "ligado": int(time.time()) - 9 * mundo.DIA, "nucleos": round(.5 + 1.3 * conv + onda, 2),
                "nucleosConversao": round(1.3 * conv + onda / 2, 2) if conv else 0, "total": 16, "memoria": int(2.6 * 2**30), "processos": conv, "maquina": 21 + 9 * conv}
    return ler


def preparar(pasta, porta=8302, fuso="America/Sao_Paulo"):
    """Devolve o painel pronto para atender, com o coletor já ligado."""
    sem_criptografia()
    pasta = pathlib.Path(pasta)
    falsos = montar(pasta, porta, fuso)
    import mundo
    import avisos
    import carga
    import coletor
    import conf
    import dados
    import fontes
    import jelly
    import plex
    import servidor
    fontes.lugar = lambda ip: mundo.DE_QUEM.get(ip, (None, None))      # os endereços são os reservados para exemplo: nenhuma base os conhece
    carga.Carga.ler, carga.TOTAL = carga_de_mentira(mundo, falsos[0].sessoes), 16
    conf.AVISA, avisos.telegram = True, lambda texto: None      # mostra a tela dos avisos, mas nenhum sai daqui
    c, agora = dados.abrir(), int(time.time())
    mundo.semear(c, dados, agora)
    with c:      # quem já estava assistindo quando a demonstração abriu
        for falso, painel in zip(falsos, (jelly.PRINCIPAL, *jelly.SERVIDORES.values())):
            for n, item, seg, (quem, _, x, t, e, *_r) in falso.cena():
                _no_meio(c, f"{painel.fonte}{n}:{falso.fora(item)}", quem, mundo.titulo(x, t, e), agora - seg, agora)
        quem, x, t, e, fracao = mundo.DO_PLEX
        for n in plex.SERVIDORES:
            _no_meio(c, f"px:{n}:s1:702", quem, mundo.titulo(x, t, e), agora - mundo.SERIES[x][2] * 60 * fracao, agora)
    c.close()
    s = servidor.criar(porta, modo_bancada=True, segredo=secrets.token_hex(16))      # só aceita ligação desta máquina

    class Aberto(servidor.Pedido):
        def autorizado(self):
            return True

    s.RequestHandlerClass, s.modo_bancada = Aberto, False
    threading.Thread(target=coletor.rodar, args=(dados.BANCO, s.pulso, None, avisos.telegram), daemon=True).start()
    return s


def _no_meio(c, chave, quem, titulo, inicio, agora):
    c.execute("insert into agora values(?,?,?,null,?)", (chave, int(inicio), agora, json.dumps({"usuario": quem, "titulo": titulo, "app": ""}, ensure_ascii=False)))


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--porta", type=int, default=8302)
    a.add_argument("--fuso", default="America/Sao_Paulo", help="fuso do histórico, no formato Continente/Cidade")
    o = a.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())
    with tempfile.TemporaryDirectory(prefix="madoakari-demo-", ignore_cleanup_errors=True) as pasta:
        s = preparar(pasta, o.porta, o.fuso)
        print(f"Demonstração em http://localhost:{o.porta}  (Ctrl+C fecha e apaga tudo)", flush=True)
        try:
            s.serve_forever()
        except KeyboardInterrupt:
            print()
