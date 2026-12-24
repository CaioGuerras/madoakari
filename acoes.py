"""Mandar mensagem na tela e encerrar, no aparelho de uma pessoa.

O Jellyfin (e o Emby) responde "certo" até quando o app ignora o comando (visto em 22/12). Por isso, aqui: só vai para quem declara que
aceita, confere na hora se ainda é a mesma pessoa vendo a mesma obra, e o "encerrou" sai da leitura da sessão, não da resposta."""
import re
import threading
import time

import conf
import dados
import fontes
import rede
import vigia

CABECALHO = conf.CABECALHO      # o nome que aparece na TV de quem assiste
LIMITE, NA_TELA = 200, 15000      # letras; ms na tela
ESPERA = 8      # s até desistir de ver a sessão parar
UMA = threading.Lock()      # um comando por vez: dois toques não viram dois comandos
SUMIU = (409, {"erro": "essa sessão já terminou ou mudou de título"})
SO_TESTE = (403, {"erro": "na bancada, só a conta de teste"})
NAO_ACEITA = (409, {"erro": "este aparelho não aceita o comando"})


def limpo(texto):
    if not isinstance(texto, str):
        raise ValueError("texto")
    t = " ".join("".join(x if x.isprintable() else " " for x in texto).split())
    if len(t) > LIMITE:
        raise ValueError(f"no máximo {LIMITE} letras")
    return t


def achar(chave, quem, pedir):
    """A sessão de agora, só se ainda for da mesma pessoa e da mesma obra que estavam na tela do painel."""
    p = chave.split(":") if isinstance(chave, str) else []
    if len(p) != 3 or not re.fullmatch(r"jf\d{0,2}|em\d{1,2}", p[0]):
        raise ValueError("sessão")
    for s in pedir("/Sessions?activeWithinSeconds=900"):
        if s.get("Id") == p[1] and (s.get("NowPlayingItem") or {}).get("Id") == p[2] and s.get("UserName") == quem:
            return s
    return None


def tocando(sessao, pedir):
    return any(s.get("Id") == sessao and s.get("NowPlayingItem") for s in pedir("/Sessions?activeWithinSeconds=900"))


def no_plex(p, tipo, corpo, texto, so_teste, dorme):
    """O Plex não tem mensagem solta: só encerrar, com o motivo na tela, e só em servidor com Plex Pass."""
    s = next((s for s in p.tocando() if p.chave(s) == corpo["id"] and str(s["User"]["title"]) == corpo.get("quem")), None)
    if not s:
        return SUMIU
    if so_teste and corpo["quem"].casefold() not in dados.CONTAS_TESTE:
        return SO_TESTE
    sessao = p.sessao(s)
    if tipo != "encerrar" or not sessao:
        return NAO_ACEITA
    try:
        p.encerrar(sessao, texto)
    except vigia.Recusou as e:
        if e.codigo == 404:
            return SUMIU
        if e.codigo == 401:
            return 409, {"erro": "este servidor não deixa encerrar pelo painel: precisa de Plex Pass"}
        raise
    for _ in range(ESPERA):
        dorme(1)
        if all(p.sessao(x) != sessao for x in p.tocando()):
            return 200, {"ok": True, "parou": True}
    return 200, {"ok": True, "parou": False}


def fazer(tipo, corpo, so_teste=False, pedir=fontes.pedir, mandar=fontes.mandar, dorme=time.sleep):
    """(código, resposta). tipo: "mensagem" ou "encerrar"; em "encerrar", o texto é o motivo e pode faltar."""
    texto = limpo(corpo.get("texto") or "")
    if tipo == "mensagem" and not texto:
        raise ValueError("escreva a mensagem")
    with UMA:
        p = rede.de(corpo.get("id"))
        if p and p.tipo == "Plex":
            return no_plex(p, tipo, corpo, texto, so_teste, dorme)
        if p:
            pedir, mandar = p.pedir, p.mandar
        elif vigia.marca(corpo.get("id")):
            return SUMIU      # o servidor saiu da configuração
        s = achar(corpo.get("id"), corpo.get("quem"), pedir)
        if not s:
            return SUMIU
        if so_teste and s["UserName"].casefold() not in dados.CONTAS_TESTE:
            return SO_TESTE
        aceita = fontes.aceita(s)
        if tipo not in aceita:
            return NAO_ACEITA
        if texto and "mensagem" in aceita:
            mandar(f"/Sessions/{s['Id']}/Message", {"Header": CABECALHO, "Text": texto, "TimeoutMs": NA_TELA})
        if tipo == "mensagem":
            return 200, {"ok": True}
        mandar(f"/Sessions/{s['Id']}/Playing/Stop")
        for _ in range(ESPERA):
            dorme(1)
            if not tocando(s["Id"], pedir):
                return 200, {"ok": True, "parou": True}
        return 200, {"ok": True, "parou": False}
