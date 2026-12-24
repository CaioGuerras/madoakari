"""O mundo da demonstração: obras, pessoas, cidades e dois meses de histórico. Tudo inventado; nenhuma obra ou pessoa daqui existe."""
import hashlib
import json
import random
import time

DIA = 86400


def ident(texto):
    """Número de item no formato do Jellyfin: 32 letras e algarismos, sempre o mesmo para o mesmo texto."""
    return hashlib.sha256(texto.encode()).hexdigest()[:32]


# ---------- obras ----------

SERIES = {      # arquivo da capa: (nome, ano, minutos por episódio, episódios por temporada, nomes dos episódios)
    "farol-de-inverno": ("Farol de Inverno", 2022, 48, 8, ["A lâmpada apagada", "Maré baixa", "O homem do bote", "Neve no convés", "Rádio mudo",
                                                          "A chave do faroleiro", "Vento sul", "Terra firme"]),
    "os-vizinhos-do-302": ("Os Vizinhos do 302", 2020, 24, 10, ["Reunião de condomínio", "O elevador", "Quem pegou a encomenda?", "Barulho às três",
                                                               "A infiltração", "Síndico por um dia", "Festa no salão", "O gato do 501", "Mudança", "Interfone"]),
    "rota-9": ("Rota 9", 2023, 52, 8, ["Quilômetro zero", "Posto fechado", "Carona", "A ponte", "Chuva de pedra", "O desvio", "Farol alto", "Fim da linha"]),
    "cozinha-da-madrugada": ("Cozinha da Madrugada", 2021, 31, 12, ["Caldo", "Pão na chapa", "O freguês das quatro", "Pimenta", "Panela velha", "Massa fresca",
                                                                  "Falta de luz", "Receita da avó", "Mesa para um", "Sal", "Sobremesa", "Portas fechadas"]),
    "orbita-baixa": ("Órbita Baixa", 2024, 57, 6, ["Noventa minutos", "Lado escuro", "Comporta B", "Sinal fraco", "Oxigênio", "Reentrada"]),
    "guardioes-do-bambu": ("Guardiões do Bambu", 2019, 23, 12, ["O broto", "A raposa e o rio", "Trilha de pedra", "O mestre dorme", "Lua cheia", "Tambores",
                                                              "A ponte de corda", "Neblina", "Dois caminhos", "O sino", "Tempestade", "Raízes"]),
}
FILMES = {      # arquivo da capa: (nome, ano, minutos)
    "a-ultima-balsa": ("A Última Balsa", 2021, 104), "cartas-para-jupiter": ("Cartas para Júpiter", 2019, 118), "o-relojoeiro": ("O Relojoeiro", 2016, 97),
    "mare-alta": ("Maré Alta", 2023, 131), "estacao-quarenta": ("Estação Quarenta", 2024, 109), "pequena-raposa": ("Pequena Raposa", 2020, 84),
    "areia-vermelha": ("Areia Vermelha", 2018, 142), "chuva-em-neon": ("Chuva em Neon", 2022, 123), "o-jardim-de-ines": ("O Jardim de Inês", 2017, 101),
    "contramao": ("Contramão", 2015, 92),
}
ESQUECIDOS = {"contramao": 390, "o-relojoeiro": 260, "areia-vermelha": 118}      # ninguém abriu; dias desde que entraram
NO_PLEX = "orbita-baixa"
CAPAS = {ident(x): x for x in (*SERIES, *FILMES)}
EPISODIOS = {ident(f"{x} {t} {e}"): (x, t, e) for x in SERIES for t in (1, 2) for e in range(1, SERIES[x][3] + 1)}
NUMERO = {item: str(n) for n, item in enumerate((*CAPAS, *EPISODIOS), 101)}      # no Emby o item é um número curto

FAIXA_4K = {"Codec": "hevc", "Width": 3840, "Height": 2160, "VideoRangeType": "HDR10", "BitDepth": 10, "Profile": "Main 10", "AverageFrameRate": 23.976}
FAIXA_HD = {"Codec": "h264", "Width": 1920, "Height": 1080, "VideoRangeType": "SDR", "BitDepth": 8, "Profile": "High", "AverageFrameRate": 23.976}
QUATRO_K = {"farol-de-inverno", "chuva-em-neon", "o-jardim-de-ines", "cartas-para-jupiter", "mare-alta"}


def arquivo(item):
    """O arquivo de mentira de um episódio ou filme, como o Jellyfin descreve."""
    x = EPISODIOS[item][0] if item in EPISODIOS else CAPAS[item]
    minutos, grande = (SERIES[x][2] if x in SERIES else FILMES[x][2]), x in QUATRO_K
    video = (FAIXA_4K if grande else FAIXA_HD) | {"Type": "Video", "Index": 0, "BitRate": 17_400_000 if grande else 6_200_000, "IsDefault": True}
    taxa = video["BitRate"] + 896_000
    return {"Id": item, "Container": "mkv", "Size": taxa // 8 * minutos * 60, "Bitrate": taxa, "MediaStreams": [
        video, {"Type": "Audio", "Index": 1, "Codec": "eac3", "Channels": 6, "Language": "por", "BitRate": 640_000, "IsDefault": True},
        {"Type": "Audio", "Index": 2, "Codec": "aac", "Channels": 2, "Language": "eng", "BitRate": 256_000},
        {"Type": "Subtitle", "Index": 3, "Codec": "subrip", "Language": "por", "Title": "Português"}]}, minutos * 60


def titulo(x, t=None, e=None):
    if x in SERIES:
        nome, _, _, _, nomes = SERIES[x]
        return f"{nome} S{t:02d}E{e:02d} · {nomes[(e - 1 + 3 * (t - 1)) % len(nomes)]}"
    return f"{FILMES[x][0]} ({FILMES[x][1]})"


# ---------- pessoas e lugares ----------

CIDADES = {     # nome completo: (endereço de internet reservado para exemplos, ponto no mapa)
    "São Paulo, São Paulo, BR": ("192.0.2.10", (-23.5, -46.6)), "Recife, Pernambuco, BR": ("192.0.2.20", (-8.1, -34.9)),
    "Curitiba, Paraná, BR": ("192.0.2.30", (-25.4, -49.3)), "Lisboa, Lisboa, PT": ("198.51.100.10", (38.7, -9.1)),
    "Porto Alegre, Rio Grande do Sul, BR": ("192.0.2.40", (-30.0, -51.2)), "Belém, Pará, BR": ("192.0.2.50", (-1.5, -48.5)),
    "Salvador, Bahia, BR": ("192.0.2.60", (-13.0, -38.5)), "Belo Horizonte, Minas Gerais, BR": ("192.0.2.70", (-19.9, -43.9)),
}
IP = {c.split(",")[0]: ip for c, (ip, _) in CIDADES.items()}
DE_QUEM = {ip: (c, ponto) for c, (ip, ponto) in CIDADES.items()}

TV, WEB, TABLET, IPHONE = ("Jellyfin Android TV", "TV da sala"), ("Jellyfin Web", "Chrome"), ("Jellyfin Android", "Tablet"), ("Swiftfin iOS", "iPhone")
INFUSE, KODI, FIRE = ("Infuse", "Apple TV"), ("Kodi", "Quarto"), ("Jellyfin Android TV", "Fire TV do quarto")
PESSOAS = {     # nome: (cidade, aparelhos, quanto assiste por dia, hora preferida, do que mais gosta)
    "Ana": ("São Paulo", (TV, IPHONE), .95, 21, ("farol-de-inverno", "rota-9", "mare-alta")),
    "Bento": ("Recife", (WEB, TV), .7, 22, ("chuva-em-neon", "orbita-baixa", "os-vizinhos-do-302")),
    "Olga": ("Curitiba", (TABLET, TV), .8, 18, ("guardioes-do-bambu", "pequena-raposa")),
    "Davi": ("São Paulo", (IPHONE, WEB), .55, 23, ("rota-9", "estacao-quarenta")),
    "Elisa": ("Lisboa", (INFUSE,), .6, 20, ("o-jardim-de-ines", "cozinha-da-madrugada")),
    "Fábio": ("Porto Alegre", (("Plex for Android (TV)", "SHIELD"),), .45, 21, ("orbita-baixa",)),
    "Gabi": ("Salvador", (TV, TABLET), .65, 19, ("os-vizinhos-do-302", "cozinha-da-madrugada")),
    "Heitor": ("São Paulo", (FIRE, WEB), .75, 22, ("cozinha-da-madrugada", "farol-de-inverno")),
    "Iara": ("Belém", (TV,), .5, 20, ("cartas-para-jupiter", "guardioes-do-bambu")),
    "Joaquim": ("Belo Horizonte", (KODI,), .3, 16, ("a-ultima-balsa", "rota-9")),
    "Lia": ("Recife", (IPHONE, TV), .4, 13, ("os-vizinhos-do-302", "o-jardim-de-ines")),
    "Nuno": ("Lisboa", (("Emby Web", "Firefox"),), .22, 23, ("mare-alta", "orbita-baixa")),
}
SERVIDORES = {     # nome: (como o serviço se chama no histórico, quem é de lá)
    "Casa": ("Jellyfin", ("Ana", "Bento", "Davi", "Gabi", "Heitor", "Iara", "Joaquim")), "Praia": ("Jellyfin Praia", ("Olga", "Lia")),
    "Sítio": ("Emby", ("Elisa", "Nuno")), "Porão": ("Plex", ("Fábio",)),
}
SERVICO = {quem: servico for servico, gente in SERVIDORES.values() for quem in gente}
NOME_COMPLETO = {c.split(",")[0]: c for c in CIDADES}

# ---------- quem está assistindo ao abrir ----------

CONVERTE_VIDEO = {"IsVideoDirect": False, "IsAudioDirect": True, "TranscodeReasons": ["VideoCodecNotSupported"], "Container": "ts", "VideoCodec": "h264",
                  "AudioCodec": "eac3", "AudioChannels": 6, "Width": 1920, "Height": 1080, "Bitrate": 8_000_000, "Framerate": 96.0,
                  "CompletionPercentage": 61.0, "HardwareAccelerationType": "vaapi"}
CONVERTE_AUDIO = {"IsVideoDirect": True, "IsAudioDirect": False, "TranscodeReasons": ["AudioCodecNotSupported"], "Container": "mp4", "VideoCodec": "h264",
                  "AudioCodec": "aac", "AudioChannels": 2, "Width": 1920, "Height": 1080, "Bitrate": 6_400_000, "Framerate": 190.0,
                  "CompletionPercentage": 74.0, "HardwareAccelerationType": "none"}
CENA = [        # pessoa, aparelho, obra, temporada, episódio, já viu (fração), pausada, legenda, conversão, segundos até aparecer
    ("Ana", TV, "farol-de-inverno", 2, 4, .57, False, 3, None, 0),
    ("Bento", WEB, "chuva-em-neon", None, None, .34, False, -1, CONVERTE_VIDEO, 0),
    ("Olga", TABLET, "guardioes-do-bambu", 1, 7, .46, True, -1, None, 0),
    ("Davi", IPHONE, "rota-9", 1, 3, .22, False, 3, CONVERTE_AUDIO, 0),
    ("Elisa", INFUSE, "o-jardim-de-ines", None, None, .71, False, -1, None, 0),
    ("Iara", TV, "cartas-para-jupiter", None, None, .004, False, 3, None, 22),
]
DO_PLEX = ("Fábio", "orbita-baixa", 1, 2, .39)      # esta pessoa vem de um servidor Plex


def item_de(x, t=None, e=None):
    return ident(f"{x} {t} {e}") if t else ident(x)


# ---------- dois meses de histórico ----------

def semear(c, dados, agora=None):
    """Preenche um banco vazio. A semente é fixa: a história é sempre a mesma, só as datas andam."""
    agora, s = int(agora or time.time()), random.Random(302)
    hoje = _meia_noite(agora)
    inicio = hoje - 60 * DIA
    parou = {}      # (pessoa, série) -> último episódio visto
    with c:
        for x, (nome, ano, *_ ) in {**SERIES, **FILMES}.items():
            dias = ESQUECIDOS.get(x) or s.randrange(70, 700)
            c.execute("insert into obras values(?,?,?,?,1,1,?,?)", (nome if x in SERIES else f"{nome} ({ano})", ident(x), ano,
                                                                   "Series" if x in SERIES else "Movie", agora - dias * DIA, int(x not in ESQUECIDOS)))
        c.executemany("insert into contas values(?)", [(n.casefold(),) for n in PESSOAS])
        c.executemany("insert into cidades values(?,?,?)", [(n, *ponto) for n, (_, ponto) in CIDADES.items()])
        for chave in ("conversoes_desde", "lugares_desde", "onde_desde"):
            dados.gravar_meta(c, chave, inicio)
        for d in range(61):
            for quem, (cidade, aparelhos, gosto, hora, preferidas) in PESSOAS.items():
                ini = hoje - (60 - d) * DIA + hora * 3600 + s.randrange(-5400, 5400)
                fds = time.localtime(ini).tm_wday >= 5
                for _ in range(3 if fds and s.random() < gosto else 2 if s.random() < .45 else 1):
                    if s.random() > gosto:
                        continue
                    x = s.choice(preferidas) if s.random() < .72 else s.choice([o for o in (*SERIES, *FILMES) if o not in ESQUECIDOS])
                    if SERVICO[quem] != "Plex" and x == NO_PLEX and s.random() < .6:
                        x = preferidas[0]
                    if x in FILMES and s.random() < .55 and any(p in SERIES for p in preferidas):
                        x = next(p for p in preferidas if p in SERIES)      # filme se vê menos vezes que episódio
                    ini = _uma(c, dados, s, quem, cidade, s.choice(aparelhos), x, parou, ini, agora)
        _dividida(c, dados, agora)
        _servidor(c, s, agora)
        for n, (quem, app, x, t, e, *_r) in enumerate(CENA[1:4]):
            quando = agora - (3 - n) * 1900
            c.execute("insert into avisos(chave,quando,criado,tentar,estado,texto) values(?,?,?,0,'enviado',?)",
                      (f"demo|{n}", quando, quando, f"▶️ <b>{quem}</b> começou a assistir {titulo(x, t, e).split(' · ')[0]}"))


def _meia_noite(t):
    l = time.localtime(t)
    return int(time.mktime((l.tm_year, l.tm_mon, l.tm_mday, 0, 0, 0, 0, 0, -1)))


def _uma(c, dados, s, quem, cidade, aparelho, x, parou, ini, agora):
    """Uma sessão inteira: histórico, cidade e, às vezes, o motivo da conversão. Devolve a hora em que a próxima pode começar."""
    t = e = None
    minutos = SERIES[x][2] if x in SERIES else FILMES[x][2]
    if x in SERIES:
        n = parou[quem, x] = (parou.get((quem, x), -1) + 1) % (2 * SERIES[x][3])
        t, e = n // SERIES[x][3] + 1, n % SERIES[x][3] + 1
    visto = max(3, round(minutos * (s.uniform(.9, 1) if s.random() < .8 else s.uniform(.15, .7))))
    fim = ini + visto * 60 + s.randrange(0, 420)
    if fim > agora - 1800:
        return fim + 600
    r = s.random()
    modo = "direto" if r < .78 else "convertendo vídeo" if r < .9 else "áudio convertido"
    d = {"titulo": titulo(x, t, e), "usuario": quem, "app": " · ".join(aparelho), "minutos": visto, "modo": modo,
         "servico": SERVICO[quem]}
    c.execute(dados.GRAVAR, dados.registro(d, ini, fim, "demo", None, NOME_COMPLETO[cidade]))
    obra, ep, _ = dados.separar(d["titulo"])
    c.execute("insert into onde(pessoa,usuario,obra,sessao,teste,desde,visto,cidade) values(?,?,?,?,0,?,?,?)",
              (quem.casefold(), quem, obra, ini, ini, fim, NOME_COMPLETO[cidade]))
    if modo != "direto":
        grande = x in QUATRO_K
        motivo = ("o app não abre vídeo em HEVC" if grande else "o arquivo passa do limite de banda escolhido no app") if modo == "convertendo vídeo" \
            else "o app não abre áudio em E-AC-3"
        c.execute("insert or ignore into conversoes values(?,?,?,?,?,?,?,?,?,?,?,0)",
                  (f"demo:{quem}:{ini}", ini, fim, quem, obra, ep, *aparelho, int(modo == "convertendo vídeo"), int(modo != "convertendo vídeo"),
                   json.dumps([motivo], ensure_ascii=False)))
    return fim + s.randrange(300, 2400)


def _dividida(c, dados, agora):
    """Heitor em duas cidades ao mesmo tempo, três noites: é o que a tela "Em dois lugares" mostra."""
    for dias, minutos in ((23, 48), (12, 71), (5, 94)):
        ini = _meia_noite(agora - dias * DIA) + 21 * 3600 + dias * 60
        fim = ini + minutos * 60
        pontos = [{"cidade": NOME_COMPLETO["São Paulo"], "app": FIRE[0], "aparelho": FIRE[1], "obra": titulo("cozinha-da-madrugada", 1, 6), "visto": fim},
                  {"cidade": NOME_COMPLETO["Lisboa"], "app": WEB[0], "aparelho": WEB[1], "obra": titulo("mare-alta"), "visto": fim}]
        c.execute("insert into lugares(pessoa,usuario,desde,visto,juntos,pontos,teste) values('heitor','Heitor',?,?,?,?,0)",
                  (ini, fim, fim - ini, json.dumps(pontos, ensure_ascii=False)))
        d = {"titulo": pontos[1]["obra"], "usuario": "Heitor", "app": " · ".join(WEB), "minutos": minutos, "modo": "direto", "servico": "Jellyfin"}
        c.execute(dados.GRAVAR, dados.registro(d, ini, fim, "demo", None, NOME_COMPLETO["Lisboa"]))
        c.execute("insert into onde(pessoa,usuario,obra,sessao,teste,desde,visto,cidade) values('heitor','Heitor',?,?,0,?,?,?)",
                  (dados.separar(d["titulo"])[0], ini, ini, fim, NOME_COMPLETO["Lisboa"]))


def movimento(t):
    """Quanto o servidor trabalha a cada hora do dia, de 0 a 1: calmo de madrugada, cheio às 21 h."""
    h = time.localtime(t).tm_hour + time.localtime(t).tm_min / 60
    return max(.04, 1 - min(abs(h - 21), 24 - abs(h - 21)) / 9)


def _servidor(c, s, agora):
    for m in range(agora // 60 * 60 - DIA, agora // 60 * 60, 300):
        f = movimento(m)
        gente = round(6 * f * s.uniform(.75, 1.1))
        conv = round(min(gente, 3) * f * s.uniform(.3, 1.1), 2)
        c.execute("insert or ignore into carga values(?,?,?,?,?,?,?)",
                  (m, round(.35 + conv + f * s.uniform(.2, .7), 2), conv, int((1.9 + .9 * f) * 2**30), round(conv), int(gente * s.uniform(7, 11) * 1e6), gente))
