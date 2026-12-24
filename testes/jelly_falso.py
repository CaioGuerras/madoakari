"""Servidor Jellyfin de mentira que também se passa por Emby, com as respostas vistas no Jellyfin 12.4 e no Emby 4.10."""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

CHAVE = "chave-de-mentira"
JPEG = b"\xff\xd8\xff\xe0de mentira\xff\xd9"
CONTA = {"AnaLima": "a" * 32, "Olga": "b" * 32, "conta-teste": "c" * 32}


def ide(n, emby):
    """O Jellyfin usa 32 letras e números; o Emby, um número curto."""
    return str(n) if emby else f"{n:032x}"


class Falso(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, emby=False, contas=("AnaLima", "Olga", "conta-teste")):
        self.emby, self.contas, self.obedece = emby, list(contas), True
        self.quebra, self.demora, self.pedidos, self.mandados, self.tocando = None, 0, [], [], []      # quebra = código que tudo passa a dar
        self.obras = {ide(9, emby): self.obra(9, "O Castelo Animado", 2004), ide(11, emby): self.obra(11, "Cidade de Papel", 2020, "Series"),
                      ide(14, emby): {**self.obra(14, "Outra Obra", 2021), "ImageTags": {}}}
        self.vistos = {"Olga": [{"Id": ide(9, emby), "Type": "Movie"}], "AnaLima": [{"Id": ide(13, emby), "SeriesId": ide(11, emby), "Type": "Episode"}]}
        super().__init__(("127.0.0.1", 0), Mao)
        threading.Thread(target=self.serve_forever, args=(.02,), daemon=True).start()

    @property
    def endereco(self):
        return f"http://127.0.0.1:{self.server_port}"

    def fechar(self):
        self.shutdown()
        self.server_close()

    def obra(self, n, nome, ano, tipo="Movie"):
        cor = {"VideoRange": "HDR 10", "ExtendedVideoType": "Hdr10"} if self.emby else {"VideoRange": "HDR", "VideoRangeType": "HDR10"}
        video = {"Type": "Video", "Index": 0, "Codec": "hevc", "Width": 3840, "Height": 2160, "BitDepth": 10, "BitRate": 13_000_000, "AverageFrameRate": 24, **cor}
        audio = {"Type": "Audio", "Index": 1, "Codec": "aac", "Channels": 2, "Language": "por", "IsDefault": True, "BitRate": 128_000}
        fonte = {"Id": f"mediasource_{n}" if self.emby else ide(n, False), "Container": "mkv", "Size": 9_000_000, "Bitrate": 13_200_000, "MediaStreams": [video, audio]}
        return {"Id": ide(n, self.emby), "Name": nome, "Type": tipo, "ProductionYear": ano, "RunTimeTicks": 71_400_000_000, "MediaSources": [fonte],
                "DateCreated": "2026-11-02T10:00:00.0000000Z", "ImageTags": {"Primary": "x"}, "BackdropImageTags": []}

    def sessao(self, quem="conta-teste", item=9, n=1, converte=False, aparelho="TV", ip="203.0.113.9"):
        o = self.obras[ide(item, self.emby)]
        conv = {"VideoCodec": "h264", "AudioCodec": "aac", "Container": "ts", "IsVideoDirect": False, "IsAudioDirect": True, "Bitrate": 3_000_000, "Width": 1280,
                "Height": 720, "AudioChannels": 2, "CompletionPercentage": 40, "TranscodeReasons": ["VideoCodecNotSupported"],
                **({"VideoEncoder": "NVENC", "VideoEncoderIsHardware": True} if self.emby else {"HardwareAccelerationType": "nvenc", "Framerate": 48})}
        return {"Id": f"{n:032x}", "UserName": quem, "Client": "Emby Web" if self.emby else "Jellyfin Web", "DeviceName": aparelho, "ApplicationVersion": "1.0",
                "RemoteEndPoint": ip, "LastActivityDate": "2026-12-22T10:00:00.0000000Z", "SupportedCommands": ["DisplayMessage"],
                "SupportsRemoteControl" if self.emby else "SupportsMediaControl": True,
                "PlayState": {"PositionTicks": 17_850_000_000, "IsPaused": False, "MediaSourceId": o["MediaSources"][0]["Id"], "AudioStreamIndex": 1, "SubtitleStreamIndex": -1},
                "NowPlayingItem": {k: v for k, v in o.items() if k != "MediaSources"}, **({"TranscodingInfo": conv} if converte else {})}


class Mao(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def dar(self, codigo, corpo=b"", tipo="application/json", **cab):
        corpo = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
        self.send_response(codigo)
        for k, v in {"Content-Type": tipo, "Content-Length": len(corpo), **cab}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(corpo)

    def atender(self):
        s, u = self.server, urlsplit(self.path)
        corpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        s.pedidos.append((self.command, self.path))
        if s.demora:
            threading.Event().wait(s.demora)
        if s.quebra:
            return self.dar(s.quebra, b"", Location="http://127.0.0.1:9/")
        if m := re.fullmatch(r"/Items/(\w+)/Images/(Primary|Backdrop/0)", u.path):      # as capas não pedem chave
            o = s.obras.get(m[1])
            if o and m[2] == "Primary" and o["ImageTags"]:
                return self.dar(200, JPEG, "image/jpeg")
            return self.dar(500 if s.emby and m[2] == "Primary" else 404, b"nada", "text/plain")
        if self.headers.get("Authorization") != f'MediaBrowser Token="{CHAVE}"':
            return self.dar(401)
        if m := re.fullmatch(r"/Sessions/(\w+)/(Message|Playing/Stop)", u.path):
            if self.command != "POST":
                return self.dar(405)
            s.mandados.append((m[1], m[2], corpo))
            if m[2] == "Playing/Stop" and s.obedece:
                s.tocando = [x for x in s.tocando if x["Id"] != m[1]]
            return self.dar(204)
        q = {k.casefold(): v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/Sessions":
            return self.dar(200, s.tocando)
        if u.path == "/Users":
            return self.dar(200, [{"Name": x, "Id": CONTA.get(x, "d" * 32), "Policy": {"IsAdministrator": i == 0}} for i, x in enumerate(s.contas)])
        if u.path == "/Items" and "ids" in q:
            return self.dar(200, {"Items": [s.obras[x] for x in q["ids"].split(",") if x in s.obras]})
        if u.path == "/Items":
            campos = q.get("fields", "").split(",")
            return self.dar(200, {"Items": [{k: v for k, v in o.items() if k != "MediaSources" and (k != "ProductionYear" or not s.emby or k in campos)}
                                            for o in s.obras.values()]})
        if m := re.fullmatch(r"/Users/(\w+)/Items", u.path):
            quem = next((k for k, v in CONTA.items() if v == m[1]), None)
            return self.dar(200, {"Items": s.vistos.get(quem, []) if q.get("filters") == "IsPlayed" else []})
        if m := re.fullmatch(r"/Users/(\w+)/Items/(\w+)" if s.emby else r"/(Items)/(\w+)", u.path):
            return self.dar(200, s.obra(int(m[2], 10 if s.emby else 16), "Segunda versão", 2004))
        return self.dar(404)

    do_GET = do_POST = atender
