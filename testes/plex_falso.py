"""Servidor Plex de mentira, com as respostas da documentação oficial. Serve aos testes e à bancada:
`python3 testes/plex_falso.py PORTA`."""
import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

CHAVE = "chave-de-mentira"
JPEG = b"\xff\xd8\xff\xe0de mentira\xff\xd9"
VIDEO = {"id": 1, "streamType": 1, "index": 0, "codec": "hevc", "width": 3840, "height": 2160, "bitrate": 18000, "bitDepth": 10, "profile": "main 10",
         "frameRate": 23.976, "colorTrc": "smpte2084"}
AUDIO = {"id": 2, "streamType": 2, "index": 1, "codec": "eac3", "channels": 6, "bitrate": 640, "languageTag": "pt-BR", "languageCode": "por", "selected": True,
         "displayTitle": "Português (EAC3 5.1)"}
LEG = {"id": 3, "streamType": 3, "index": 2, "codec": "srt", "languageTag": "pt-BR", "languageCode": "por", "displayTitle": "Português (SRT)", "selected": True}


def midia(*faixas, conteiner="mkv", taxa=18800, **k):
    return [{"id": 10, "container": conteiner, "bitrate": taxa, "width": 3840, "height": 2160, "videoCodec": "hevc", "audioCodec": "eac3", **k,
             "Part": [{"id": 20, "container": conteiner, "file": "/filmes/Filme.mkv", "size": 9_000_000_000, "Stream": [dict(f) for f in faixas]}]}]


def ficha(item=501, **k):
    return {"ratingKey": str(item), "type": "movie", "title": "O Castelo Animado", "year": 2004, "duration": 7_140_000,
            "thumb": f"/library/metadata/{item}/thumb/1700000000", "art": f"/library/metadata/{item}/art/1700000000", "Media": midia(VIDEO, AUDIO, LEG), **k}


def visto(item, titulo, **k):
    """Uma linha do histórico do servidor. Episódio não traz o número da série, só o caminho dela."""
    return {"ratingKey": str(item), "type": "movie", "title": titulo, "originallyAvailableAt": "2004-11-20", "accountID": 2, "viewedAt": 1_799_000_000, **k}


def sessao(n=1, quem="conta-teste", **k):
    """Tocando direto. Os números vêm como texto ou número: o Plex manda dos dois jeitos."""
    return {**ficha(), "sessionKey": str(n), "viewOffset": 1_785_000, "User": {"id": "7", "title": quem},
            "Player": {"address": "192.168.1.20", "remotePublicAddress": "203.0.113.9", "local": False, "state": "playing", "product": "Plex for Android (TV)",
                       "platform": "Android", "title": "SHIELD da sala", "version": "10.20.1", "machineIdentifier": "m1"},
            "Session": {"id": f"s{n}", "bandwidth": 19500, "location": "wan"}, **k}


def convertendo(n=1, quem="conta-teste", **k):
    """Convertendo, `Media` da sessão descreve o que sai; o original só aparece na biblioteca. Como no Plex 1.43, o tamanho da imagem refeita vem só ali."""
    saida = midia({**VIDEO, "codec": "h264", "width": 1920, "height": 1080, "decision": "transcode"}, {**AUDIO, "codec": "aac", "channels": 2, "decision": "transcode"},
                  conteiner="mpegts", taxa=8200, width=1920, height=1080, videoCodec="h264", audioCodec="aac")
    saida[0]["Part"][0]["decision"] = "transcode"
    return sessao(n, quem, **{"Media": saida, "TranscodeSession": {
        "key": "/transcode/sessions/x", "throttled": False, "progress": 42.5, "speed": 2.4, "videoDecision": "transcode", "audioDecision": "transcode",
        "container": "mpegts", "videoCodec": "h264", "audioCodec": "aac", "audioChannels": 2, "error": False, "transcodeHwEncoding": "vaapi"}, **k})


class Falso(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, porta=0):
        self.tocando, self.fichas, self.passe, self.obedece, self.contas = [], {"501": ficha()}, True, True, ["", "conta-teste", "Olga"]
        self.biblioteca, self.historico = {}, []      # biblioteca = {"1": ("movie", [fichas])}
        self.quebra, self.pedidos, self.mortos = None, [], []      # quebra = código que toda resposta passa a dar
        super().__init__(("127.0.0.1", porta), Mao)
        threading.Thread(target=self.serve_forever, args=(.02,), daemon=True).start()

    @property
    def endereco(self):
        return f"http://127.0.0.1:{self.server_port}"

    def fechar(self):
        self.shutdown()
        self.server_close()


class Mao(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def dar(self, codigo, corpo=b"", tipo="application/json", **cab):
        corpo = json.dumps({"MediaContainer": corpo}).encode() if isinstance(corpo, dict) else corpo
        self.send_response(codigo)
        for k, v in {"Content-Type": tipo, "Content-Length": len(corpo), **cab}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(corpo)

    def pagina(self, l, q):
        ini, quer = int(q.get("X-Plex-Container-Start", 0)), int(q.get("X-Plex-Container-Size", 50))
        l, tudo = l[ini:ini + quer], len(l)
        self.dar(200, {"size": len(l), "totalSize": tudo, "offset": ini, **({"Metadata": l} if l else {})})

    def atender(self):
        s, u = self.server, urlsplit(self.path)
        s.pedidos.append((self.command, self.path))
        if s.quebra:
            return self.dar(s.quebra, b"", Location="http://127.0.0.1:9/")
        if self.headers.get("X-Plex-Token") != CHAVE:
            return self.dar(401)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if self.command == "POST" and u.path == "/status/sessions/terminate":
            if not s.passe:
                return self.dar(401)
            if not any(x["Session"]["id"] == q.get("sessionId") for x in s.tocando):
                return self.dar(404)
            s.mortos.append(q)
            if s.obedece:
                s.tocando = [x for x in s.tocando if x["Session"]["id"] != q["sessionId"]]
            return self.dar(200)
        if u.path == "/status/sessions":
            return self.dar(200, {"size": len(s.tocando), **({"Metadata": s.tocando} if s.tocando else {})})
        if u.path == "/":
            return self.dar(200, {"friendlyName": "Servidor de mentira", "myPlexSubscription": s.passe})
        if u.path == "/status/sessions/history/all":
            return self.pagina(s.historico, q)
        if u.path == "/library/sections/all":
            return self.dar(200, {"Directory": [{"key": k, "type": t, "title": f"Pasta {k}"} for k, (t, _) in s.biblioteca.items()]})
        if (m := re.fullmatch(r"/library/sections/(\d+)/all", u.path)) and m[1] in s.biblioteca:
            return self.pagina(s.biblioteca[m[1]][1], q)
        if u.path == "/accounts":
            return self.dar(200, {"Account": [{"id": n, "name": x} for n, x in enumerate(s.contas)]})
        if u.path == "/photo/:/transcode":
            return self.dar(200, JPEG, "image/jpeg")
        if (m := re.fullmatch(r"/library/metadata/(\d+)", u.path)) and m[1] in s.fichas:
            return self.dar(200, {"Metadata": [s.fichas[m[1]]]})
        self.dar(404)

    do_GET = do_POST = atender


if __name__ == "__main__":
    f = Falso(int(sys.argv[1]))
    print(f.endereco, flush=True)
    threading.Event().wait()
