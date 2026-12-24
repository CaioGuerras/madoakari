"""Servidores Plex da configuração: quem está tocando, imagens e encerrar. Lista vazia = nada disto roda.

O Plex é lido pela rede, por uma linha própria para cada servidor: um que não responde nunca atrasa nem apaga os outros. A chave do
servidor fica num arquivo só do dono (0600) e vai apenas no cabeçalho, nunca em endereço, erro ou registro. O Plex diz o que está
convertendo, mas não o porquê: aqui os "motivos" são o que mudou no arquivo."""
import http.client
import json
import os
import re
import threading
import time
from urllib.parse import quote, urlencode, urlsplit

import conf
import fontes

VALE = 30            # s: leitura mais velha que isto = servidor sem resposta
LEMBRA = 6 * 3600    # s com a ficha de um título na memória
TETO = 16 << 20      # bytes por resposta
TIPOS = {"movie": "Movie", "episode": "Episode"}      # música e foto ficam de fora
CODEC = {"dca": "dts", "vobsub": "dvdsub", "srt": "subrip", "pgs": "pgssub"}
COR = {"smpte2084": "HDR10", "arib-std-b67": "HLG", "bt709": "SDR"}
BASE_DV = {1: "WithHDR10", 2: "WithSDR", 4: "WithHLG", 6: "WithHDR10"}


class Recusou(RuntimeError):
    def __init__(self, codigo):
        super().__init__(f"plex respondeu {codigo}")
        self.codigo = codigo


FALHA = (OSError, http.client.HTTPException, ValueError, Recusou)


def sim(x):
    return x in (True, 1, "1", "true")


def num(x, tipo=int):
    try:
        return tipo(x)
    except (TypeError, ValueError):
        return None


def mil(x):
    """kbps do Plex em bits por segundo."""
    x = num(x, float)
    return round(x * 1000) if x and x > 0 else None


def lista(x):
    return [i for i in x if isinstance(i, dict)] if isinstance(x, list) else []


def obra(titulo, ano=None):
    """O nome da obra como o histórico guarda."""
    return fontes.titulo({"Name": titulo, "ProductionYear": ano}) if ano else titulo


def escolhido(l):
    return next((x for x in l if sim(x.get("selected"))), l[0] if l else {})


def faixa(s, n):
    """Uma faixa do Plex com os nomes do Jellyfin."""
    marca = (s.get("languageTag") or "").casefold()
    dv = "DOVI" + BASE_DV.get(num(s.get("DOVIBLCompatID")), "") if sim(s.get("DOVIPresent")) else None
    return {"Type": {1: "Video", 2: "Audio", 3: "Subtitle"}.get(num(s.get("streamType"))), "Index": n, "Codec": CODEC.get(s.get("codec"), s.get("codec")),
            "Width": num(s.get("width")), "Height": num(s.get("height")), "VideoRangeType": dv or COR.get(s.get("colorTrc")),
            "BitDepth": num(s.get("bitDepth")), "Profile": (s.get("profile") or "").title() or None,
            "AverageFrameRate": num(s.get("frameRate"), float), "BitRate": mil(s.get("bitrate")), "Channels": num(s.get("channels")),
            "Language": marca if marca in fontes.IDIOMAS else s.get("languageCode"), "IsDefault": sim(s.get("default")),
            "IsExternal": bool(s.get("key")), "Title": s.get("title"), "IsForced": sim(s.get("forced"))}


def fonte(midia, parte, tocando, com_legenda=False):
    """(arquivo no formato do Jellyfin, faixa de áudio, faixa de legenda). `tocando` = as faixas desta sessão: dizem quais foram escolhidas.
    Legenda em uso que o Plex não identifica fica como "não informada", nunca como desligada."""
    faixas = lista(parte.get("Stream"))
    r = {"Container": parte.get("container") or midia.get("container"), "Size": num(parte.get("size")), "Bitrate": mil(midia.get("bitrate")),
         "MediaStreams": [faixa(s, n) for n, s in enumerate(faixas)]}
    ids = {str(s["id"]) for s in tocando if sim(s.get("selected")) and s.get("id") is not None}
    usa = {num(s.get("streamType")): n for n, s in enumerate(faixas) if str(s.get("id")) in ids}
    com_legenda = com_legenda or not tocando or any(num(s.get("streamType")) == 3 and sim(s.get("selected")) for s in tocando)
    return r, usa.get(2), usa.get(3, None if com_legenda else -1)


def mudou(conv, arq, ts):
    """O que o servidor fez com o arquivo, em palavras."""
    if sim(ts.get("error")):
        return ["a conversão falhou no servidor"]
    v, a, r = arq.get("video") or {}, arq.get("audio") or {}, []
    if conv["video"]:
        if v.get("codec") != conv["vcodec"]:
            r.append(f"vídeo de {v.get('codec') or '?'} para {conv['vcodec'] or '?'}")
        if v.get("res") and conv["res"] and v["res"] != conv["res"]:
            r.append(f"imagem de {v['res']} para {conv['res']}")
        r = r or [f"vídeo refeito em {conv['vcodec'] or '?'}"]
    if ts.get("subtitleDecision") == "burn":
        r.append("legenda gravada na imagem")
    if conv["audio"]:
        if a.get("codec") != conv["acodec"]:
            r.append(f"áudio de {a.get('codec') or '?'} para {conv['acodec'] or '?'}")
        elif a.get("canais") != conv["canais"] and conv["canais"]:
            r.append(f"áudio de {a.get('canais') or '?'} para {conv['canais']}")
        else:
            r.append(f"áudio refeito em {conv['acodec'] or '?'}")
    if not r and conv["conteiner"] and conv["conteiner"] != arq.get("conteiner"):
        r.append(f"formato de {arq.get('conteiner') or '?'} para {conv['conteiner']}")
    return r


class Plex:
    def __init__(self, n, nome, endereco, segredo):
        u = urlsplit(endereco)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise ValueError("endereço do Plex")
        self.n, self.nome, self.fonte = n, nome, f"px:{n}:"
        self.casa, self.seguro, self.raiz = (u.hostname, u.port or (443 if u.scheme == "https" else 32400)), u.scheme == "https", u.path.rstrip("/")
        self.segredo, self.servico = os.path.expanduser(segredo), "Plex"
        self.leitura, self.nasceu, self.fichas, self.passe, self.nomes = (0, {}), time.time(), {}, (0, False), (0, {})
        self.rotulo = nome if "plex" in nome.casefold() else f"Plex {nome}"
        self.chave_ruim = False      # a última leitura falhou por causa da chave, não por queda

    def pedir(self, metodo, caminho, prazo=10):
        """(tipo, corpo). Não segue desvio: a chave só vai ao endereço da configuração."""
        chave = conf.segredo(self.segredo)
        c = (http.client.HTTPSConnection if self.seguro else http.client.HTTPConnection)(*self.casa, timeout=prazo)
        try:
            c.request(metodo, self.raiz + caminho, headers={"X-Plex-Token": chave, "Accept": "application/json", "X-Plex-Product": conf.NOME,
                                                            "X-Plex-Client-Identifier": conf.NOME.casefold()})
            r = c.getresponse()
            corpo = r.read(TETO + 1)
        finally:
            c.close()
        if r.status // 100 != 2 or len(corpo) > TETO:
            raise Recusou(r.status)
        return r.getheader("Content-Type") or "", corpo

    def ler(self, caminho, prazo=10):
        r = json.loads(self.pedir("GET", caminho, prazo)[1])
        r = r.get("MediaContainer") if isinstance(r, dict) else None
        if not isinstance(r, dict):
            raise ValueError("resposta do Plex")
        return r

    def ficha(self, item):
        """O título na biblioteca: arquivo original e imagens. Vazio = não deu para ler; a sessão aparece com o que ela mesma diz."""
        quando, r = self.fichas.get(item, (0, {}))
        if time.time() - quando > (LEMBRA if r else 60):
            try:
                r = (lista(self.ler(f"/library/metadata/{item}").get("Metadata")) or [{}])[0]
            except FALHA:
                r = {}
            if len(self.fichas) > 500:
                self.fichas.clear()
            self.fichas[item] = (time.time(), r)
        return r

    def encerra(self):
        """Encerrar pelo painel é do Plex Pass. Pergunta ao servidor uma vez por hora."""
        if time.time() - self.passe[0] > 3600:
            try:
                self.passe = (time.time(), sim(self.ler("/").get("myPlexSubscription")))
            except FALHA:
                self.passe = (time.time() - 3540, self.passe[1])      # tenta de novo em um minuto
        return self.passe[1]

    def tocando(self):
        return [s for s in lista(self.ler("/status/sessions").get("Metadata"))
                if (s.get("type") in TIPOS or sim(s.get("live")) or s.get("type") == "clip") and (s.get("User") or s.get("Player"))]

    def quem(self, s):
        """O nome de quem toca. Servidor sem dono manda a pessoa vazia: vale o nome da conta que o aparelho usa."""
        nome = (s.get("User") or {}).get("title")
        if not nome:
            conta = str((s.get("Player") or {}).get("userID"))
            if time.time() - self.nomes[0] > (3600 if conta in self.nomes[1] else 60):
                try:
                    self.nomes = (time.time(), {str(a.get("id")): a["name"] for a in self.gente()})
                except FALHA:
                    self.nomes = (time.time(), self.nomes[1])
            nome = self.nomes[1].get(conta)
        return str(nome or "Sem conta")

    @staticmethod
    def sessao(s):
        return str((s.get("Session") or {}).get("id") or "")

    def sessoes(self):
        r = {}
        for s in self.tocando():
            r[self.chave(s)] = self.traduzir(s)
        return r

    def chave(self, s):
        limpo = lambda x: re.sub(r"[^\w.-]", "_", str(x or ""))  # noqa: E731
        return f"{self.fonte}{limpo(self.sessao(s) or s.get('sessionKey'))}:{limpo(s.get('ratingKey') or s.get('sessionKey'))}"

    def original(self, s, midia, parte):
        """Convertendo, a sessão descreve o que sai. O arquivo de verdade vem da biblioteca."""
        item = str(s.get("ratingKey") or "")
        midias = lista(self.ficha(item).get("Media")) if item.isdecimal() else []
        m = next((x for x in midias if str(x.get("id")) == str(midia.get("id"))), midias[0] if midias else None)
        partes = lista((m or {}).get("Part"))
        return (m, next((x for x in partes if str(x.get("id")) == str(parte.get("id"))), partes[0])) if partes else (midia, parte)

    def traduzir(self, s):
        ts, p, vivo = s.get("TranscodeSession") or {}, s.get("Player") or {}, sim(s.get("live"))
        midia = escolhido(lista(s.get("Media")))
        parte = escolhido(lista(midia.get("Part")))
        m, pt = self.original(s, midia, parte) if ts and not vivo else (midia, parte)
        arq = fontes.descrever(*fonte(m, pt, lista(parte.get("Stream")), bool(ts.get("subtitleDecision"))))
        # refazendo a imagem, o tamanho dela só vem na mídia da sessão, e só quando a mídia já descreve o que sai
        sai = midia if parte.get("decision") == "transcode" else {}
        conv = fontes.conversao(ts and {
            "IsVideoDirect": ts.get("videoDecision") != "transcode", "IsAudioDirect": ts.get("audioDecision") != "transcode",
            "Container": ts.get("container"), "VideoCodec": CODEC.get(ts.get("videoCodec"), ts.get("videoCodec")),
            "AudioCodec": CODEC.get(ts.get("audioCodec"), ts.get("audioCodec")), "AudioChannels": num(ts.get("audioChannels")),
            "Width": num(ts.get("width")) or num(sai.get("width")), "Height": num(ts.get("height")) or num(sai.get("height")),
            "Bitrate": mil(sai.get("bitrate")) or mil((s.get("Session") or {}).get("bandwidth")),
            "CompletionPercentage": num(ts.get("progress"), float), "HardwareAccelerationType": ts.get("transcodeHwEncoding")}, arq)
        if conv:
            conv.update(motivos=mudou(conv, arq, ts), vezes=round(num(ts.get("speed"), float) or 0, 1) or None)
        dur, pos = (num(s.get("duration")) or 0) / 1000 or None, num(s.get("viewOffset"))
        pos = None if pos is None or vivo else pos / 1000
        serie = s.get("type") == "episode"
        capa = str(s.get("grandparentRatingKey" if serie else "ratingKey") or "")
        capa = f"p{self.n}-{capa}" if not vivo and re.fullmatch(r"\d{1,12}", capa) else None
        nome = fontes.titulo({"Name": midia.get("channelTitle") or s.get("title")} if vivo else {
            "Type": "Episode", "SeriesName": s.get("grandparentTitle"), "ParentIndexNumber": num(s.get("parentIndex")),
            "IndexNumber": num(s.get("index")), "Name": s.get("title")} if serie else {"Name": s.get("title"), "ProductionYear": num(s.get("year"))})
        return {"servico": self.servico, "usuario": self.quem(s), "titulo": nome, "tipo": "TvChannel" if vivo else TIPOS.get(s.get("type"), "Video"),
                "app": f"{p.get('product') or p.get('platform') or 'Plex'} · {p.get('title') or p.get('device') or 'aparelho sem nome'}",
                "versao": p.get("version"), "modo": fontes.modo(conv), "pausado": p.get("state") == "paused", "pos": pos, "dur": None if vivo else dur,
                "pct": min(100, round(100 * pos / dur)) if dur and pos is not None else None, "pct_aprox": False,
                "ip": p.get("address") if sim(p.get("local")) else p.get("remotePublicAddress") or p.get("address"),
                "capa": capa, "capa2": capa, "tem_fundo": bool(capa and s.get("art")), "qualidade": fontes.qualidade(arq), "arquivo": arq, "conversao": conv,
                "aceita": ["encerrar", "motivo"] if self.sessao(s) and self.encerra() else [], **dict(zip(("banda", "banda_de"), fontes.banda(arq, conv)))}

    def gente(self):
        """As contas com nome deste servidor. O Plex também lista quem já saiu."""
        return [a for a in lista(self.ler("/accounts").get("Account")) if a.get("name")]

    def contas(self):
        return {a["name"].casefold() for a in self.gente()}

    def paginas(self, caminho, passo=500):
        """Uma lista grande, página por página."""
        ini = 0
        while True:
            r = self.ler(f"{caminho}{'&' if '?' in caminho else '?'}X-Plex-Container-Start={ini}&X-Plex-Container-Size={passo}", 60)
            l = lista(r.get("Metadata"))
            yield from l
            ini += len(l)
            if not l or ini >= (num(r.get("totalSize")) or 0):
                return

    def biblioteca(self):
        """Filmes e séries no formato da tabela `obras`. O histórico do servidor tem o que cada conta terminou de ver; o que ficou pela
        metade só aparece da conta dona da chave."""
        vistos = set()
        for x in self.paginas("/status/sessions/history/all?sort=viewedAt:desc"):
            # também pelo nome: obra que saiu e voltou ganha outro número
            if x.get("type") == "episode":
                vistos |= {str(x.get("grandparentKey") or "").rpartition("/")[2], ("Series", x.get("grandparentTitle"))}
            elif x.get("type") == "movie":
                vistos |= {str(x.get("ratingKey")), ("Movie", obra(x.get("title"), str(x.get("originallyAvailableAt") or "")[:4]))}
        r = []
        for s in lista(self.ler("/library/sections/all").get("Directory")):
            tipo, chave = {"movie": "Movie", "show": "Series"}.get(s.get("type")), str(s.get("key"))
            for x in self.paginas(f"/library/sections/{chave}/all") if tipo and chave.isdecimal() else ():
                item, ano = str(x.get("ratingKey")), num(x.get("year"))
                if not x.get("title") or not re.fullmatch(r"\d{1,12}", item):
                    continue
                nome = obra(x["title"], ano if tipo == "Movie" else None)
                visto = item in vistos or (tipo, nome) in vistos or any(num(x.get(k)) for k in ("viewCount", "viewedLeafCount", "viewOffset", "lastViewedAt"))
                r.append((nome, f"p{self.n}-{item}", ano, tipo, int(bool(x.get("thumb"))), int(bool(x.get("art"))), num(x.get("addedAt")), int(visto)))
        return r

    def imagem(self, tipo, item, largura):
        """(código, tipo, corpo) da capa ou do fundo, já no tamanho."""
        try:
            onde = self.ficha(item).get("thumb" if tipo == "capa" else "art")
            if not isinstance(onde, str) or not onde.startswith("/"):
                return 404, "", b""
            altura = largura * 3 // 2 if tipo == "capa" else largura * 9 // 16
            q = urlencode({"url": onde, "width": largura, "height": altura, "minSize": 1, "upscale": 0, "format": "jpeg"}, quote_via=quote)
            return 200, *self.pedir("GET", f"/photo/:/transcode?{q}", 20)
        except FALHA as e:
            return getattr(e, "codigo", 502), "", b""

    def encerrar(self, sessao, motivo):
        self.pedir("POST", "/status/sessions/terminate?" + urlencode({"sessionId": sessao, **({"reason": motivo} if motivo else {})}, quote_via=quote))

    def atualizar(self):
        t = time.time()
        novas = self.sessoes()
        if t >= self.leitura[0]:
            self.leitura = (t, novas)

    def recente(self, agora=None):
        return (agora or time.time()) - self.leitura[0] <= VALE

    def calado(self, agora=None):
        """Desde quando não responde, para a tela. None = está bem, ou o painel acabou de ligar."""
        desde = max(self.leitura[0], self.nasceu)
        return {"nome": self.nome, "desde": int(desde), **({"chave": True} if self.chave_ruim else {})} if (agora or time.time()) - desde > VALE else None

    def vigiar(self, parar, ritmo, erro):
        ultimo = None
        while not parar.is_set():
            t = time.time()
            try:
                self.atualizar()
                ultimo, self.chave_ruim = None, False
            except Exception as e:  # noqa: BLE001 — servidor fora do ar: a tela avisa e a próxima volta tenta de novo
                if type(e) is not ultimo:      # um registro por tipo de falha, não um a cada 10 s
                    erro(f"plex {self.n}", e)
                self.chave_ruim = isinstance(e, (conf.SemChave, FileNotFoundError, PermissionError)) or isinstance(e, Recusou) and e.codigo in (401, 403)
                ultimo = type(e)
            while not parar.wait(1) and time.time() - t < ritmo():
                pass

    def comecar(self, parar, ritmo, erro):
        self.nasceu = time.time()
        threading.Thread(target=self.vigiar, args=(parar, ritmo, erro), daemon=True).start()


def abrir(lista_):
    r = {n: Plex(n, x.get("nome") or f"Plex {n}", x["endereco"], x["segredo"]) for n, x in enumerate(lista_, 1)}
    for p in r.values():
        p.servico = "Plex" if len(r) == 1 else p.rotulo
    return r


SERVIDORES = abrir(conf.PLEX)


def de(chave):
    """O servidor de uma chave `px:<n>:…` ou de uma imagem `p<n>-…`. None = não é daqui."""
    m = re.match(r"(?:px:(\d{1,2}):|p(\d{1,2})-)", chave if isinstance(chave, str) else "")
    return SERVIDORES.get(int(m[1] or m[2])) if m else None
