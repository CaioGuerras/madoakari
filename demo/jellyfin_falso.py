"""Jellyfin, Emby e Plex de mentira, só com o que o painel pergunta. Atendem apenas nesta máquina e morrem com a demonstração."""
import json
import pathlib
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

AQUI = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parent / "testes")]
import mundo  # noqa: E402
import plex_falso  # noqa: E402

TIQUE = 10_000_000
QUEM_PODE = ["DisplayMessage", "Mute", "Unmute"]


def imagem(x, fundo):
    return (AQUI / "capas" / f"{x}-{'fundo' if fundo else 'capa'}.webp").read_bytes()


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S.0000000Z", time.gmtime(t))


class Jellyfin(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, chave, nome="Casa", porta=0):
        self.chave, self.nome, self.gente, self.ligou, self.encerradas = chave, nome, mundo.SERVIDORES[nome][1], time.time(), set()
        super().__init__(("127.0.0.1", porta), Mao)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def endereco(self):
        return f"http://127.0.0.1:{self.server_port}"

    def fora(self, item):
        """O número do item como este servidor escreve."""
        return item

    dentro = fora

    def cena(self):
        """Quem está na cena neste segundo: (número da sessão, item, segundos já vistos, linha da cena)."""
        t = time.time() - self.ligou
        for linha in mundo.CENA:
            quem, _, x, temp, ep, fracao, pausada, _, _, espera = linha
            if quem in self.gente and t >= espera and (n := mundo.ident(f"sessão {quem}")) not in self.encerradas:
                item = mundo.item_de(x, temp, ep)
                total = mundo.arquivo(item)[1]
                yield n, item, (total * fracao + (0 if pausada else t - espera)) % total, linha

    def sessoes(self):
        l, vendo = [], set()
        for n, item, seg, (quem, (app, aparelho), x, t, e, _, pausada, legenda, conversao, _) in self.cena():
            fonte, total = self.arquivo(item)
            serie = {"Type": "Episode", "Name": mundo.titulo(x, t, e).split(" · ")[1], "SeriesName": mundo.SERIES[x][0], "SeriesId": self.fora(mundo.ident(x)),
                     "ParentIndexNumber": t, "IndexNumber": e} if t else {"Type": "Movie", "Name": mundo.FILMES[x][0], "ProductionYear": mundo.FILMES[x][1]}
            vendo.add(quem)
            l.append(self.sessao(n, quem, app, aparelho) | {
                "NowPlayingItem": {"Id": self.fora(item), "RunTimeTicks": total * TIQUE, "Container": fonte["Container"], "MediaStreams": fonte["MediaStreams"], **serie},
                "PlayState": {"PositionTicks": int(seg * TIQUE), "IsPaused": pausada, "MediaSourceId": fonte["Id"], "AudioStreamIndex": 1,
                              "SubtitleStreamIndex": legenda, "PlayMethod": "Transcode" if conversao else "DirectPlay"},
                **({"TranscodingInfo": conversao} if conversao else {})})
        for quem in {"Gabi", "Lia"}.intersection(self.gente):      # com o app aberto, escolhendo o que ver
            l.append(self.sessao(mundo.ident(f"sessão {quem}"), quem, *mundo.PESSOAS[quem][1][0]))
        return l

    def arquivo(self, item):
        return mundo.arquivo(item)

    @staticmethod
    def sessao(n, quem, app, aparelho):
        return {"Id": n, "UserId": mundo.ident(quem), "UserName": quem, "Client": app, "DeviceName": aparelho, "ApplicationVersion": "1.0",
                "RemoteEndPoint": mundo.IP[mundo.PESSOAS[quem][0]], "LastActivityDate": iso(time.time() - 4), "PlayState": {},
                "SupportsMediaControl": True, "SupportedCommands": QUEM_PODE}


class Emby(Jellyfin):
    """O mesmo servidor com o que o Emby faz diferente: item numerado, HDR com outro nome e controle em outro campo."""
    def fora(self, item):
        return mundo.NUMERO.get(item, item)

    def dentro(self, numero):
        return next((i for i, n in mundo.NUMERO.items() if n == numero), numero)

    def arquivo(self, item):
        fonte, total = mundo.arquivo(item)
        faixas = [{**f, "ExtendedVideoType": "Hdr10" if f["VideoRangeType"] == "HDR10" else "None"} if "VideoRangeType" in f else f for f in fonte["MediaStreams"]]
        for f in faixas:
            f.pop("VideoRangeType", None)
        return fonte | {"Id": f"mediasource_{self.fora(item)}", "MediaStreams": faixas}, total

    @staticmethod
    def sessao(*de_quem):
        s = Jellyfin.sessao(*de_quem)
        s["SupportsRemoteControl"] = s.pop("SupportsMediaControl")
        return s


def obra(x, dias=400):
    nome, ano = (mundo.SERIES.get(x) or mundo.FILMES[x])[:2]
    return {"Id": mundo.ident(x), "Name": nome, "Type": "Series" if x in mundo.SERIES else "Movie", "ProductionYear": ano, "ImageTags": {"Primary": "1"},
            "BackdropImageTags": ["1"], "DateCreated": iso(time.time() - mundo.ESQUECIDOS.get(x, dias) * mundo.DIA)}


class Mao(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def dar(self, codigo, corpo=b"", tipo="application/json"):
        corpo = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def atender(self):
        s, u = self.server, urlsplit(self.path)
        p, q = u.path.strip("/").split("/"), {k: v[0] for k, v in parse_qs(u.query).items()}
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if s.chave not in self.headers.get("Authorization", "") and "Images" not in p:      # imagem o Jellyfin entrega sem chave
            return self.dar(401)
        match p:
            case ["Sessions"]:
                self.dar(200, s.sessoes())
            case ["Sessions", _, "Message"]:
                self.dar(204)
            case ["Sessions", n, "Playing", "Stop"]:
                s.encerradas.add(n)
                self.dar(204)
            case ["Users"]:
                self.dar(200, [{"Id": mundo.ident(n), "Name": n, "Policy": {"IsAdministrator": n == s.gente[0]}} for n in mundo.PESSOAS if n in s.gente])
            case ["System", "Info"]:
                self.dar(200, {"Version": "10.11.0", "ServerName": "Demonstração"})
            case ["Items", item, "Images", qual, *_] if s.dentro(item) in mundo.CAPAS:
                self.dar(200, imagem(mundo.CAPAS[s.dentro(item)], qual == "Backdrop"), "image/webp")
            case ["Users", _, "Items"]:
                self.dar(200, {"Items": [{"Id": s.fora(mundo.ident(x))} for x in (*mundo.SERIES, *mundo.FILMES) if x not in mundo.ESQUECIDOS]})
            case ["Items"] if "Ids" in q:
                self.dar(200, {"Items": [self.ficha(i) for i in map(s.dentro, q["Ids"].split(",")) if i in mundo.NUMERO]})
            case ["Items"]:
                self.dar(200, {"Items": [obra(x) | {"Id": s.fora(mundo.ident(x))} for x in (*mundo.SERIES, *mundo.FILMES)]})
            case ["Items", item] | ["Users", _, "Items", item] if s.dentro(item) in mundo.NUMERO:
                self.dar(200, self.ficha(s.dentro(item)))
            case _:
                self.dar(404)

    def ficha(self, item):
        fonte, total = self.server.arquivo(item)
        return {"Id": self.server.fora(item), "MediaSources": [fonte], "RunTimeTicks": total * TIQUE}

    do_GET = do_POST = atender


class MaoPlex(plex_falso.Mao):
    """O Plex dos testes, com a capa da demonstração no lugar da imagem de um ponto."""
    def atender(self):
        u = urlsplit(self.path)
        if u.path == "/photo/:/transcode" and self.headers.get("X-Plex-Token") == plex_falso.CHAVE:
            q = parse_qs(u.query)
            return self.dar(200, imagem(mundo.DO_PLEX[1], "/art" in q.get("url", [""])[0]), "image/webp")
        if u.path == "/status/sessions" and self.server.tocando:
            x = self.server.tocando[0]
            x["viewOffset"] = int((self.server.visto + time.time() - self.server.ligou) * 1000) % x["duration"]
        super().atender()

    do_GET = do_POST = atender


class Plex(plex_falso.Falso):
    def __init__(self):
        super().__init__()
        self.RequestHandlerClass, self.ligou = MaoPlex, time.time()
        quem, x, t, e, fracao = mundo.DO_PLEX
        nome, _, minutos, _, _ = mundo.SERIES[x]
        self.visto = minutos * 60 * fracao
        cabeca = {"type": "episode", "title": mundo.titulo(x, t, e).split(" · ")[1], "grandparentTitle": nome, "grandparentRatingKey": "700", "parentIndex": t,
                  "index": e, "duration": minutos * 60_000, "ratingKey": "702", "thumb": "/library/metadata/702/thumb/1", "art": "/library/metadata/700/art/1",
                  "grandparentThumb": "/library/metadata/700/thumb/1", "grandparentArt": "/library/metadata/700/art/1"}
        self.contas = ["", quem]
        s = plex_falso.sessao(1, quem, **cabeca)
        app, aparelho = mundo.PESSOAS[quem][1][0]
        s["Player"] |= {"remotePublicAddress": mundo.IP[mundo.PESSOAS[quem][0]], "product": app, "title": aparelho}
        self.tocando, self.fichas = [s], {"702": plex_falso.ficha(702, **cabeca)}
        serie = plex_falso.ficha(700, type="show", title=nome, year=mundo.SERIES[x][1], addedAt=int(time.time()) - 200 * mundo.DIA)
        self.biblioteca = {"1": ("show", [serie])}
