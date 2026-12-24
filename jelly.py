"""Servidores Jellyfin além do primeiro, e os Emby: os dois falam quase a mesma língua. Lista vazia = nada disto roda.

O primeiro Jellyfin é o de sempre (`fontes.py`), sem marca nas chaves. Só com outro servidor na configuração ele também ganha uma linha
própria aqui, para que um mudo não segure os demais."""
import json

import conf
import dados
import fontes
from vigia import FALHA, Vigia, batizar

TETO_LISTA = 64 << 20      # bytes: a lista do que uma conta já viu passa fácil do tamanho de uma imagem


def obras(pedir, campos="DateCreated"):
    """Filmes e séries no formato da tabela `obras`, com o que alguém já abriu lá. Uns 15 s de leitura leve numa biblioteca grande."""
    # sem o CollapseBoxSetItems, os filmes de uma coleção vêm trocados por ela e somem da biblioteca
    r = pedir(f"/Items?Recursive=true&IncludeItemTypes=Series,Movie&CollapseBoxSetItems=false&Fields={campos}&EnableImages=true")["Items"]
    if not r:
        return []
    vistos = set()
    for u in pedir("/Users"):
        if dados.eh_teste(u["Name"], ""):
            continue
        for f in ("IsPlayed", "IsResumable"):
            vistos |= {i.get("SeriesId") or i["Id"] for i in pedir(
                f"/Users/{u['Id']}/Items?Recursive=true&IncludeItemTypes=Movie,Episode&Filters={f}"
                "&EnableImages=false&EnableTotalRecordCount=false")["Items"]}
    l = []
    for i in r:
        if i["Type"] not in ("Movie", "Series"):
            continue
        nome = fontes.titulo(i) if i["Type"] == "Movie" else i["Name"]
        quando = i.get("DateCreated")
        quando = int(fontes.instante(quando)) if quando else None
        l.append((nome, i["Id"], i.get("ProductionYear"), i["Type"], int("Primary" in (i.get("ImageTags") or {})),
                  int(bool(i.get("BackdropImageTags"))), quando, int(i["Id"] in vistos)))
    return l


class Jelly(Vigia):
    porta = 8096

    def __init__(self, tipo, n, nome, endereco, chave):
        self.tipo = tipo
        super().__init__(n, nome, endereco)
        self.emby = tipo == "Emby"
        self.marca = "" if n == 1 and not self.emby else f"{'e' if self.emby else 'j'}{n}"
        self.fonte = f"em{n}:" if self.emby else f"jf{n if n > 1 else ''}:"
        self.chave = chave
        self.ler = fontes.Fontes(lambda caminho: self.pedir(caminho, 10), chave=self.fonte, marca=self.marca, emby=self.emby)

    def pedir(self, caminho, prazo=60):
        return json.loads(self.ligar("GET", caminho, {"Authorization": self.chave()}, None, prazo, TETO_LISTA)[1])

    def mandar(self, caminho, corpo=None):
        self.ligar("POST", caminho, {"Authorization": self.chave(), "Content-Type": "application/json"}, json.dumps(corpo or {}), 15)

    @property
    def stremio(self):
        return bool(conf.STREMIO) and not self.marca      # o addon do Stremio toca pelo primeiro Jellyfin

    @property
    def comecos(self):
        return (self.fonte, "st:") if self.stremio else (self.fonte,)

    @property
    def servicos(self):
        return (self.servico, "Stremio/Nuvio") if self.stremio else (self.servico,)

    def sessoes(self):
        self.ler.servico = self.servico
        return {**self.ler.jellyfin(), **(self.ler.nuvio() if self.stremio else {})}

    def contas(self):
        r = {u["Name"].casefold() for u in self.pedir("/Users")}
        if not r:
            raise ValueError("lista de contas vazia")
        return r

    def abertos(self):
        return fontes.abertos(self.pedir)

    def biblioteca(self):
        l = obras(self.pedir, "DateCreated,ProductionYear" if self.emby else "DateCreated")      # o Emby só manda o ano se pedir
        return [(nome, f"{self.marca}-{item}", *resto) for nome, item, *resto in l] if self.marca else l

    def imagem(self, tipo, item, largura):
        """(código, tipo, corpo) da capa ou do fundo, já no tamanho."""
        try:
            return 200, *self.ligar("GET", f"/Items/{item}/Images/{'Primary' if tipo == 'capa' else 'Backdrop/0'}?maxWidth={largura}&quality=85", {}, None, 20)
        except FALHA as e:
            codigo = getattr(e, "codigo", 502)
            return 404 if self.emby and codigo == 500 else codigo, "", b""      # sem capa, o Emby responde 500


def _chave(segredo):
    return lambda: f'MediaBrowser Token="{conf.segredo(segredo)}"'


def abrir(jellyfins, embys):
    """(o primeiro Jellyfin ou None, {marca: servidor} dos outros)."""
    jf = batizar([Jelly("Jellyfin", n, x.get("nome") or ("Jellyfin" if n == 1 else f"Jellyfin {n}"),
                        x.get("endereco") or conf.JELLYFIN_ENDERECO, fontes.chave if n == 1 else _chave(conf.caminho(x["segredo"])))
                  for n, x in enumerate(jellyfins, 1)])
    em = batizar([Jelly("Emby", n, x.get("nome") or ("Emby" if n == 1 else f"Emby {n}"), x["endereco"], _chave(conf.caminho(x["segredo"])))
                  for n, x in enumerate(embys, 1)])
    return jf[0] if jf else None, {p.marca: p for p in [*jf[1:], *em]}


PRINCIPAL, SERVIDORES = abrir(conf.JELLYFINS, conf.EMBYS)
