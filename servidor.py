#!/usr/bin/env python3
"""servidor.py [--porta N | --socket] [--bancada] [--sem-coletor] | --convite: API e telas, só nesta máquina.

Sem login, tudo responde 401; só abrem a tela de entrada e os arquivos dela (ABERTOS), que não têm dado de ninguém.
A máquina é compartilhada: outros usuários também alcançam o 127.0.0.1. Com --bancada vale também a chave de teste
(arquivo `chave` na pasta do painel, 0600) no cabeçalho X-Chave ou no cookie; ela nunca aparece em log nem na tela.
Para a internet é --socket: arquivo 0600 em pasta 0700, que só este usuário alcança, e nunca junto com --bancada."""
import argparse
import datetime as dt
import errno
import gzip
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import signal
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
import acoes  # noqa: E402
import avisos  # noqa: E402
import bancada  # noqa: E402
import carga  # noqa: E402
import coletor  # noqa: E402
import conf  # noqa: E402
import dados  # noqa: E402
import entrada  # noqa: E402
import fontes  # noqa: E402
import lugares  # noqa: E402
import mapa  # noqa: E402
import rede  # noqa: E402
import vigia  # noqa: E402

AQUI = os.path.dirname(os.path.realpath(__file__))
TIPOS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json; charset=utf-8",
         ".json": "application/json"}
TROCAR = (".html", ".js", ".webmanifest")      # nestes, {{NOME}} e {{FUSO}} vêm do config.json e {{V}} é a versão das telas
ENCOLHE = re.compile(r"application/|text/(?!event-stream)|image/svg")      # vai em gzip quando passa de 1 kB
UM_DIA, UM_ANO = "private, max-age=86400", "private, max-age=31536000, immutable"
ABERTOS = {"/entrar.js", "/entrar.css", "/app.webmanifest", "/fontes/manrope.woff2", "/icones/icone.svg", "/icones/192.png",
           "/icones/512.png", "/icones/apple.png", "/.well-known/assetlinks.json"}      # o último diz ao Android qual app é o nosso
IMAGENS = ("image/jpeg", "image/png", "image/webp")      # SVG não: roda código dentro do painel
TRAVAS = [threading.Lock() for _ in range(32)]      # uma imagem, um pedido por vez
TELAS_ABERTAS = 30      # ligações ao vivo ao mesmo tempo; cada uma ocupa uma linha de execução
CSP = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


def chave(pasta=dados.PASTA):
    os.makedirs(pasta, mode=0o700, exist_ok=True)
    p = f"{pasta}/chave"
    try:
        with os.fdopen(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(32))
    except FileExistsError:
        pass
    with open(p) as f:
        return f.read().strip()


_VERSAO = (None, "")


def versao():
    """Muda quando qualquer arquivo de telas/ muda. Vai no endereço (?v=): o aparelho guarda o arquivo e só baixa de novo o que mudou."""
    global _VERSAO
    marca = tuple(sorted((a.name, a.stat().st_mtime_ns, a.stat().st_size) for a in os.scandir(f"{AQUI}/telas") if a.is_file()))
    if marca != _VERSAO[0]:
        soma = hashlib.sha256(f"{conf.NOME} {conf.FUSO}".encode())
        for nome, *_ in marca:
            with open(f"{AQUI}/telas/{nome}", "rb") as f:
                soma.update(nome.encode() + f.read())
        _VERSAO = (marca, soma.hexdigest()[:10])
    return _VERSAO[1]


def inteiro(q, nome, padrao, menor, maior):
    try:
        return max(menor, min(maior, int(q.get(nome, padrao))))
    except (TypeError, ValueError):
        raise ValueError(nome) from None


class Pedido(BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version = "painel", "", "HTTP/1.1"
    timeout = 900      # o nginx da frente reaproveita a ligação por 14 min (keepalive_timeout): aqui tem de ser mais

    def log_message(self, *a):      # nada de endereço nem de busca em log
        pass

    def cabecalhos(self, codigo, *extras):
        self.send_response(codigo)
        for k, v in (("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", CSP),
                     ("Cross-Origin-Resource-Policy", "same-origin"), *extras):
            self.send_header(k, v)
        self.end_headers()

    def responder(self, codigo, corpo, tipo="application/json; charset=utf-8", cache="no-store", biscoito=None, extras=()):
        if not isinstance(corpo, bytes):
            corpo = json.dumps(corpo, ensure_ascii=False).encode()
        # só no GET: resposta de POST pode levar convite, e segredo não se comprime junto com texto de quem pede
        if self.command != "POST" and len(corpo) > 1000 and ENCOLHE.match(tipo):
            extras = (*extras, ("Vary", "Accept-Encoding"))
            if re.search(r"\bgzip\b(?!\s*;\s*q=0(\.0*)?\s*(,|$))", self.headers.get("Accept-Encoding") or ""):
                corpo, extras = gzip.compress(corpo, 5, mtime=0), (*extras, ("Content-Encoding", "gzip"))
        self.cabecalhos(codigo, ("Content-Type", tipo), ("Content-Length", str(len(corpo))), ("Cache-Control", cache), *extras,
                        *([("Set-Cookie", biscoito)] if biscoito else []))
        if self.command != "HEAD":
            self.wfile.write(corpo)

    def do_GET(self):
        self.tratar(self.ver)

    do_HEAD = do_GET

    def do_POST(self):
        self.tratar(self.mudar)

    def tratar(self, fazer):
        try:
            if (self.headers.get("Host") or "").rsplit(":", 1)[0] not in ("127.0.0.1", "localhost", conf.HOST):
                return self.responder(401, {"erro": "endereço errado"})
            u = urlsplit(self.path)
            fazer(u.path, {k: v[0] for k, v in parse_qs(u.query).items()})
        except ValueError as e:
            self.responder(400, {"erro": f"pedido inválido: {e}"})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as e:  # noqa: BLE001 — a tela recebe o erro sem detalhe interno
            print(f"{time.strftime('%F %T')} api: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            self.responder(500, {"erro": "falha interna"})

    def autorizado(self):
        biscoitos = self.headers.get("Cookie") or ""
        if entrada.sessao(entrada.token(biscoitos)):
            return True
        if not self.server.modo_bancada:
            return False
        m = re.search(r"(?:^|;\s*)assistindo=([^;]+)", biscoitos)
        veio = self.headers.get("X-Chave") or (m[1] if m else "")
        return hmac.compare_digest(veio.encode(), self.server.chave.encode())

    def ver(self, caminho, q):
        if caminho in ABERTOS:
            return self.arquivo(caminho, v=q.get("v"))
        if not self.autorizado():
            return self.arquivo("/entrar.html", 401) if caminho == "/" else self.responder(401, {"erro": "sem login"})
        if caminho == "/api/vivo":
            return self.vivo()
        if caminho.startswith("/api/"):
            return self.api(caminho[5:], q)
        if m := re.fullmatch(r"/(capa|fundo)/([0-9a-f]{32}|[jep]\d{1,2}-(?:[0-9a-f]{32}|\d{1,12}))", caminho):
            return self.imagem(*m.groups(), inteiro(q, "l", 300, 40, 1600))
        return self.arquivo(caminho, v=q.get("v"))

    def mudar(self, caminho, _):
        """Tudo que grava é do login. O cabeçalho próprio e a origem impedem que outro site mande por trás."""
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 <= n <= 20000:
            self.close_connection = True
            return self.responder(413, {"erro": "pedido grande demais"})
        corpo = self.rfile.read(n)
        if self.headers.get("X-Painel") != "1" or self.headers.get("Origin", conf.ORIGEM) != conf.ORIGEM:
            return self.responder(403, {"erro": "pedido de fora"})
        corpo = json.loads(corpo or b"{}")
        if not isinstance(corpo, dict):
            raise ValueError("corpo")
        tk = entrada.token(self.headers.get("Cookie"))
        if caminho == "/api/entrar/opcoes":
            return self.responder(*entrada.opcoes_entrada())
        if caminho == "/api/cadastro/opcoes":
            return self.responder(*entrada.opcoes_cadastro(corpo.get("convite")))
        if caminho in ("/api/entrar", "/api/entrar/senha", "/api/cadastro"):
            if caminho == "/api/entrar/senha":
                codigo, r, novo = entrada.entrar_senha(corpo, self.headers.get("X-Real-IP"))
            else:
                codigo, r, novo = (entrada.entrar if caminho == "/api/entrar" else entrada.cadastrar)(corpo)
            return self.responder(codigo, r, biscoito=entrada.cookie(novo) if novo else None)
        if not self.autorizado():
            return self.responder(401, {"erro": "sem login"})
        if caminho == "/api/sair":
            entrada.sair(tk)
            return self.responder(200, {"ok": True}, biscoito=entrada.cookie("", 0))
        if caminho == "/api/convite":
            return self.responder(200, {"link": entrada.convite(), "minutos": entrada.CONVITE // 60})
        if caminho == "/api/remover":
            return self.responder(*entrada.remover(corpo.get("id")))
        if caminho == "/api/senha":
            return self.responder(*entrada.mudar_senha(corpo, tk))
        if caminho == "/api/avisos":
            c = dados.abrir(self.server.banco)
            try:
                avisos.mudar(c, corpo)
                return self.responder(200, avisos.tela(c))
            finally:
                c.close()
        if caminho in ("/api/mensagem", "/api/encerrar"):
            codigo, r = acoes.fazer(caminho[5:], corpo, so_teste=self.server.modo_bancada)
            self.server.pulso.acorda.set()      # lê de novo já, para a janela apagar sem esperar
            return self.responder(codigo, r)
        self.responder(404, {"erro": "não existe"})

    def vivo(self):
        """Empurra cada leitura para a tela. Quando ninguém mudou, vai só a hora e a carga: gasta pouco no celular."""
        p = self.server.pulso
        if p.olhando >= TELAS_ABERTAS:
            return self.responder(503, {"erro": "telas demais"})
        self.close_connection = True
        self.cabecalhos(200, ("Content-Type", "text/event-stream; charset=utf-8"), ("Cache-Control", "no-store"), ("Connection", "close"),
                        ("X-Accel-Buffering", "no"))
        if self.command == "HEAD":
            return
        p.entrar()
        c = dados.abrir(self.server.banco)
        try:
            volta, antes = p.volta, None
            while self.autorizado():      # login encerrado fecha a ligação na leitura seguinte
                r = coletor.ao_vivo(c, com_teste=self.server.modo_bancada)
                gente = json.dumps(r["gente"], ensure_ascii=False)
                if gente == antes:
                    del r["gente"]
                antes = gente
                self.wfile.write(f"data: {json.dumps(r, ensure_ascii=False)}\n\n".encode())
                self.wfile.flush()
                volta = p.esperar(volta, 15)
            self.wfile.write(b"event: saiu\ndata: 1\n\n")
        finally:
            p.sair()
            c.close()

    def api(self, rota, q):
        if rota == "conta":
            return self.responder(200, entrada.conta(entrada.token(self.headers.get("Cookie"))))
        c = dados.abrir(self.server.banco)
        try:
            agora, so = int(time.time()), rede.servicos(q.get("servidor"))
            em = self.server.modo_bancada and q.get("em")
            if em:
                agora = int(dt.datetime.fromisoformat(em).replace(tzinfo=dados.FUSO).timestamp())
            if rota == "agora":
                r = bancada.instante(c, agora) if em else coletor.ao_vivo(c, com_teste=self.server.modo_bancada)
            elif rota == "dia":
                r = dados.dia(c, dt.date.fromisoformat(q["data"]) if q.get("data") else dados.dia_de(agora), so)
                r["agora"] = agora
            elif rota == "historico":
                r = dados.historico(c, q.get("pessoa"), q.get("obra"), inteiro(q, "antes", 0, 0, 1 << 40) or None,
                                    inteiro(q, "limite", 60, 1, 500), inteiro(q, "antesId", 0, 0, 1 << 40), so)
            elif rota == "numeros":
                r = dados.numeros(c, inteiro(q, "dias", 30, 0, 3660), agora, so)
            elif rota == "servidor":
                r = {"agora": agora, "programa": conf.SERVIDOR, "dividida": conf.DIVIDIDA, "total": carga.TOTAL, "serie": carga.serie(c, agora), **carga.motivos(c, agora)}
            elif rota == "moradores":
                r = {"nomes": dados.moradores(c), "por": {s["servico"]: dados.moradores(c, servicos=rede.servicos(s["servico"])) for s in rede.lista()}}
            elif rota == "avisos":
                r = {"agora": agora, **avisos.tela(c)}
            elif rota == "nunca":
                r = {"agora": agora, **dados.nunca_vistos(c)}
            elif rota == "lugares":
                r = {"agora": agora, **lugares.tela(c, agora, self.server.modo_bancada)}
            elif rota == "mapa":
                dias = inteiro(q, "dias", 30, 0, 3660)
                r = {"agora": agora, "credito": fontes.credito(), **(bancada.mapa_estimado(c, dias, agora) if em else mapa.tela(c, dias, agora, self.server.modo_bancada))}
            else:
                return self.responder(404, {"erro": "não existe"})
        finally:
            c.close()
        self.responder(200, r)

    def imagem(self, tipo, item, largura):
        """Enquanto gera um tamanho novo, o Jellyfin entrega o arquivo vazio ou cortado a quem pede junto: aqui vai um pedido
        por vez para cada imagem, e a incompleta é pedida de novo. Imagem quebrada nunca sai (o aparelho a guardaria por 7 dias)."""
        with TRAVAS[hash((tipo, item, largura)) % len(TRAVAS)]:
            for vez in range(4):
                time.sleep(vez * .15)
                codigo, tipo_img, corpo = self.pedir_imagem(tipo, item, largura)
                if codigo != 200 or tipo_img not in IMAGENS:
                    break
                if corpo and (tipo_img != "image/jpeg" or corpo.endswith(b"\xff\xd9")):
                    return self.responder(200, corpo, tipo_img, "private, max-age=604800")
        self.responder(404, {"erro": "sem imagem"})

    @staticmethod
    def pedir_imagem(tipo, item, largura):
        if vigia.marca(item):
            p = rede.de(item)
            return p.imagem(tipo, item.split("-")[1], largura) if p else (404, "", b"")
        if not conf.JELLYFIN:
            return 404, "", b""
        c = fontes.ligar(20)
        try:
            c.request("GET", f"{fontes.RAIZ}/Items/{item}/Images/{'Primary' if tipo == 'capa' else 'Backdrop/0'}?maxWidth={largura}&quality=85")
            r = c.getresponse()
            return r.status, r.getheader("Content-Type") or "", r.read()
        except http.client.IncompleteRead:
            return 200, "image/jpeg", b""
        finally:
            c.close()

    def arquivo(self, caminho, codigo=200, v=None):
        raiz = f"{AQUI}/telas"
        alvo = os.path.realpath(raiz + (caminho + "index.html" if caminho.endswith("/") else caminho))
        ext = os.path.splitext(alvo)[1]
        if ext not in TIPOS or not alvo.startswith(raiz + "/") or not os.path.isfile(alvo):
            return self.responder(404, {"erro": "não existe"})
        with open(alvo, "rb") as f:
            corpo = f.read()
        atual = versao()
        if ext in TROCAR:
            corpo = corpo.replace(b"{{NOME}}", conf.NOME.encode()).replace(b"{{V}}", atual.encode()).replace(b"{{FUSO}}", conf.FUSO.encode())
        if codigo != 200:
            return self.responder(codigo, corpo, TIPOS[ext])
        if v == atual or caminho.startswith("/fontes/"):
            return self.responder(200, corpo, TIPOS[ext], UM_ANO)
        marca = f'W/"{hashlib.sha256(corpo).hexdigest()[:20]}"'      # sem versão no endereço: pergunta sempre, baixa só se mudou
        cache = UM_DIA if caminho.startswith("/icones/") else "no-cache"
        if self.headers.get("If-None-Match") == marca:
            return self.cabecalhos(304, ("ETag", marca), ("Cache-Control", cache))
        self.responder(200, corpo, TIPOS[ext], cache, extras=(("ETag", marca),))


class NoSocket(ThreadingHTTPServer):
    """O mesmo servidor num socket Unix. A pasta 0700 é o que barra os outros usuários da máquina."""
    address_family = socket.AF_UNIX
    request_queue_size = 64     # a página pede umas 11 coisas juntas; no socket Unix, o que passa da fila (padrão 5) é recusado: 502

    def server_bind(self):
        os.makedirs(os.path.dirname(self.server_address), mode=0o700, exist_ok=True)
        with socket.socket(socket.AF_UNIX) as s:
            try:
                s.connect(self.server_address)
                raise SystemExit("já existe um servidor nesse socket")
            except FileNotFoundError:
                pass
            except ConnectionRefusedError:      # sobra de um servidor que caiu
                os.unlink(self.server_address)
        velha = os.umask(0o177)
        try:
            self.socket.bind(self.server_address)
        finally:
            os.umask(velha)
        self.server_name, self.server_port = conf.HOST, 0

    def get_request(self):
        return self.socket.accept()[0], ("socket", 0)


def criar(porta=conf.PORTA, banco=dados.BANCO, modo_bancada=False, segredo=None, sock=None, escuta="127.0.0.1"):
    if sock and modo_bancada:
        raise SystemExit("--socket é o da internet: não aceita a chave de teste")
    if modo_bancada and escuta != "127.0.0.1":
        raise SystemExit("--bancada só atende nesta máquina: tire o --escuta")
    try:
        s = NoSocket(sock, Pedido) if sock else ThreadingHTTPServer((escuta, porta), Pedido)
    except OSError as e:
        if sock or e.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(f"A porta {porta} já está em uso: ou o painel já está ligado, ou outro programa usa essa porta.\n"
                         "Para usar outra, troque “porta” e “origem” no config.json.") from None
    s.daemon_threads = True
    s.banco, s.modo_bancada, s.pulso = banco, modo_bancada, coletor.Pulso()
    s.chave = (segredo or chave()) if modo_bancada else None
    return s


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--porta", type=int, default=conf.PORTA)
    a.add_argument("--socket", nargs="?", const=f"{dados.PASTA}/site.sock", help="atende num socket privado, para o proxy da frente")
    a.add_argument("--escuta", default="127.0.0.1", metavar="IP", help="0.0.0.0 dentro de contêiner, onde quem fecha a porta é o Docker")
    a.add_argument("--bancada", action="store_true", help="aceita a chave de teste e ?em=AAAA-MM-DDTHH:MM (remonta um instante do histórico)")
    a.add_argument("--sem-coletor", action="store_true")
    a.add_argument("--convite", action="store_true", help="mostra o link de cadastro da passkey (10 min, um uso) e sai")
    a.add_argument("--conferir", action="store_true", help="testa servidores, cidades e Telegram da configuração, só com leitura, e sai")
    o = a.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())      # num contêiner o painel é o processo 1, que ignora SIGTERM sem isto
    if o.conferir:
        import conferir
        sys.exit(min(1, conferir.rodar()))
    if o.convite:
        print(entrada.convite())
        sys.exit()
    s = criar(o.porta, modo_bancada=o.bancada, sock=o.socket, escuta=o.escuta)
    dados.importar(dados.abrir())
    if not o.sem_coletor:
        threading.Thread(target=coletor.rodar, args=(dados.BANCO, s.pulso, None, avisos.telegram if conf.AVISA and not o.bancada else None), daemon=True).start()
    print(f"{conf.NOME} em {o.socket or f'http://{o.escuta}:{s.server_port}'}", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        print()
