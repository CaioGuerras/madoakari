"""`python3 servidor.py --conferir`: testa tudo o que a configuração aponta e diz, em palavras, o que falta e como arrumar.

Só faz leitura: não manda mensagem, não mexe em sessão de ninguém. Chave e token nunca saem no texto."""
import http.client
import json
import os
from zoneinfo import ZoneInfo

import conf
import fontes
import jelly
import plex
import vigia


def _erro(e):
    """O motivo sem endereço, caminho nem chave dentro."""
    if isinstance(e, FileNotFoundError):
        return "o arquivo da chave não existe"
    if isinstance(e, conf.SemChave):
        return str(e)
    if isinstance(e, PermissionError):
        return "sem permissão para ler o arquivo da chave"
    if isinstance(e, vigia.Recusou):
        return "a chave não foi aceita" if e.codigo in (401, 403) else f"respondeu {e.codigo}"
    if isinstance(e, (OSError, http.client.HTTPException)):
        return "não respondeu nesse endereço"
    t = str(e)
    return "a chave não foi aceita" if t.endswith((" 401", " 403")) else t if isinstance(e, RuntimeError) else "respondeu algo que não entendi"


def pasta():
    os.makedirs(conf.PASTA, mode=0o700, exist_ok=True)
    if not os.access(conf.PASTA, os.W_OK):
        return False, "sem permissão para gravar"
    return True, "pronta para gravar" if not os.stat(conf.PASTA).st_mode & 0o077 else "pronta, mas outras contas conseguem ver: chmod 700"


def endereco():
    if conf.SEGURO:
        return True, f"{conf.HOST}, com https"
    if conf.HOST in ("localhost", "127.0.0.1"):
        return True, "só neste computador; para abrir no celular, use um endereço com https"
    return False, "a passkey só funciona com https: ponha um proxy com certificado na frente"


def jellyfin(pedir=None):
    pedir = pedir or fontes.pedir
    v, gente = pedir("/System/Info").get("Version"), len(pedir("/Users"))
    return True, f"versão {v}, {gente} conta{'s' * (gente != 1)}"


def do_plex(p):
    n = len(p.sessoes())      # quem não é dono do servidor é recusado aqui
    return True, f"{n} tocando agora; encerrar pelo painel: {'sim' if p.encerra() else 'não, pede Plex Pass'}"


def cidades():
    if not conf.GEO:
        return None, "sem base: a cidade de quem assiste fica “não informada”"
    if not os.path.isfile(conf.GEO):
        return False, "o arquivo da base não existe"
    if not fontes.lugar("8.8.8.8")[0]:
        return False, "não deu para ler a base: ela precisa ser .mmdb e do pacote maxminddb (pip install maxminddb)"
    return True, "base lida"


def telegram():
    if not conf.AVISA:
        return None, "desligado: nenhum aviso sai"
    if hasattr(conf.DA_CASA, "telegram"):
        return True, "pelo da_casa.py"
    c = http.client.HTTPSConnection("api.telegram.org", timeout=15)
    try:
        c.request("GET", f"/bot{conf.segredo(conf.TELEGRAM_SEGREDO)}/getMe")
        r = json.loads(c.getresponse().read())
    finally:
        c.close()
    return (True, f"bot @{r['result']['username']}; nenhuma mensagem foi enviada") if r.get("ok") else (False, "o Telegram não aceitou o token do bot")


def itens():
    r = [("Endereço", endereco), ("Pasta dos dados", pasta), ("Fuso", lambda: (True, ZoneInfo(conf.FUSO).key))]
    if conf.JELLYFIN:
        r.append((jelly.PRINCIPAL.rotulo if jelly.PRINCIPAL else "Jellyfin", jellyfin))
    r += [(p.rotulo, lambda p=p: jellyfin(p.pedir)) for p in jelly.SERVIDORES.values()]
    r += [(p.rotulo, lambda p=p: do_plex(p)) for p in plex.SERVIDORES.values()]
    if not conf.JELLYFIN and not jelly.SERVIDORES and not plex.SERVIDORES:
        r.append(("Servidor", lambda: (False, "nenhum: preencha “jellyfin”, “emby” ou “plex” no config.json")))
    return r + [("Cidades", cidades), ("Telegram", telegram)]


def rodar(diz=print):
    """Uma linha por item. Devolve quantos estão com defeito."""
    ruins = 0
    for nome, olhar in itens():
        try:
            bom, texto = olhar()
        except Exception as e:  # noqa: BLE001 — cada item responde por si; um com defeito não esconde os outros
            bom, texto = False, _erro(e)
        ruins += bom is False
        diz(f"{'ok   ' if bom else '--   ' if bom is None else 'FALTA'} {nome}: {texto}")
    diz("Tudo certo." if not ruins else f"{ruins} para arrumar.")
    return ruins
