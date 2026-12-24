"""Configuração num lugar só (config.json). O nome do projeto mora ali: telas, título, app instalado e passkey leem daqui.

Chave e token nunca ficam no config.json: ele aponta para um arquivo que só o dono consegue ler (0600).
O `da_casa.py`, se existir, é a emenda de quem já tem ferramentas próprias: chave_jellyfin() e telegram(texto)."""
import importlib
import json
import os
import sys
from urllib.parse import urlsplit

AQUI = os.path.dirname(os.path.realpath(__file__))
try:
    with open(os.environ.get("PAINEL_CONFIG") or f"{AQUI}/config.json") as _f:
        _d = json.load(_f)
except FileNotFoundError:
    sys.exit("Falta o config.json. Copie o config.exemplo.json, com esse nome, e troque o que for seu.\n"
             "Para só olhar o painel com dados de mentira: python3 demo.py")
except json.JSONDecodeError as _e:
    sys.exit(f"O config.json tem um erro de escrita perto da linha {_e.lineno}. Confira ali, e na linha de cima, se falta ou sobra vírgula, aspas ou chave.")


def _lista(v):
    """Um servidor pode vir sozinho, sem os colchetes. None = não é nem um nem outro."""
    l = [v] if isinstance(v, dict) and v else v or []
    return l if isinstance(l, list) and all(isinstance(x, dict) for x in l) else None


def _falta(d):
    """O que não pode faltar no config.json, em palavras; vazio = está tudo lá."""
    if not isinstance(d, dict):
        return ["o config.json precisa começar com { e terminar com }"]
    r = [f"falta “{k}”" for k in ("nome", "origem", "porta") if not d.get(k)]
    if d.get("porta") and not str(d["porta"]).isdecimal():
        r.append("“porta” precisa ser um número")
    if d.get("origem") and not urlsplit(str(d["origem"])).hostname:
        r.append("“origem” precisa do endereço inteiro, começando com http:// ou https://")
    for tipo in ("Jellyfin", "Emby", "Plex"):
        campo = tipo.casefold()
        l = _lista(d.get(campo))
        if l is None:
            r.append(f"“{campo}” é {{ … }} com endereço e segredo, uma lista [ {{ … }}, {{ … }} ] ou false")
            continue
        for n, x in enumerate(l, 1):
            if campo != "jellyfin" or n > 1:      # o primeiro Jellyfin tem endereço padrão, e a chave pode vir do da_casa.py
                r += [f"falta “{k}” no {tipo} {n}" for k in ("endereco", "segredo") if not x.get(k)]
            if x.get("endereco") and not str(x["endereco"]).startswith(("http://", "https://")):
                r.append(f"o “endereco” do {tipo} {n} precisa começar com http:// ou https://")
    return r


if _erros := _falta(_d):
    sys.exit("O config.json precisa de um acerto: " + "; ".join(_erros) + ".\nO config.exemplo.json mostra como fica.")


class SemChave(PermissionError):
    """O arquivo da chave existe, mas não serve. O texto pode ir para a tela: não leva caminho nem chave."""


def caminho(v):
    return os.path.expanduser(v) if v and isinstance(v, str) else None


def segredo(arquivo):
    """O que está no arquivo da chave. Recusa arquivo que outra conta da máquina consiga ler."""
    with open(arquivo) as f:
        if os.fstat(f.fileno()).st_mode & 0o077:
            raise SemChave("o arquivo da chave está aberto para outras contas: chmod 600")
        chave = f.read().strip()
    if not chave:
        raise SemChave("o arquivo da chave está vazio")
    return chave


NOME = _d["nome"]                       # único ponto do nome
ORIGEM = _d["origem"].rstrip("/")       # endereço que o navegador mostra; a passkey fica presa a ele
PORTA = int(_d["porta"])
HOST = urlsplit(ORIGEM).hostname
SEGURO = ORIGEM.startswith("https://")
PASTA = caminho(_d.get("pasta") or "~/.local/share/madoakari")      # banco, logins e chave da bancada
FUSO = _d.get("fuso") or "America/Sao_Paulo"
DONO = _d.get("dono", "").casefold()     # conta de quem cuida do servidor: fica fora dos avisos por padrão

# cada servidor é {"nome", "endereco", "segredo": arquivo 0600 com a chave}; mais de um do mesmo tipo vai em lista, e o novo entra no fim
JELLYFINS, EMBYS, PLEX = (_lista(_d.get(x)) for x in ("jellyfin", "emby", "plex"))
JELLYFIN, _j = bool(JELLYFINS), (JELLYFINS or [{}])[0]
JELLYFIN_ENDERECO = _j.get("endereco") or "http://127.0.0.1:8096"
JELLYFIN_SEGREDO = caminho(_j.get("segredo"))
SERVIDOR = "Jellyfin" if JELLYFIN else "Emby" if EMBYS else "Plex"      # o programa medido na tela Servidor
STREMIO = caminho(_d.get("stremio")) if JELLYFIN else None      # estado de um addon do Stremio que toca pelo Jellyfin

GEO = caminho(_d.get("cidades"))        # base de cidades em MMDB; sem ela, a cidade fica "não informada"
VPS = _d.get("vps")                      # IP da máquina que repassa o servidor: não é a cidade de ninguém
DIVIDIDA = bool(_d.get("maquina_dividida"))              # a máquina também é usada por outros clientes
CABECALHO = _d.get("cabecalho") or NOME  # título da mensagem que aparece na TV de quem assiste
CONTAS_TESTE = {x.casefold() for x in _d.get("contas_teste") or []}      # ficam fora das telas
INFANTIL = (_d.get("infantil") or "").casefold()      # fim do nome da conta infantil que o aplicativo cria ("-kids"): sem janela própria quando apagada
APARELHOS_TESTE = _d.get("aparelhos_teste") or []
REGISTRO = caminho((_d.get("registro") or {}).get("historico"))         # histórico de outro programa (uma sessão por linha, JSON)
REGISTRO_AGORA = caminho((_d.get("registro") or {}).get("agora"))

_t = _d.get("telegram") or {}            # {"segredo": arquivo 0600 com o token do bot, "conversa": número, "topico": número ou nada}
TELEGRAM_SEGREDO, TELEGRAM_CONVERSA, TELEGRAM_TOPICO = caminho(_t.get("segredo")), _t.get("conversa"), _t.get("topico")

sys.path.insert(0, AQUI)
DA_CASA = importlib.import_module("da_casa") if os.path.isfile(f"{AQUI}/da_casa.py") else None
AVISA = bool(TELEGRAM_SEGREDO and TELEGRAM_CONVERSA) or hasattr(DA_CASA, "telegram")
