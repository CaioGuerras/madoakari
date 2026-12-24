"""Todos os servidores da configuração num lugar só. Com um Jellyfin sozinho não há nada aqui: ele é lido direto pelo coletor."""
import conf
import jelly
import plex
from vigia import marca


def extras():
    """{marca: servidor} de todos os que têm marca nas chaves: do segundo Jellyfin em diante, os Emby e os Plex."""
    return {**jelly.SERVIDORES, **{f"p{n}": p for n, p in plex.SERVIDORES.items()}}


def todos():
    """Os mesmos, com o primeiro Jellyfin na frente (marca vazia). Vazio = só ele, ou nada."""
    r = extras()
    return {**({"": jelly.PRINCIPAL} if conf.JELLYFIN and jelly.PRINCIPAL else {}), **r} if r else {}


def de(chave):
    """O servidor de uma sessão ou de uma imagem. None = do primeiro Jellyfin, ou de um que saiu da configuração."""
    return todos().get(marca(chave))


def lista():
    """Para a tela separar um do outro. Vazia com um servidor só: não há o que separar."""
    r = todos().values()
    return [{"servico": p.servico, "nome": p.nome, "tipo": p.tipo} for p in r] if len(r) > 1 else []


def servicos(nome):
    """O filtro por servidor: o que conta como dele no histórico. Nome vazio ou de quem saiu da configuração = todos."""
    return next((p.servicos for p in todos().values() if nome and p.servico == nome), None)
