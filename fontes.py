"""Quem está assistindo, lido direto do Jellyfin e do estado do Stremio/Nuvio, com tudo o que eles informam.

Cada sessão sai como um dicionário simples. O que a fonte não informa sai None, e a tela escreve "não informado".
O IP só existe aqui dentro, para virar cidade; quem grava é o coletor, que não o recebe na lista de campos."""
import datetime as dt
import http.client
import ipaddress
import json
import os
import re
import sys
import time
from urllib.parse import urlsplit

import conf

STREMIO, GEO, _u = conf.STREMIO, conf.GEO, urlsplit(conf.JELLYFIN_ENDERECO)
if _u.scheme not in ("http", "https") or not _u.hostname:
    sys.exit("config.json: o endereço do Jellyfin começa com http:// ou https://")
RAIZ = _u.path.rstrip("/")      # Jellyfin atrás de um caminho: https://casa.exemplo/jellyfin

# Motivo da conversão em palavras. {v} e {a} são os codecs do arquivo; {l}, o formato da legenda.
MOTIVOS = {
    "ContainerNotSupported": "o app não abre o formato do arquivo ({c})", "VideoCodecNotSupported": "o app não abre vídeo em {v}",
    "AudioCodecNotSupported": "o app não abre áudio em {a}", "SubtitleCodecNotSupported": "a legenda ({l}) precisa ser gravada na imagem",
    "AudioIsExternal": "o áudio está em arquivo separado", "SecondaryAudioNotSupported": "o app só toca a primeira faixa de áudio",
    "VideoProfileNotSupported": "o app não abre este perfil de {v}", "VideoLevelNotSupported": "nível do vídeo acima do que o app aceita",
    "VideoResolutionNotSupported": "resolução acima do que o app aceita", "VideoBitDepthNotSupported": "o app não abre esta profundidade de cor",
    "VideoFramerateNotSupported": "quadros por segundo acima do que o app aceita", "RefFramesNotSupported": "quadros de referência demais para o app",
    "AnamorphicVideoNotSupported": "o app não abre vídeo anamórfico", "InterlacedVideoNotSupported": "o app não abre vídeo entrelaçado",
    "AudioChannelsNotSupported": "canais de áudio acima do que o app aceita", "AudioProfileNotSupported": "o app não abre este perfil de {a}",
    "AudioSampleRateNotSupported": "o app não aceita a frequência do áudio", "AudioBitDepthNotSupported": "o app não aceita a profundidade do áudio",
    "ContainerBitrateExceedsLimit": "o arquivo passa do limite de banda escolhido no app",
    "VideoBitrateNotSupported": "o vídeo passa do limite de banda do app", "AudioBitrateNotSupported": "o áudio passa do limite de banda do app",
    "UnknownVideoStreamInfo": "o arquivo não diz como é o vídeo", "UnknownAudioStreamInfo": "o arquivo não diz como é o áudio",
    "DirectPlayError": "o app tentou tocar direto e falhou", "VideoRangeTypeNotSupported": "o app não abre {h}",
    "VideoCodecTagNotSupported": "o app não abre esta marcação de {v}", "StreamCountExceedsLimit": "faixas demais no arquivo para o app"}
CODECS = {"h264": "H.264", "hevc": "HEVC", "av1": "AV1", "vp9": "VP9", "mpeg4": "MPEG-4", "mpeg2video": "MPEG-2", "eac3": "E-AC-3",
          "ac3": "AC-3", "aac": "AAC", "dts": "DTS", "truehd": "TrueHD", "flac": "FLAC", "opus": "Opus", "mp3": "MP3", "subrip": "SRT",
          "ass": "ASS", "ssa": "SSA", "pgssub": "PGS", "hdmv_pgs_subtitle": "PGS", "webvtt": "WebVTT", "mov_text": "texto MP4",
          "dvdsub": "VobSub", "dvd_subtitle": "VobSub"}
HDR = {"DOVI": "Dolby Vision", "DOVIWithHDR10": "Dolby Vision + HDR10", "DOVIWithHLG": "Dolby Vision + HLG", "DOVIWithSDR": "Dolby Vision + SDR",
       "DOVIWithEL": "Dolby Vision", "DOVIWithHDR10Plus": "Dolby Vision + HDR10+", "HDR10Plus": "HDR10+",
       # os nomes do Emby
       "Hdr10": "HDR10", "Hdr10Plus": "HDR10+", "HyperLogGamma": "HLG", "DolbyVision": "Dolby Vision", "None": None}
IDIOMAS = {"por": "português", "pt": "português", "pt-br": "português (Brasil)", "pob": "português (Brasil)", "eng": "inglês", "en": "inglês",
           "jpn": "japonês", "ja": "japonês", "spa": "espanhol", "es": "espanhol", "fre": "francês", "fra": "francês", "ger": "alemão",
           "deu": "alemão", "ita": "italiano", "kor": "coreano", "chi": "chinês", "zho": "chinês", "rus": "russo"}


def chave():
    if not conf.JELLYFIN:
        raise RuntimeError("jellyfin desligado na configuração")
    if not conf.JELLYFIN_SEGREDO and not hasattr(conf.DA_CASA, "chave_jellyfin"):
        raise RuntimeError("config.json: falta o arquivo com a chave do Jellyfin")
    return f'MediaBrowser Token="{conf.segredo(conf.JELLYFIN_SEGREDO) if conf.JELLYFIN_SEGREDO else conf.DA_CASA.chave_jellyfin()}"'


def ligar(prazo):
    """Conexão com o Jellyfin. Não segue desvio: a chave só vai ao endereço da configuração."""
    return (http.client.HTTPSConnection if _u.scheme == "https" else http.client.HTTPConnection)(_u.hostname, _u.port, timeout=prazo)


def pedir(caminho):
    """GET no Jellyfin. A chave nunca sai em erro nem em log."""
    c = ligar(60)
    try:
        c.request("GET", RAIZ + caminho, headers={"Authorization": chave()})
        r = c.getresponse()
        corpo = r.read()
    finally:
        c.close()
    if r.status != 200:
        raise RuntimeError(f"jellyfin respondeu {r.status}")
    return json.loads(corpo)


def mandar(caminho, corpo=None):
    """POST no Jellyfin. Dar certo aqui só diz que o Jellyfin recebeu, não que o aparelho obedeceu."""
    c = ligar(15)
    try:
        c.request("POST", RAIZ + caminho, json.dumps(corpo or {}), {"Authorization": chave(), "Content-Type": "application/json"})
        r = c.getresponse()
        r.read()
    finally:
        c.close()
    if r.status not in (200, 204):
        raise RuntimeError(f"jellyfin respondeu {r.status}")


def aceita(s):
    """O que dá para fazer nesta sessão. O campo só fica verdadeiro com o canal do app aberto neste momento."""
    if not s.get("SupportsMediaControl", s.get("SupportsRemoteControl")):      # o segundo nome é o do Emby
        return []
    return (["mensagem"] if "DisplayMessage" in (s.get("SupportedCommands") or []) else []) + ["encerrar"]


def titulo(it):
    if it.get("Type") == "Episode":
        return f"{it.get('SeriesName')} S{it.get('ParentIndexNumber') or 0:02d}E{it.get('IndexNumber') or 0:02d} · {it.get('Name')}"
    nome, ano = f"{it.get('Name')}", f" ({it['ProductionYear']})" if it.get("ProductionYear") else ""
    return nome if ano and nome.endswith(ano) else nome + ano      # sem ficha na internet, o nome é o do arquivo e já traz o ano


def resolucao(w, h):
    w, h = w or 0, h or 0
    return "4K" if w >= 3200 or h >= 2000 else "1080p" if w >= 1800 or h >= 1000 else "720p" if w >= 1200 or h >= 700 \
        else f"{h}p" if h else None


def codec(x):
    return CODECS.get((x or "").lower(), (x or "").upper()) or None


def canais(n):
    return {1: "mono", 2: "estéreo", 6: "5.1", 8: "7.1"}.get(n, f"{n} canais") if n else None


def idioma(x):
    return None if (x or "und").lower() == "und" else IDIOMAS.get(x.lower(), x)


def descrever(fonte, faixa_audio=None, faixa_leg=None):
    """O arquivo tocado (MediaSource) em campos simples. Faixa None = o app não informou qual."""
    st = fonte.get("MediaStreams") or []
    v = next((s for s in st if s.get("Type") == "Video"), None)
    audios = [s for s in st if s.get("Type") == "Audio"]
    por = {s.get("Index"): s for s in st}
    suposto = faixa_audio is None or faixa_audio < 0
    a = next((s for s in audios if s.get("IsDefault")), audios[0] if audios else None) if suposto else por.get(faixa_audio)
    l = por.get(faixa_leg) if faixa_leg is not None and faixa_leg >= 0 else None
    cor = v and (v.get("VideoRangeType") or v.get("ExtendedVideoType"))      # Jellyfin | Emby
    r = {"conteiner": (fonte.get("Container") or "").split(",")[0].upper() or None, "tamanho": fonte.get("Size"), "bitrate": fonte.get("Bitrate"),
         "video": v and {"codec": codec(v.get("Codec")), "res": resolucao(v.get("Width"), v.get("Height")), "larg": v.get("Width"),
                         "alt": v.get("Height"), "hdr": HDR.get(cor, cor), "bits": v.get("BitDepth"),
                         "perfil": v.get("Profile"), "fps": round(v["AverageFrameRate"], 2) if v.get("AverageFrameRate") else None,
                         "bitrate": v.get("BitRate")},
         "audio": a and {"codec": codec(a.get("Codec")), "canais": canais(a.get("Channels")), "idioma": idioma(a.get("Language")),
                         "bitrate": a.get("BitRate"), "suposto": suposto, "faixas": len(audios)},
         "legenda": None if faixa_leg is None else {"desligada": True} if faixa_leg < 0 else
         {"codec": codec((l or {}).get("Codec")), "idioma": idioma((l or {}).get("Language")), "externa": bool((l or {}).get("IsExternal")),
          "titulo": ((l or {}).get("Title") or None), "forcada": bool((l or {}).get("IsForced"))}}
    if r["video"] and r["video"]["hdr"] in ("Unknown", ""):
        r["video"]["hdr"] = None
    return r


def conversao(ti, arq):
    """O que o servidor está fazendo com o arquivo. None = toca direto."""
    if not ti:
        return None
    v, a, l = arq.get("video") or {}, arq.get("audio") or {}, arq.get("legenda") or {}
    texto = {"v": v.get("codec") or "?", "a": a.get("codec") or "?", "c": arq.get("conteiner") or "?", "l": l.get("codec") or "imagem",
             "h": v.get("hdr") or "HDR"}
    fps, orig = ti.get("Framerate"), v.get("fps")
    acel = ti.get("HardwareAccelerationType") or (ti.get("VideoEncoder") if ti.get("VideoEncoderIsHardware") else None)      # Jellyfin | Emby
    # o Jellyfin lista por que não tocou direto; a faixa que seguiu sem mudança não é culpa de ninguém
    ilesos = {m for m, direto in (("VideoCodecNotSupported", "IsVideoDirect"), ("AudioCodecNotSupported", "IsAudioDirect")) if ti.get(direto)}
    return {"video": not ti.get("IsVideoDirect"), "audio": not ti.get("IsAudioDirect"),
            "motivos": list(dict.fromkeys(MOTIVOS.get(m, m).format(**texto) for m in ti.get("TranscodeReasons") or [] if m not in ilesos)),
            "conteiner": (ti.get("Container") or "").upper() or None, "vcodec": codec(ti.get("VideoCodec")),
            "acodec": codec(ti.get("AudioCodec")), "canais": canais(ti.get("AudioChannels")),
            "res": resolucao(ti.get("Width"), ti.get("Height")), "bitrate": None if ti.get("IsVideoDirect") else ti.get("Bitrate"), "fps": fps,
            "vezes": round(fps / orig, 1) if fps and orig else None, "pronto": round(ti["CompletionPercentage"]) if ti.get("CompletionPercentage") else None,
            "placa": None if not acel or acel == "none" else acel}


def banda(arq, conv):
    """(bits por segundo, de onde veio). Com o vídeo copiado, o Bitrate do Jellyfin é o limite pedido, não o que sai."""
    if conv and conv["video"]:
        return conv["bitrate"], "conversão"
    return ((arq.get("video") or {}).get("bitrate") if conv else None) or arq.get("bitrate"), "arquivo"


def modo(conv):
    if not conv:
        return "direto"
    return "convertendo vídeo" if conv["video"] else "áudio convertido" if conv["audio"] else "só o formato"


def qualidade(arq):
    v = arq.get("video")
    return " ".join(x for x in (v["res"], v["codec"], v["hdr"]) if x) or None if v else None


class Fontes:
    """Guarda os dados de cada arquivo em memória: ler o mesmo item a cada 3 s não custa nada ao Jellyfin."""

    def __init__(self, pedir_=pedir, stremio=STREMIO, chave="jf:", marca="", emby=False):
        self.pedir, self.stremio, self._arq, self._conta = pedir_, stremio, {}, None
        self.comeco, self.marca, self.emby, self.servico = chave, marca and f"{marca}-", emby, "Jellyfin"

    def item(self, item):
        """Segunda versão de um filme não aparece na busca por ID: só com uma conta junto (visto em 22/12)."""
        r = self.pedir(f"/Items?Ids={item}&Fields=MediaSources")["Items"]
        if r:
            return r[0]
        if not self._conta:
            us = self.pedir("/Users")
            self._conta = next((u["Id"] for u in us if (u.get("Policy") or {}).get("IsAdministrator")), us[0]["Id"])
        return self.pedir(f"/Users/{self._conta}/Items/{item}" if self.emby else f"/Items/{item}?userId={self._conta}")

    def arquivo(self, item, msid=None):
        """(MediaSource tocado, duração em s)."""
        if item not in self._arq or self._arq[item][2] < time.time() - 6 * 3600:
            i = self.item(item)
            if len(self._arq) > 500:
                self._arq.clear()
            self._arq[item] = (i.get("MediaSources") or [], (i.get("RunTimeTicks") or 0) / 1e7, time.time())
        fs, dur, _ = self._arq[item]
        return next((f for f in fs if f.get("Id") == msid), fs[0] if fs else {}), dur or None

    def tentar(self, item, msid):
        try:
            return self.arquivo(item, msid)
        except Exception as e:  # noqa: BLE001 — sem o arquivo a sessão aparece igual, com os detalhes "não informado"
            print(f"arquivo tocado: {type(e).__name__}", file=sys.stderr, flush=True)
            return {}, None

    def jellyfin(self):
        r = {}
        for s in self.pedir("/Sessions?activeWithinSeconds=900"):
            it = s.get("NowPlayingItem")
            if not it or not s.get("UserName"):
                continue
            ps = s.get("PlayState") or {}
            fonte, _ = self.tentar(it["Id"], ps.get("MediaSourceId")) if it.get("Type") != "TvChannel" else ({}, None)
            fonte = fonte or {"Container": it.get("Container"), "MediaStreams": it.get("MediaStreams")}
            arq = descrever(fonte, ps.get("AudioStreamIndex"), ps.get("SubtitleStreamIndex"))
            conv = conversao(s.get("TranscodingInfo"), arq)
            dur, pos = (it.get("RunTimeTicks") or 0) / 1e7 or None, ps.get("PositionTicks")
            pos = None if pos is None else pos / 1e7
            r[f"{self.comeco}{s['Id']}:{it['Id']}"] = {
                "servico": self.servico, "usuario": s["UserName"], "titulo": titulo(it), "tipo": it.get("Type"),
                "app": f"{s.get('Client')} · {s.get('DeviceName')}", "versao": s.get("ApplicationVersion"),
                "modo": modo(conv), "pausado": bool(ps.get("IsPaused")), "pos": pos, "dur": dur,
                "pct": min(100, round(100 * pos / dur)) if dur and pos is not None else None, "pct_aprox": False,
                "ip": s.get("RemoteEndPoint"), "capa": f"{self.marca}{it.get('SeriesId') or it['Id']}", "capa2": f"{self.marca}{it['Id']}",
                "qualidade": qualidade(arq), "arquivo": arq, "conversao": conv, "aceita": aceita(s),
                **dict(zip(("banda", "banda_de"), banda(arq, conv)))}
        return r

    def nuvio(self):
        """Addon do Stremio/Nuvio: não informa faixa nem posição; o progresso é estimado pelo pedaço do arquivo pedido."""
        try:
            with open(self.stremio) as f:
                a = json.load(f)
        except (OSError, ValueError):
            return {}
        if time.time() - a.get("atualizado", 0) > 120:
            return {}
        r = {}
        for t in a.get("telas", []):
            fonte, dur = self.tentar(t["item"], t.get("msid")) if t.get("item") else ({}, None)
            arq = descrever(fonte)
            arq["audio"] = None        # a faixa padrão do arquivo não diz o que a pessoa escolheu lá
            pct = t.get("pos")
            r[f"st:{t['id']}"] = {
                "servico": "Stremio/Nuvio", "usuario": t["usuario"], "titulo": t["titulo"], "tipo": None, "app": t["app"], "versao": None,
                "modo": "direto", "pausado": False, "pct": pct, "pct_aprox": True, "pos": pct * dur / 100 if pct is not None and dur else None,
                "dur": dur, "ip": t.get("ip"), "capa": t.get("serie") or t.get("item"), "capa2": t.get("item"),
                "qualidade": qualidade(arq), "arquivo": arq, "conversao": None, "banda": arq["bitrate"], "banda_de": "arquivo"}
        return r


_geo = {"db": None, "quando": 0}
CREDITOS = {"DBIP": ("IP Geolocation by DB-IP", "https://db-ip.com"), "GeoLite2": ("GeoLite2, da MaxMind", "https://www.maxmind.com")}


def _base():
    import maxminddb
    if not _geo["db"] or _geo["quando"] != os.path.getmtime(GEO):          # a base troca todo mês
        _geo.update(db=maxminddb.open_database(GEO), quando=os.path.getmtime(GEO))
    return _geo["db"]


def credito():
    """As bases gratuitas de cidades pedem o nome e o link na tela que usa os dados."""
    try:
        tipo = _base().metadata().database_type if GEO else ""
    except Exception:  # noqa: BLE001 — sem base não há o que creditar; quem reclama dela é o lugar()
        return None
    return next(({"texto": t, "endereco": e} for k, (t, e) in CREDITOS.items() if tipo.startswith(k)), None)


def cidade(ip):
    return lugar(ip)[0]


def instante(texto):
    """A hora que o Jellyfin manda, em segundos. O Python 3.10 não lê o "Z" nem as sete casas que vêm nela."""
    return dt.datetime.fromisoformat(re.sub(r"\.\d+", "", texto).replace("Z", "+00:00")).timestamp()


def abertos(pedir=pedir):
    """Últimos apps abertos, mesmo sem nada tocando. O Jellyfin guarda uns dias. Serve só para saber a cidade."""
    r = []
    for s in pedir("/Sessions"):
        if s.get("UserName") and s.get("LastActivityDate") and s.get("RemoteEndPoint"):
            r.append({"usuario": s["UserName"], "visto": instante(s["LastActivityDate"]), "ip": s["RemoteEndPoint"], "app": f"{s.get('Client') or ''} · {s.get('DeviceName') or ''}"})
    return r


def lugar(ip):
    """(cidade, (lat, lon)) pela base local (db-ip lite): o IP nunca vai a terceiros. None = não dá para saber.
    A coordenada só vem com cidade conhecida (sem ela, a base dá o meio do país). É o centro da cidade, nunca o lugar da pessoa."""
    ip = re.sub(r"^\[?(?:::ffff:)?([^\]]*?)\]?(?::\d+)?$", r"\1", ip or "") if (ip or "").count(":") < 2 or "ffff" in (ip or "") else ip
    try:
        end = ipaddress.ip_address(ip)
    except ValueError:
        return None, None
    if ip == conf.VPS:
        return "pela VPS", None
    if not end.is_global:
        return "rede local", None
    if not GEO:
        return None, None
    try:
        g = _base().get(ip) or {}
    except Exception as e:  # noqa: BLE001 — sem base, a cidade fica "não informada"
        print(f"cidade: {type(e).__name__}", file=sys.stderr, flush=True)
        return None, None
    pt = lambda x: (x or {}).get("names", {}).get("pt-BR") or (x or {}).get("names", {}).get("en")  # noqa: E731
    partes = (pt(g.get("city")), pt((g.get("subdivisions") or [None])[0]), (g.get("country") or {}).get("iso_code"))
    ponto = g.get("location") or {}
    onde = (ponto["latitude"], ponto["longitude"]) if partes[0] and "latitude" in ponto and "longitude" in ponto else None
    return ", ".join(x for x in partes if x) or None, onde
