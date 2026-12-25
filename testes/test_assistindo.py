"""python3 -m unittest discover -s testes  (na pasta assistindo). Não envia nada e não toca no banco de verdade."""
import datetime as dt
import gzip
import hashlib
import http.client
import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

sys.dont_write_bytecode = True
os.environ["PAINEL_CONFIG"] = os.path.join(os.path.dirname(os.path.realpath(__file__)), "config.json")      # nada da configuração de verdade
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
import acoes  # noqa: E402
import avisos  # noqa: E402
import carga  # noqa: E402
import coletor  # noqa: E402
import conf  # noqa: E402
import conferir  # noqa: E402
import dados  # noqa: E402
import entrada  # noqa: E402
import fontes  # noqa: E402
import lugares  # noqa: E402
import mapa  # noqa: E402
import plex  # noqa: E402
import servidor  # noqa: E402
import vigia  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import plex_falso as falso  # noqa: E402


def linha(fim, minutos, usuario="Olga", titulo="Obra S01E02 · Nome", app="App · TV", **k):
    return json.dumps({"fim": fim, "minutos": minutos, "servico": "Jellyfin", "usuario": usuario, "titulo": titulo, "app": app,
                       "modo": "direto", **k}, ensure_ascii=False) + "\n"


def gravar(caminho, texto):
    with open(caminho, "w") as f:
        f.write(texto)


class Base(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.db, self.js = f"{self.t.name}/a.db", f"{self.t.name}/h.jsonl"
        self.c = dados.abrir(self.db)
        self.addCleanup(self.c.close)

    def escrever(self, *linhas, modo="a"):
        with open(self.js, modo) as f:
            f.write("".join(linhas))

    def trocar(self, alvo, **k):
        """Troca nomes de um módulo só durante este teste."""
        for nome, v in k.items():
            self.addCleanup(setattr, alvo, nome, getattr(alvo, nome))
            setattr(alvo, nome, v)

    def soma(self):
        return tuple(self.c.execute("select count(*), coalesce(sum(minutos),0) from sessoes").fetchone())


class Importacao(Base):
    def test_repetida_vale_e_reimportar_nao_duplica(self):
        l = linha("2026-12-22T14:00:00-03:00", 10)
        self.escrever(l, l)
        self.assertEqual(dados.importar(self.c, self.js), (2, 0))
        self.assertEqual(dados.importar(self.c, self.js), (0, 0))
        self.escrever(linha("2026-12-22T15:00:00-03:00", 5))
        self.assertEqual(dados.importar(self.c, self.js), (1, 0))
        self.assertEqual(self.soma(), (3, 25))

    def test_linha_pela_metade_espera_e_linha_ruim_nao_trava(self):
        l = linha("2026-12-22T14:00:00-03:00", 10)
        self.escrever("isto não é json\n", l[:40])
        self.assertEqual(dados.importar(self.c, self.js), (0, 1))
        self.escrever(l[40:])
        self.assertEqual(dados.importar(self.c, self.js), (1, 0))

    def test_ver_mais_nao_pula_quem_acabou_no_mesmo_instante(self):
        self.escrever(*(linha("2026-12-22T14:00:00-03:00", 10, usuario=u) for u in "ABCDE"))
        dados.importar(self.c, self.js)
        vistos, fim, ident = [], None, 0
        while True:
            d = dados.historico(self.c, antes=fim, limite=2, antes_id=ident)
            vistos += [s["quem"] for s in d["sessoes"]]
            if not d["temMais"]:
                break
            fim, ident = d["sessoes"][-1]["fim"], d["sessoes"][-1]["id"]
        self.assertEqual(sorted(vistos), list("ABCDE"))

    def test_historico_mostra_quem_assiste_e_quem_acabou_de_parar(self):
        self.escrever(*(linha("2026-12-22T14:00:00-03:00", 10, usuario=u) for u in "ABC"))
        dados.importar(self.c, self.js)
        with self.c:
            dados.gravar_meta(self.c, "corte", 1)
        t = 1_800_000_000
        le = lambda x, *gente: coletor.aplicar(self.c, {f"st:{u}": dict(S, usuario=u, titulo=f"Filme {u} (2026)", pausado=False) for u in gente}, lambda ip: None, t + x)  # noqa: E731
        ver = lambda x, **k: [(s["quem"], s["min"], s["vivo"]) for s in dados.historico(self.c, agora=t + x, **k)["sessoes"]]  # noqa: E731
        antigas = [(u, 10, False) for u in "CBA"]
        for x in range(0, 1201, 60):
            le(x, "Ana", *["Bia"][:x >= 600])
        self.assertEqual(ver(1200), [("Ana", 20, True), ("Bia", 10, True)] + antigas)
        self.assertEqual(ver(9000)[0], ("Ana", 20, False))      # leitura parada não finge que ela ainda assiste
        le(1260, "Ana")      # a Bia parou: já saiu do Agora e ainda não entrou em `sessoes`
        self.assertEqual(ver(1260), [("Ana", 21, True), ("Bia", 10, False)] + antigas)
        self.assertEqual((ver(1260, pessoa="bia"), ver(1260, obra="Filme Ana (2026)")), ([("Bia", 10, False)], [("Ana", 21, True)]))
        d = dados.historico(self.c, limite=2, agora=t + 1260)
        self.assertEqual((d["total"], d["minutos"], d["temMais"], d["pessoas"][0]["nome"]), (5, 61, True, "Ana"))
        self.assertEqual(ver(1260, antes=d["sessoes"][-1]["fim"], antes_id=d["sessoes"][-1]["id"]), antigas[2:])      # sem repetir quem está assistindo
        for x in range(1320, 1621, 60):
            le(x, "Ana")
        self.assertEqual(self.soma()[0], 4)
        self.assertEqual(ver(1620), [("Ana", 27, True), ("Bia", 10, False)] + antigas)      # gravada: aparece uma vez só

    def test_arquivo_encolheu_para(self):
        self.escrever(linha("2026-12-22T14:00:00-03:00", 10))
        dados.importar(self.c, self.js)
        self.escrever("", modo="w")
        with self.assertRaises(RuntimeError):
            dados.importar(self.c, self.js)

    def test_separar(self):
        self.assertEqual(dados.separar("Big Bang: A Teoria S07E23 · A Dissolução do Gorila"),
                         ("Big Bang: A Teoria", "S07E23", "A Dissolução do Gorila"))
        self.assertEqual(dados.separar("One Piece S01E1001 · X · Y"), ("One Piece", "S01E1001", "X · Y"))
        self.assertEqual(dados.separar("Duna (2021)"), ("Duna (2021)", "", ""))

    def test_ano_que_ja_esta_no_nome_nao_repete(self):
        for nome, ano, sai in (("Duna (2021)", 2021, "Duna (2021)"), ("Duna", 2021, "Duna (2021)"), ("Duna", None, "Duna"),
                               ("Duna (1984)", 2021, "Duna (1984) (2021)"), ("2012", 2012, "2012 (2012)")):
            self.assertEqual(fontes.titulo({"Name": nome, "ProductionYear": ano}), sai)
        # o registro antigo já gravou o ano dobrado
        self.assertEqual(dados.separar("Duna (2021) (2021)"), ("Duna (2021)", "", ""))
        self.assertEqual(dados.separar("Fallout (2024) (2024) S01E02 · X"), ("Fallout (2024)", "S01E02", "X"))

    def test_teste_guardado_e_escondido(self):
        f = "2026-12-22T14:00:00-03:00"
        self.escrever(linha(f, 10, "conta-teste"), linha(f, 10, "Elisa", app="App · sdk_gphone"), linha(f, 10))
        dados.importar(self.c, self.js)
        self.assertEqual(self.soma(), (3, 30))
        self.assertEqual([s["usuario"] for s in dados.buscar(self.c)], ["Olga"])

    def test_caixa_diferente_e_a_mesma_pessoa(self):
        self.escrever(linha("2026-12-21T14:00:00-03:00", 10, "analima"), linha("2026-12-22T14:00:00-03:00", 10, "AnaLima"))
        dados.importar(self.c, self.js)
        self.assertEqual([(p["nome"], p["min"]) for p in dados.historico(self.c)["pessoas"]], [("AnaLima", 20)])


class Contas(Base):
    def test_pico_conta_pessoa_e_nao_soma_quem_sai_com_quem_entra(self):
        s = lambda p, i, f: {"pessoa": p, "inicio": i, "fim": f}
        self.assertEqual(dados.pico([s("a", 0, 10), s("b", 10, 20)])[0], 1)
        self.assertEqual(dados.pico([s("a", 0, 10), s("a", 5, 9), s("b", 6, 8)]), (2, 6))
        self.assertEqual(dados.pico([]), (0, None))

    def test_sessao_que_cruza_a_meia_noite_divide(self):
        self.escrever(linha("2026-12-22T00:30:00-03:00", 60))
        dados.importar(self.c, self.js)
        self.assertEqual(dados.dia(self.c, dt.date(2026, 12, 21))["minutos"], 30)
        self.assertEqual(dados.dia(self.c, dt.date(2026, 12, 22))["minutos"], 30)
        n = dados.numeros(self.c, 2, dados.meia_noite(dt.date(2026, 12, 22)) + 36000)
        self.assertEqual([d["min"] for d in n["dias"]], [30, 30])
        self.assertEqual((n["horas"][23], n["horas"][0]), (30, 30))

    def test_conta_infantil_so_tem_janela_acesa(self):
        self.escrever(*(linha("2026-12-22T14:00:00-03:00", 10, usuario=u) for u in ("AnaLima", "analima-kids", "Olga-kids", "Solta-kids")))
        dados.importar(self.c, self.js)
        self.assertEqual(sorted(dados.moradores(self.c)), ["AnaLima", "Olga-kids", "Solta-kids"])
        coletor.atualizar_contas(self.c, lambda _: [{"Name": x} for x in ("AnaLima", "AnaLima-kids", "Olga", "Olga-kids", "Solta-kids")])
        self.assertEqual(sorted(dados.moradores(self.c)), ["AnaLima", "Solta-kids"])      # sem dona, a conta é de alguém de verdade
        self.assertEqual(len(dados.moradores(self.c, infantis=True)), 4)
        self.assertEqual(len(avisos.tela(self.c)["pessoas"]), 4)      # em Ajustes continua, para dar para calar
        self.assertEqual(dados.historico(self.c, pessoa="AnaLima-kids")["total"], 1)

    def test_grade_so_tem_quem_ainda_tem_conta(self):
        self.escrever(*(linha("2026-12-22T14:00:00-03:00", 10, usuario=u) for u in ("AnaLima", "Removida", "Olga", "conta-teste")),
                      linha("2026-12-22T14:00:00-03:00", 0, usuario="So abriu"))
        dados.importar(self.c, self.js)
        self.assertEqual(sorted(dados.moradores(self.c)), ["AnaLima", "Olga", "Removida"])      # sem a lista de contas, ninguém some
        contas = lambda *n: lambda rota: [{"Name": x} for x in n]
        coletor.atualizar_contas(self.c, contas("analima", "olga", "Nunca Assistiu", "So abriu"))
        self.assertEqual(sorted(dados.moradores(self.c)), ["AnaLima", "Olga"])
        coletor.atualizar_contas(self.c, contas())      # leitura vazia é leitura ruim
        self.assertEqual(sorted(dados.moradores(self.c)), ["AnaLima", "Olga"])
        self.assertEqual(dados.historico(self.c, pessoa="Removida")["total"], 1)      # o histórico dela continua
        self.assertIn("Removida", [p["nome"] for p in dados.numeros(self.c, 0)["pessoas"]])

    def test_vazio(self):
        self.assertEqual(dados.numeros(self.c)["pico"], 0)
        self.assertEqual(dados.dia(self.c, dt.date(2026, 12, 22))["sessoes"], [])


S = {"servico": "Jellyfin", "usuario": "Olga", "titulo": "Obra S01E02 · Nome", "app": "App · TV", "modo": "direto", "pausado": False,
     "pct": 10, "ip": "203.0.113.77", "capa": "ab", "capa2": "cd", "qualidade": "1080p HEVC", "audio": "PT", "legenda": "sem"}


class Avisos(Base):
    """Relógio de mentira e nenhum envio: `enviar` é sempre uma lista daqui."""
    T0 = 1_800_000_000

    def setUp(self):
        super().setUp()
        self.hora, self.antes, self.saiu = self.T0, None, []

    def passar(self, seg, *quem, passo=10, demora=0):
        """Fica `seg` segundos com essas pessoas na tela, lendo como o coletor lê. 'Olga' ou ('Olga', {campos})."""
        for _ in range(seg // passo):
            self.hora += passo
            atuais = {}
            for q in quem:
                nome, campos = q if isinstance(q, tuple) else (q, {})
                s = {**S, "usuario": nome, **campos}
                atuais[f"{nome}|{s['app']}|{s['titulo']}"] = s
            coletor.aplicar(self.c, atuais, lambda ip: "Natal, BR", self.hora)
            avisos.olhar(self.c, self.hora - demora, self.antes)
            self.antes = self.hora

    def tipos(self):
        return [r[0] for r in self.c.execute("select chave from avisos order by id")]

    def comecos(self):
        return [k.split("|")[1] for k in self.tipos() if k.startswith("comecou|")]

    def test_comecou_avisa_uma_vez_e_pausa_retomada_e_episodio_seguinte_nao(self):
        self.passar(60)
        self.passar(50, "Olga")
        self.assertEqual(self.comecos(), [])      # abriu e fechou não é começo
        self.passar(600, "Olga")
        self.assertEqual(self.comecos(), ["olga"])
        self.passar(3 * 3600, ("Olga", {"pausado": True}), passo=60)
        self.passar(600, "Olga")
        self.passar(600, ("Olga", {"titulo": "Obra S01E03 · Outro"}))
        self.passar(600, ("Olga", {"titulo": "Filme", "app": "Outro · Celular"}))
        self.assertEqual(self.comecos(), ["olga"])

    def test_so_depois_de_30_min_parada(self):
        self.passar(60)
        self.passar(300, "Olga")
        self.passar(29 * 60)
        self.passar(300, ("Olga", {"titulo": "Filme"}))
        self.assertEqual(self.comecos(), ["olga"])
        self.passar(31 * 60)
        self.passar(300, "Olga", "Ravi")
        self.assertEqual(self.comecos(), ["olga", "olga", "ravi"])

    def test_abrir_e_fechar_no_meio_da_pausa_nao_conta_como_presenca(self):
        self.passar(60)
        self.passar(300, "Olga")
        self.passar(20 * 60)
        self.passar(40, ("Olga", {"titulo": "Filme"}))
        self.passar(20 * 60)
        self.passar(300, "Olga")
        self.assertEqual(self.comecos(), ["olga", "olga"])

    def test_ligar_ou_religar_nao_diz_que_todo_mundo_comecou(self):
        self.passar(600, "Olga")                  # já estava assistindo quando o coletor ligou
        self.assertEqual(self.comecos(), [])
        self.passar(120, "Olga", "Ravi")
        self.assertEqual(self.comecos(), ["ravi"])
        self.hora += 20                              # religado em segundos: quem chegou no meio ainda é avisado
        self.passar(120, "Olga", "Ravi", "Nina")
        self.assertEqual(self.comecos(), ["ravi", "nina"])
        self.hora += 3 * 3600                        # parado por horas: ninguém sabe quando cada um começou
        self.passar(600, "Olga", "Beto")
        self.assertEqual(self.comecos(), ["ravi", "nina"])

    def test_leitura_demorada_na_primeira_vez(self):
        self.passar(600, "Olga", demora=2)
        self.assertEqual(self.comecos(), [])

    def test_historico_vale_quando_a_presenca_ainda_esta_vazia(self):
        fim = dt.datetime.fromtimestamp(self.T0 - 600, dados.FUSO).isoformat()
        self.escrever(linha(fim, 40))
        dados.importar(self.c, self.js)
        self.passar(60)
        self.passar(120, "Olga", "Ravi")
        self.assertEqual(self.comecos(), ["ravi"])

    def test_teste_e_dono_ficam_fora_e_o_dono_tem_chave(self):
        self.passar(60)
        self.passar(120, "conta-teste", ("Olga", {"app": "App · sdk_gphone"}), avisos.conf.DONO)
        self.assertEqual(self.comecos(), [])
        avisos.mudar(self.c, {"pessoa": avisos.conf.DONO.upper(), "avisar": True})
        self.passar(31 * 60)
        self.passar(120, avisos.conf.DONO)
        self.assertEqual(self.comecos(), [avisos.conf.DONO])

    def test_silencio_descarta_e_nao_acumula(self):
        h = dt.datetime.fromtimestamp(self.T0, dados.FUSO)
        avisos.mudar(self.c, {"silencio": {"de": h.strftime("%H:%M"), "ate": (h + dt.timedelta(minutes=30)).strftime("%H:%M")}})
        self.passar(60)
        self.passar(300, "Olga")
        self.passar(40 * 60, "Olga", passo=60)
        self.assertEqual(self.comecos(), [])
        self.passar(120, "Olga", "Ravi")
        self.assertEqual(self.comecos(), ["ravi"])

    def test_silencio_atravessa_a_meia_noite(self):
        s = {"de": "23:00", "ate": "07:00"}
        em = lambda h, m: dt.datetime(2026, 12, 22, h, m, tzinfo=dados.FUSO).timestamp()
        self.assertEqual([avisos.calado(s, em(*x)) for x in ((22, 59), (23, 0), (3, 0), (6, 59), (7, 0))], [False, True, True, True, False])
        self.assertFalse(avisos.calado(None, em(3, 0)))

    def test_desligado_so_comecou_vem_ligado_e_os_outros_quando_ligados(self):
        conv = {"video": True, "audio": False, "motivos": ["o aparelho não aceita HEVC"]}
        self.passar(60)
        self.passar(120, ("Olga", {"conversao": conv}), "Ravi")
        self.assertEqual({k.split("|")[0] for k in self.tipos()}, {"comecou"})
        for t in avisos.TIPOS:
            avisos.mudar(self.c, {"tipo": t, "avisar": True})
        self.passar(120, ("Olga", {"conversao": conv}), "Ravi", ("Nina", {"app": "App · Celular novo"}))
        self.passar(40 * 60, passo=60)
        k = [x.split("|")[0] for x in self.tipos()]
        self.assertEqual({t: k.count(t) for t in avisos.TIPOS}, {"comecou": 3, "recorde": 1, "convertendo": 1, "aparelho": 1, "terminou": 3})
        avisos.mudar(self.c, {"ligado": False})
        self.passar(120, "Beto")
        self.assertEqual(len(self.tipos()), len(k))

    def test_texto_leva_so_o_combinado(self):
        self.passar(60)
        self.passar(120, ("Olga <b>", {"titulo": "A & B S01E02 · Nome"}))
        t = self.c.execute("select texto from avisos").fetchone()[0]
        self.assertEqual(t, "▶️ <b>Olga &lt;b&gt;</b> começou a assistir\nA &amp; B, T1 E2\nTV, com App")
        self.assertNotIn("Natal", t)

    def test_fila_tenta_de_novo_e_desiste(self):
        self.passar(60)
        self.passar(120, "Olga")
        falha = lambda t: (_ for _ in ()).throw(SystemExit("sem rede"))
        avisos.entregar(self.c, falha, self.hora)
        avisos.entregar(self.c, self.saiu.append, self.hora + 5)
        self.assertEqual(self.saiu, [])           # espera um pouco antes de tentar outra vez
        avisos.entregar(self.c, self.saiu.append, self.hora + 300)
        avisos.entregar(self.c, self.saiu.append, self.hora + 400)
        self.assertEqual(len(self.saiu), 1)
        self.assertRegex(self.saiu[0], r"começou a assistir \(às \d\d:\d\d\)\nObra, T1 E2")      # atrasado diz a hora
        self.passar(31 * 60)
        self.passar(120, "Olga")
        for x in range(0, 1200, 60):
            avisos.entregar(self.c, falha, self.hora + x)
        avisos.entregar(self.c, self.saiu.append, self.hora + 1300)
        self.assertEqual(len(self.saiu), 1)
        self.assertEqual(avisos.tela(self.c)["ultimos"][0]["estado"], "perdido")

    def test_preferencia_ruim_nao_entra(self):
        for ruim in ({}, {"ligado": "sim"}, {"tipo": "outro", "avisar": True}, {"tipo": "recorde"}, {"pessoa": "ninguem", "avisar": False},
                     {"pessoa": 3, "avisar": True}, {"silencio": {"de": "25:00", "ate": "07:00"}}, {"silencio": {"de": "07:00", "ate": "07:00"}},
                     {"silencio": "noite"}, {"ligado": True, "outra": 1}):
            with self.assertRaises(ValueError, msg=str(ruim)):
                avisos.mudar(self.c, ruim)
        self.assertIsNone(dados.meta(self.c, "avisos"))


class AoVivo(Base):
    def ler(self, atuais, agora, **k):
        return coletor.aplicar(self.c, atuais, lambda ip: "Natal, Rio Grande do Norte, BR", agora, **k)

    def gente(self, agora):
        return coletor.ao_vivo(self.c, agora)["gente"]

    def test_comeca_pausa_reconecta_e_termina(self):
        self.assertEqual(self.ler({"jf:1": S}, 1000), (["jf:1"], []))
        self.assertEqual(self.ler({"jf:1": dict(S, pausado=True, pct=20)}, 1010), ([], []))
        g = self.gente(1010)[0]
        self.assertEqual((g["pausado"], g["pct"], g["inicio"], g["cidade"], g["ep"]), (True, 20, 1000, "Natal", "S01E02"))
        self.assertEqual(self.ler({}, 1020), ([], ["jf:1"]))
        self.assertEqual(self.gente(1020), [])
        self.assertEqual(self.ler({"jf:2": S}, 1100), ([], []))            # voltou: não é aviso novo
        self.assertEqual(self.gente(1100)[0]["inicio"], 1000)
        self.ler({}, 1110)
        self.ler({}, 1500)
        self.assertEqual(self.c.execute("select count(*) from agora").fetchone()[0], 0)
        self.assertEqual(self.soma(), (0, 0))                              # sem corte, quem grava histórico é o cron

    def test_coletor_desligado_nao_emenda(self):
        self.ler({"jf:1": S}, 1000)
        self.assertEqual(self.ler({"jf:1": S}, 9000), (["jf:1"], []))
        self.assertEqual(self.gente(9000)[0]["inicio"], 9000)

    def test_quem_acabou_de_parar_continua_no_dia(self):
        hoje = lambda: [(s["quem"], s["min"]) for s in dados.dia(self.c, dados.dia_de(1000))["sessoes"]]
        self.trocar(dados, JSONL=None)
        for t in (1000, 1290, 1580):
            self.ler({"jf:1": S}, t)
        self.assertEqual(hoje(), [])                                   # tocando: quem mostra é a leitura ao vivo
        self.ler({}, 1590)
        self.assertEqual(hoje(), [(S["usuario"], 10)])                 # parou: conta já, não 5 min depois
        self.assertEqual(self.soma()[0], 0)
        self.ler({"jf:2": S}, 1700)
        self.assertEqual(hoje(), [])                                   # voltou: é a mesma sessão, ao vivo outra vez
        self.ler({}, 1710)
        self.ler({}, 2100)
        self.assertEqual(hoje(), [(S["usuario"], 12)])                 # gravada uma vez só
        self.ler({"jf:9": dict(S, usuario=sorted(dados.CONTAS_TESTE)[0])}, 3000)
        self.ler({"jf:9": dict(S, usuario=sorted(dados.CONTAS_TESTE)[0])}, 3200)
        self.ler({}, 3210)
        self.assertEqual(len(hoje()), 1)                               # conta de teste fica fora

    def test_inicio_vem_do_cron(self):
        self.ler({"jf:1": S}, 1000, inicios={"jf:1": 400.5})
        self.assertEqual(self.gente(1000)[0]["inicio"], 400)

    def test_corte_nao_conta_em_dobro(self):
        corte = dt.datetime(2026, 12, 22, 12, tzinfo=dados.FUSO).timestamp()
        dados.gravar_meta(self.c, "corte", corte)
        self.c.commit()
        self.escrever(linha("2026-12-22T11:00:00-03:00", 7), linha("2026-12-22T13:00:00-03:00", 9))
        dados.importar(self.c, self.js)
        self.ler({"jf:1": S}, corte + 60)
        self.ler({"jf:1": S}, corte + 240)
        self.ler({}, corte + 250)
        self.ler({}, corte + 900)
        self.assertEqual(self.soma(), (2, 10))      # 7 do JSONL + 3 do coletor; os 9 depois do corte ficam de fora

    def test_ip_nunca_no_banco(self):
        dados.gravar_meta(self.c, "corte", 1)
        self.c.commit()
        self.ler({"jf:1": S}, 1000)
        self.ler({}, 1010)
        self.ler({}, 2000)
        self.assertEqual(self.soma()[0], 1)
        self.assertNotIn("203.0.113.77", "\n".join(self.c.iterdump()))
        self.c.commit()
        for a in os.listdir(self.t.name):
            with open(f"{self.t.name}/{a}", "rb") as f:
                self.assertNotIn(b"203.0.113.77", f.read(), a)

    def test_conta_de_teste_nao_aparece(self):
        self.ler({"jf:1": dict(S, usuario="conta-teste")}, 1000)
        self.assertEqual(self.gente(1000), [])

    def test_leitura_velha_nao_se_diz_viva(self):
        dados.gravar_meta(self.c, "lido", 1000)
        self.assertTrue(coletor.ao_vivo(self.c, 1010)["vivo"])
        self.assertFalse(coletor.ao_vivo(self.c, 1100)["vivo"])


class Completo(Base):
    """O que a tela mostra a mais na fase 3."""

    CONV = {"video": True, "audio": False, "motivos": ["Legenda não aceita pelo app"], "conteiner": "ts", "vcodec": "H.264"}

    def ler(self, agora, **k):
        coletor.aplicar(self.c, {"jf:1:a": {**S, "pos": 100, "dur": 1000, "pct": 10, **k}}, lambda ip: "Natal, RJ", agora=agora)
        with self.c:
            dados.gravar_meta(self.c, "lido", agora)
        return coletor.ao_vivo(self.c, agora=agora)["gente"][0]

    def test_ip_nunca_vai_para_o_banco_nem_para_a_tela(self):
        g = self.ler(1000, ip="203.0.113.77")
        self.assertEqual(g["cidade"], "Natal")
        self.assertNotIn("203.0.113.77", json.dumps(g))
        self.c.execute("pragma wal_checkpoint(truncate)")
        self.assertNotIn(b"203.0.113.77", open(self.db, "rb").read())

    def test_posicao_anda_a_partir_da_ultima_que_mudou(self):
        self.assertEqual(self.ler(1000)["posEm"], 1000)
        self.assertEqual(self.ler(1005)["posEm"], 1000)      # o app só avisa a cada 10 s: posição igual não reinicia a conta
        self.assertEqual(self.ler(1010, pos=110)["posEm"], 1010)
        g = self.ler(1020, pos=None, pct=None)
        self.assertEqual((g["pos"], g["pct"]), (110, 10))

    def test_conversao_uma_linha_por_sessao_e_motivo(self):
        for t in (1000, 1010, 1020):
            self.ler(t, conversao=self.CONV)
        self.ler(1030, conversao={**self.CONV, "motivos": ["Bitrate acima do limite"]})
        r = carga.motivos(self.c, 1040)
        self.assertEqual({m["motivo"]: m["vezes"] for m in r["motivos"]}, {"Legenda não aceita pelo app": 1, "Bitrate acima do limite": 1})
        self.assertEqual(len(r["ultimas"]), 2)
        self.assertEqual(carga.motivos(self.c, 1040 + 31 * 86400)["motivos"], [])

    def test_nunca_vistos(self):
        id_ = lambda n: f"{n:032x}"
        obra = lambda n, nome, tipo, **k: {"Id": id_(n), "Name": nome, "Type": tipo, "DateCreated": f"2026-12-0{n}T10:00:00.0000000Z", "ProductionYear": 2020, **k}
        bib = [obra(1, "Visto", "Movie"), obra(2, "Nunca", "Movie", ImageTags={"Primary": "x"}), obra(3, "Série aberta", "Series"),
               obra(4, "Série parada", "Series"), obra(5, "Coleção", "BoxSet"), obra(6, "Duas pastas", "Movie"), {**obra(7, "Duas pastas", "Movie")},
               obra(8, "Sem ficha (2020)", "Movie")]
        def pedir(p):
            if p == "/Users":
                return [{"Id": "u1", "Name": "Olga"}, {"Id": "u2", "Name": "conta-teste"}]
            if p.startswith("/Users/u2"):
                raise AssertionError("conta de teste não conta como quem viu")
            if "IsResumable" in p:
                return {"Items": [{"Id": "ep", "SeriesId": id_(3)}]}
            return {"Items": [{"Id": id_(1)}, {"Id": id_(6)}] if p.startswith("/Users/") else bib}
        coletor.atualizar_obras(self.c, pedir)
        r = dados.nunca_vistos(self.c)
        self.assertEqual([(o["nome"], o["tipo"], bool(o["capa"])) for o in r["obras"]], [("Sem ficha (2020)", "filme", False), ("Série parada", "série", False), ("Nunca (2020)", "filme", True)])
        self.assertEqual((r["filmes"], r["series"]), (4, 2), "o total da biblioteca, para dizer quantos de quantos")
        coletor.atualizar_obras(self.c, lambda p: {"Items": []})
        self.assertEqual(len(dados.nunca_vistos(self.c)["obras"]), 3, "leitura vazia não apaga a cópia boa")

    def test_filme_de_colecao_entra_com_capa(self):
        """Sem pedir separado, o Jellyfin troca os filmes de uma coleção por uma linha só, a da coleção, e eles ficavam sem capa."""
        solto, junto = ({"Id": f"{n:032x}", "Name": nome, "Type": "Movie", "ImageTags": {"Primary": "x"}} for n, nome in ((1, "Solto"), (2, "Da coleção")))
        def pedir(p):
            if p == "/Users":
                return []
            return {"Items": [solto, junto if "CollapseBoxSetItems=false" in p else {"Id": "c" * 32, "Name": "Coleção", "Type": "BoxSet"}]}
        coletor.atualizar_obras(self.c, pedir)
        self.assertEqual({n: bool(o["capa"]) for n, o in dados.capas(self.c).items()}, {"Solto": True, "Da coleção": True})

    def test_segunda_versao_do_filme_usa_leitura_com_conta(self):
        a, b, u = "a" * 32, "b" * 32, "c" * 32
        fonte = {"Id": b, "Container": "mkv", "Size": 5, "RunTimeTicks": 60 * 10**7, "MediaStreams": []}
        pedidos = []
        def pedir(p):
            pedidos.append(p)
            if p == "/Users":
                return [{"Id": u, "Policy": {"IsAdministrator": True}}]
            if p.startswith(f"/Items/{b}?userId={u}"):
                return {"Id": b, "MediaSources": [fonte], "RunTimeTicks": 60 * 10**7}
            return {"Items": []}
        arq, dur = fontes.Fontes(pedir, stremio=False).arquivo(b, b)
        self.assertEqual((arq.get("Size"), dur), (5, 60))
        self.assertTrue(any(u in p for p in pedidos))

    def test_legenda_queimada_e_motivo(self):
        ti = {"IsVideoDirect": False, "IsAudioDirect": True, "TranscodeReasons": ["SubtitleCodecNotSupported", "MotivoNovo"], "VideoCodec": "h264"}
        k = fontes.conversao(ti, fontes.descrever({}))
        self.assertEqual((k["video"], k["audio"], fontes.modo(k)), (True, False, "convertendo vídeo"))
        self.assertEqual(len(k["motivos"]), 2)
        self.assertIn("MotivoNovo", " ".join(k["motivos"]), "motivo que não conhecemos aparece como veio")
        self.assertEqual(fontes.modo(None), "direto")

    def test_motivo_nao_acusa_a_faixa_que_passou_sem_mudanca(self):
        r = ["VideoCodecNotSupported", "AudioCodecNotSupported", "SubtitleCodecNotSupported"]
        fica = lambda v, a: " ".join(fontes.conversao({"IsVideoDirect": v, "IsAudioDirect": a, "TranscodeReasons": r}, fontes.descrever({}))["motivos"])
        self.assertNotIn("não abre áudio", fica(False, True))
        self.assertIn("não abre vídeo", fica(False, True))
        self.assertNotIn("não abre vídeo", fica(True, False))
        self.assertIn("não abre áudio", fica(True, False))


class Carga(Base):
    def proc(self, jelly, conv=(), nome="jellyfin", conversor="ffmpeg"):
        r = f"{self.t.name}/proc"
        os.makedirs(r, exist_ok=True)
        gravar(f"{r}/stat", "cpu  100 0 100 800 0 0 0 0 0 0\n")
        for pid, nome, pai, tiques in [(10, nome, 1, jelly), *((20 + i, conversor, 10, t) for i, t in enumerate(conv)), (30, "ffmpeg", 1, 9999)]:
            os.makedirs(f"{r}/{pid}", exist_ok=True)
            gravar(f"{r}/{pid}/comm", nome + "\n")
            gravar(f"{r}/{pid}/stat", f"{pid} ({nome}) S {pai} " + "0 " * 9 + f"{tiques} 0 0 0 20 0 1 0 5 0 100 " + "0 " * 30)
            gravar(f"{r}/{pid}/statm", "0 100 0 0 0 0 0\n")
            gravar(f"{r}/{pid}/status", f"Name:\t{nome}\nPPid:\t{pai}\nVmRSS:\t400 kB\n")
        return r

    def test_banda_com_video_copiado_e_a_do_video_original(self):
        """O Jellyfin informa o limite pedido pelo app (3 Mb/s), não o que sai: visto na conversão real de 22/12."""
        arq = {"bitrate": 14_400_000, "video": {"codec": "HEVC", "bitrate": 14_100_000}, "audio": {"codec": "E-AC-3"}}
        so_audio = fontes.conversao({"IsVideoDirect": True, "IsAudioDirect": False, "Bitrate": 2_900_000}, arq)
        self.assertEqual(fontes.banda(arq, so_audio), (14_100_000, "arquivo"))
        self.assertIsNone(so_audio["bitrate"])
        tudo = fontes.conversao({"IsVideoDirect": False, "IsAudioDirect": False, "Bitrate": 2_900_000}, arq)
        self.assertEqual(fontes.banda(arq, tudo), (2_900_000, "conversão"))
        self.assertEqual(fontes.banda(arq, None), (14_400_000, "arquivo"))
        self.assertEqual(fontes.banda({"bitrate": 9}, so_audio), (9, "arquivo"))

    def test_nucleos_da_conversao_sem_somar_ffmpeg_dos_outros(self):
        hz = os.sysconf("SC_CLK_TCK")
        m = carga.Carga(self.proc(0, (0,)))
        self.assertIsNone(m.ler(lambda: 100)["nucleos"], "a primeira leitura não tem com o que comparar")
        self.proc(hz * 10, (hz * 40,))
        r = m.ler(lambda: 110)
        self.assertEqual((r["ligado"], r["processos"], r["nucleosConversao"]), (True, 1, 4.0))
        self.assertIn(r["nucleos"], (1.0, 5.0))
        self.assertEqual(r["total"], os.cpu_count(), "sem o total a tela não tem como mostrar em %")

    def test_jellyfin_parado(self):
        os.makedirs(f"{self.t.name}/vazio")
        gravar(f"{self.t.name}/vazio/stat", "cpu  1 0 1 8 0 0 0 0 0 0\n")
        self.trocar(conf, DIVIDIDA=True)
        self.assertIs(carga.Carga(f"{self.t.name}/vazio").ler()["ligado"], False)
        self.trocar(conf, DIVIDIDA=False)
        self.assertIsNone(carga.Carga(f"{self.t.name}/vazio").ler()["ligado"], "pode estar em outra máquina ou contêiner: é falta de medida, não queda")

    def test_sem_proc_fica_sem_medida(self):
        self.trocar(conf, DIVIDIDA=False)
        r = carga.Carga(f"{self.t.name}/nao-existe").ler()
        self.assertEqual((r["ligado"], r["nucleos"], r["memoria"], r["processos"]), (None, None, None, 0))

    def test_so_maquina_dividida_filtra_a_conta(self):
        self.trocar(conf, DIVIDIDA=False)
        self.assertIsNone(carga.Carga("/x").dono, "servidor instalado pelo sistema roda em outra conta")
        self.trocar(conf, DIVIDIDA=True)
        self.assertEqual(carga.Carga("/x").dono, os.getuid())

    def test_faixa_sem_leitura_fica_vazia_e_pico_vale(self):
        r = {"nucleos": 2.0, "nucleosConversao": 1.0, "memoria": 5, "processos": 1}
        with self.c:
            carga.guardar(self.c, r, 8_000_000, 1, 86400)
            carga.guardar(self.c, {**r, "nucleos": 6.0}, 1_000_000, 1, 86410)
        s = carga.serie(self.c, 86400 + 3600, horas=2)
        cheias = [x for x in s if x["nucleos"] is not None]
        self.assertEqual((len(cheias), cheias[0]["nucleos"], cheias[0]["banda"]), (1, 6.0, 8_000_000))
        self.assertGreater(len(s), 5)


MAPA = {"rec": ("Recife (Centro), Pernambuco, BR", (-8.05, -34.88)), "nat": ("Natal, Rio Grande do Norte, BR", (-5.79, -35.21)),
        "goi": ("Goiânia, Goiás, BR", (-16.68, -49.25)), "apa": ("Aparecida de Goiânia, Goiás, BR", (-16.82, -49.24)),
        "vps": ("pela VPS", None), "casa": ("rede local", None), "bra": ("BR", None), "nada": (None, None)}


class JellyfinFalso(BaseHTTPRequestHandler):
    """Só o que a configuração precisa: conta os pedidos e confere a chave."""
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.server.pedidos.append((self.path, self.headers.get("Authorization")))
        bom = self.headers.get("Authorization") == 'MediaBrowser Token="chave-boa"'
        corpo = json.dumps({"/casa/System/Info": {"Version": "10.11.0"}, "/casa/Users": [{"Id": "1"}]}.get(self.path, {})).encode()
        self.send_response(200 if bom else 401)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


class Instalacao(Base):
    """O que muda de um servidor para outro: tudo pela configuração, sem nada da nossa casa."""
    def setUp(self):
        super().setUp()
        self.jf = ThreadingHTTPServer(("127.0.0.1", 0), JellyfinFalso)
        self.jf.pedidos = []
        threading.Thread(target=self.jf.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(self.jf.server_close)
        self.addCleanup(self.jf.shutdown)
        self.arq = f"{self.t.name}/chave-do-servidor"
        self.guardar("chave-boa")
        self.trocar(conf, JELLYFIN_SEGREDO=self.arq, DA_CASA=None, PASTA=self.t.name, GEO=None, AVISA=False)
        self.trocar(fontes, _u=fontes.urlsplit(f"http://127.0.0.1:{self.jf.server_port}/casa/"), RAIZ="/casa")

    def guardar(self, texto, modo=0o600):
        with open(self.arq, "w") as f:
            f.write(texto + "\n")
        os.chmod(self.arq, modo)

    def conferir(self):
        saida = []
        return conferir.rodar(saida.append), "\n".join(saida)

    def test_chave_vem_do_arquivo_e_o_caminho_base_vale(self):
        self.assertEqual(fontes.pedir("/System/Info")["Version"], "10.11.0")
        self.assertEqual(self.jf.pedidos, [("/casa/System/Info", 'MediaBrowser Token="chave-boa"')])

    def test_arquivo_da_chave_aberto_e_recusado(self):
        for modo in (0o644, 0o640, 0o604):
            self.guardar("chave-boa", modo)
            with self.assertRaisesRegex(PermissionError, "chmod 600"):
                conf.segredo(self.arq)
        self.assertEqual(self.jf.pedidos, [])

    def test_sem_chave_nem_emenda_diz_o_que_falta(self):
        self.trocar(conf, JELLYFIN_SEGREDO=None)
        with self.assertRaisesRegex(RuntimeError, "falta o arquivo com a chave"):
            fontes.chave()

    def test_sem_registro_antigo_nada_quebra(self):
        self.assertEqual(coletor.inicios_de_fora(None), {})
        self.assertEqual(dados.importar(self.c, None), (0, 0))

    def test_conferir_com_tudo_certo(self):
        ruins, texto = self.conferir()
        self.assertEqual(ruins, 0, texto)
        self.assertIn("ok    Jellyfin: versão 10.11.0, 1 conta\n", texto)
        self.assertIn("--    Cidades: sem base", texto)
        self.assertIn("--    Telegram: desligado", texto)
        self.assertTrue(texto.endswith("Tudo certo."))

    def test_conferir_diz_o_defeito_sem_contar_a_chave(self):
        self.guardar("chave-errada")
        ruins, texto = self.conferir()
        self.assertEqual((ruins, "FALTA Jellyfin: a chave não foi aceita" in texto), (1, True), texto)
        self.guardar("")
        self.assertIn("FALTA Jellyfin: o arquivo da chave está vazio", self.conferir()[1])
        self.guardar("chave-boa", 0o644)
        self.assertIn("FALTA Jellyfin: o arquivo da chave está aberto para outras contas: chmod 600", self.conferir()[1])
        os.unlink(self.arq)
        self.assertIn("FALTA Jellyfin: o arquivo da chave não existe", self.conferir()[1])
        self.guardar("chave-boa")
        self.trocar(fontes, _u=fontes.urlsplit("http://127.0.0.1:9/casa"))
        fim = self.conferir()[1]
        self.assertIn("FALTA Jellyfin: não respondeu nesse endereço", fim)
        for t in (texto, fim):
            self.assertNotIn("chave-", t)
            self.assertNotIn(self.t.name, t)

    def test_conferir_sem_servidor_nenhum(self):
        self.trocar(conf, JELLYFIN=False)
        ruins, texto = self.conferir()
        self.assertEqual(ruins, 1)
        self.assertIn("preencha “jellyfin”, “emby” ou “plex”", texto)

    def test_telegram_direto_vai_sem_som_e_no_topico(self):
        idas, resposta = [], [200]

        class Ligacao:
            def __init__(self, host, timeout=0):
                self.host = host

            def request(self, metodo, caminho, corpo=None, cab=None):
                idas.append((self.host, metodo, caminho, json.loads(corpo) if corpo else None))

            def getresponse(self):
                return type("R", (), {"status": resposta[0], "read": lambda _: b'{"ok": true, "result": {"username": "meu_bot"}}'})()

            def close(self):
                pass

        self.guardar("123:token-de-mentira")
        self.trocar(conf, TELEGRAM_SEGREDO=self.arq, TELEGRAM_CONVERSA=-100, TELEGRAM_TOPICO=7, AVISA=True)
        self.trocar(avisos.http.client, HTTPSConnection=Ligacao)
        avisos.telegram("Olga começou")
        self.assertEqual(idas, [("api.telegram.org", "POST", "/bot123:token-de-mentira/sendMessage",
                                 {"chat_id": -100, "text": "Olga começou", "parse_mode": "HTML", "disable_notification": True, "message_thread_id": 7})])
        self.trocar(conf, TELEGRAM_TOPICO=None)
        avisos.telegram("x")
        self.assertNotIn("message_thread_id", idas[-1][3])
        self.assertEqual(conferir.telegram(), (True, "bot @meu_bot; nenhuma mensagem foi enviada"))
        self.assertTrue(idas[-1][2].endswith("/getMe"))
        resposta[0] = 401
        with self.assertRaises(RuntimeError) as e:
            avisos.telegram("x")
        self.assertEqual(str(e.exception), "telegram respondeu 401", "o token não pode sair no erro")

    def test_tela_de_avisos_sabe_se_ha_canal(self):
        self.assertFalse(avisos.tela(self.c)["canal"])
        self.trocar(conf, AVISA=True)
        self.assertTrue(avisos.tela(self.c)["canal"])

    def test_sem_config_orienta_em_vez_de_estourar(self):
        r = subprocess.run([sys.executable, "-B", os.path.join(servidor.AQUI, "conf.py")], capture_output=True, text=True,
                           env={**os.environ, "PAINEL_CONFIG": f"{self.t.name}/nao-existe.json"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("config.exemplo.json", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def _conf(self, texto):
        with open(f"{self.t.name}/config.json", "w") as f:
            f.write(texto)
        r = subprocess.run([sys.executable, "-B", os.path.join(servidor.AQUI, "conf.py")], capture_output=True, text=True,
                           env={**os.environ, "PAINEL_CONFIG": f"{self.t.name}/config.json"})
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stderr

    def test_config_com_erro_de_escrita_diz_a_linha(self):
        cod, erro = self._conf('{\n  "nome": "Painel"\n  "porta": 1\n}')
        self.assertEqual(cod, 1)
        self.assertIn("perto da linha 3", erro)

    def test_config_incompleto_diz_o_que_falta(self):
        bom = {"nome": "Painel", "origem": "http://127.0.0.1:18097", "porta": 18097, "jellyfin": False,
               "plex": [{"nome": "Plex", "endereco": "http://127.0.0.1:32400", "segredo": "/x"}]}
        self.assertEqual(self._conf(json.dumps(bom))[0], 0)
        for muda, parte in (({"nome": None}, "nome"), ({"origem": "painel.exemplo"}, "origem"), ({"porta": "abc"}, "porta"),
                            ({"plex": [{"nome": "Plex", "segredo": "/x"}]}, "endereco"), ({"plex": {"nome": "Plex"}}, "Plex 1"), ({"plex": "http://x"}, "plex"),
                            ({"emby": {"endereco": "http://x"}}, "“segredo” no Emby 1"), ({"jellyfin": [{}, {"nome": "Praia"}]}, "“endereco” no Jellyfin 2")):
            cod, erro = self._conf(json.dumps({k: v for k, v in {**bom, **muda}.items() if v is not None}))
            self.assertEqual(cod, 1, muda)
            self.assertIn(parte, erro)
            self.assertIn("config.exemplo.json", erro)
        self.assertEqual(self._conf("[]")[0], 1)

    def test_porta_ocupada_orienta_em_vez_de_estourar(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); s.listen()
            with self.assertRaises(SystemExit) as e:
                servidor.criar(s.getsockname()[1], self.db)
        self.assertIn("já está em uso", str(e.exception))

    def test_chave_de_teste_nunca_atende_de_fora(self):
        for k in ({"sock": f"{self.t.name}/s"}, {"escuta": "0.0.0.0"}):
            with self.assertRaises(SystemExit):
                servidor.criar(0, self.db, modo_bancada=True, segredo="x", **k)


class DoisLugares(Base):
    """A mesma conta em duas cidades distantes ao mesmo tempo."""

    def ler(self, agora, *ips, quem="Olga", app="App · TV", **k):
        lugares.olhar(self.c, {f"jf:{i}": dict(S, usuario=quem, app=app, ip=ip, pausado=False, **k) for i, ip in enumerate(ips)}, MAPA.get, agora)

    def seguir(self, de, ate, *ips, passo=10, **k):
        for t in range(de, ate + 1, passo):
            self.ler(t, *ips, **k)

    def casos(self, agora, **k):
        return lugares.tela(self.c, agora, **k)["casos"]

    def linhas(self):
        return self.c.execute("select count(*) from lugares").fetchone()[0]

    def test_so_conta_longe_e_com_lugar_conhecido(self):
        for par in (("rec", "rec"), ("goi", "apa"), ("rec", "vps"), ("rec", "casa"), ("rec", "bra"), ("rec", "nada"), ("rec",), ()):
            self.seguir(0, 1200, *par)
            self.assertEqual(self.linhas(), 0, par)
        self.assertTrue(245 < lugares.km(MAPA["rec"][1], MAPA["nat"][1]) < 262)

    def test_aparece_depois_de_10_min(self):
        self.seguir(1000, 1590, "rec", "nat")
        self.assertEqual((lugares.ao_vivo(self.c, 1590), self.casos(1590)), ([], []))
        self.seguir(1600, 2500, "rec", "nat", "rec")
        (l,) = coletor.ao_vivo(self.c, 2500)["lugares"]
        self.assertEqual((l["quem"], l["cidades"], l["min"], l["vivo"]), ("Olga", ["Recife", "Natal"], 25, True))
        self.assertEqual(l["pontos"][0], {"cidade": "Recife", "app": "App", "aparelho": "TV", "obra": dados.separar(S["titulo"])[0]})
        self.assertEqual(lugares.ao_vivo(self.c, 2561), [])      # acabou: sai de Agora e fica anotado
        (l,) = self.casos(9000)
        self.assertEqual((l["min"], l["vivo"], l["desde"], l["ate"]), (25, False, 1000, 2500))

    def test_pausa_nao_conta(self):
        for t in range(0, 1200, 10):
            lugares.olhar(self.c, {"a": dict(S, ip="rec", pausado=False), "b": dict(S, ip="nat", pausado=True)}, MAPA.get, t)
        self.assertEqual(self.linhas(), 0)

    def test_ruido_curto_some(self):
        self.seguir(0, 400, "rec", "nat")
        self.assertEqual(self.linhas(), 1)
        self.ler(705)
        self.assertEqual(self.linhas(), 0)

    def test_emenda_e_leitura_espacada(self):
        self.seguir(0, 600, "rec", "nat")
        self.seguir(850, 1000, "rec", "nat")              # volta em 250 s: mesmo caso, sem contar o buraco
        self.assertEqual([(l["min"], l["ate"]) for l in self.casos(1000)], [(12, 1000)])
        self.seguir(1400, 2100, "rec", "nat")             # 400 s: caso novo
        self.assertEqual([l["desde"] for l in self.casos(2100)], [1400, 0])
        self.assertEqual([(x["quem"], x["vezes"], x["min"], x["ultimo"]) for x in lugares.tela(self.c, 2100)["contas"]], [("Olga", 2, 24, 2100)])
        self.seguir(10000, 12000, "rec", "nat", passo=100, quem="Iris")      # lendo de 100 em 100 s não prova nada
        self.assertEqual(len(self.casos(12000)), 2)

    def test_contas_nao_se_misturam(self):
        for t in range(0, 700, 10):
            lugares.olhar(self.c, {"a": dict(S, usuario="Olga", ip="rec", pausado=False), "b": dict(S, usuario="Iris", ip="nat", pausado=False)}, MAPA.get, t)
        self.assertEqual(self.linhas(), 0)
        for t in range(0, 700, 10):      # a grafia muda, a conta é a mesma
            lugares.olhar(self.c, {"a": dict(S, usuario="Olga", ip="rec", pausado=False), "b": dict(S, usuario="olga", ip="nat", pausado=False)}, MAPA.get, t)
        self.assertEqual(self.linhas(), 1)

    def test_conta_de_teste_fica_fora(self):
        self.seguir(0, 900, "rec", "nat", quem="conta-teste")
        self.assertEqual((lugares.ao_vivo(self.c, 900), self.casos(900), lugares.tela(self.c, 900)["contas"]), ([], [], []))
        self.assertEqual((len(lugares.ao_vivo(self.c, 900, True)), len(self.casos(900, com_teste=True))), (1, 1))

    def test_sem_ip_nem_coordenada(self):
        mapa = {"8.8.4.4": MAPA["rec"], "1.0.0.1": MAPA["nat"]}
        for t in range(0, 900, 10):
            lugares.olhar(self.c, {i: dict(S, ip=i, pausado=False) for i in mapa}, mapa.get, t)
        self.c.commit()
        tudo = "\n".join(self.c.iterdump()) + json.dumps(lugares.tela(self.c, 890)) + json.dumps(lugares.ao_vivo(self.c, 890))
        self.assertIn("Recife", tudo)
        for x in ("8.8.4.4", "1.0.0.1", "8.05", "34.88", "35.21"):
            self.assertNotIn(x, tudo)

    def test_xaras_ganham_o_estado(self):
        mapa = {"a": ("Bom Jesus, Goiás, BR", (-18.2, -49.7)), "b": ("Bom Jesus, Piauí, BR", (-9.07, -44.36))}
        for t in range(0, 700, 10):
            lugares.olhar(self.c, {i: dict(S, ip=i, pausado=False) for i in mapa}, mapa.get, t)
        self.assertEqual(self.casos(690)[0]["cidades"], ["Bom Jesus, Goiás", "Bom Jesus, Piauí"])
        self.assertEqual([p["cidade"] for p in self.casos(690)[0]["pontos"]], ["Bom Jesus, Goiás", "Bom Jesus, Piauí"])

    def test_hora_do_jellyfin(self):
        """Sete casas depois do segundo e "Z" no fim: o Python 3.10 não lê isso sozinho."""
        for t in ("2026-12-23T10:59:28.1234567Z", "2026-12-23T10:59:28Z", "2026-12-23T07:59:28.5-03:00"):
            self.assertEqual(fontes.instante(t), 1798023568)

    def test_base_de_cidades(self):
        class Falsa:
            tipo = "DBIP-City-Lite"

            def metadata(self):
                return type("M", (), {"database_type": self.tipo})

            def get(self, ip):
                return {"8.8.8.8": {"city": {"names": {"en": "Recife"}}, "country": {"iso_code": "BR"}, "location": {"latitude": 1.5, "longitude": 2.5}},
                        "9.9.9.9": {"country": {"iso_code": "BR"}, "location": {"latitude": 1.5, "longitude": 2.5}}}.get(ip)
        velho, hora = dict(fontes._geo), os.path.getmtime
        self.addCleanup(fontes._geo.update, velho)
        self.addCleanup(setattr, os.path, "getmtime", hora)
        os.path.getmtime = lambda p: 1
        self.addCleanup(setattr, fontes, "GEO", None)
        pacote = sys.modules.get("maxminddb")                        # opcional: o teste não pede o pacote instalado
        self.addCleanup(lambda: sys.modules.update(maxminddb=pacote) if pacote else sys.modules.pop("maxminddb", None))
        sys.modules["maxminddb"] = type(sys)("maxminddb")
        self.assertEqual(fontes.lugar("8.8.8.8"), (None, None))      # sem base na configuração: sai calado
        self.assertIsNone(fontes.credito())
        fontes.GEO = "cidades.mmdb"
        fontes._geo.update(db=Falsa(), quando=1)
        self.assertEqual(fontes.lugar("8.8.8.8"), ("Recife, BR", (1.5, 2.5)))
        self.assertEqual(fontes.cidade("8.8.8.8"), "Recife, BR")
        self.assertEqual(fontes.lugar("9.9.9.9"), ("BR", None))      # só o país: a coordenada seria o meio do mapa
        for ip, r in (("192.168.0.2", "rede local"), ("", None), ("x", None), ("1.1.1.1", None)):
            self.assertEqual(fontes.lugar(ip), (r, None), ip)
        self.assertEqual(fontes.credito(), {"texto": "IP Geolocation by DB-IP", "endereco": "https://db-ip.com"})
        Falsa.tipo = "Minha-Base"                                    # base própria não deve crédito a ninguém
        self.assertIsNone(fontes.credito())

    def test_defeito_nao_derruba_o_coletor(self):
        class Le:
            def jellyfin(self):
                return {"jf:1": {**S, "banda": None, "conversao": None}}

            def nuvio(self):
                return {}

        class Mede:
            def ler(self):
                return {"nucleos": 0, "nucleosConversao": 0, "memoria": 0, "processos": 0, "ligado": True, "maquina": 0}
        pulso, parar, erros = coletor.Pulso(), threading.Event(), []
        for alvo, nome, falso in ((fontes, "Fontes", Le), (carga, "Carga", Mede), (coletor, "manutencao", lambda *a: None),
                                  (coletor, "erro", lambda onde, e: erros.append(onde)), (coletor, "inicios_de_fora", dict),
                                  (lugares, "olhar", lambda *a: 1 / 0)):
            self.addCleanup(setattr, alvo, nome, getattr(alvo, nome))
            setattr(alvo, nome, falso)
        fio = threading.Thread(target=coletor.rodar, args=(self.db, pulso, parar), daemon=True)
        fio.start()
        pulso.esperar(0, 10)
        parar.set()
        pulso.acorda.set()
        fio.join(10)
        self.assertEqual((erros[:1], len(self.gente())), (["lugares"], 1))

    def gente(self):
        return coletor.ao_vivo(self.c)["gente"]


class Mapa(Base):
    PONTOS = {"1": ("Recife, Pernambuco, BR", (-8.0512, -34.8769)), "2": ("Goiânia, Goiás, BR", (-16.6786, -49.2539)),
              "3": ("pela VPS", None), "4": ("BR", None), "5": ("Bom Jesus, Goiás, BR", (-18.2, -49.7)), "6": ("Bom Jesus, Piauí, BR", (-9.1, -44.4))}

    def lugar(self, ip):
        return self.PONTOS.get(ip, (None, None))

    def ler(self, t, ip="1", usuario="Olga", titulo="Obra S01E02 · Nome", chave="k", app="App · TV"):
        s = {"usuario": usuario, "titulo": titulo, "app": app, "ip": ip}
        with self.c:
            self.c.execute("insert or ignore into agora values(?,?,?,null,'{}')", (chave, t, t))
        mapa.olhar(self.c, {chave: s}, self.lugar, t)

    def tela(self, dias=0, agora=100000, **k):
        return mapa.tela(self.c, dias, agora, **k)

    def test_soma_por_cidade_com_o_meio_arredondado_e_sem_ip(self):
        for t in range(1000, 4601, 600):
            self.ler(t)
        r = self.tela()["cidades"]
        self.assertEqual([(x["nome"], x["min"], x["lat"], x["lon"]) for x in r], [("Recife", 60, -8.1, -34.9)])
        self.assertEqual((r[0]["gente"], r[0]["obras"]), ([{"quem": "Olga", "min": 60, "ultimo": 4600}], [{"obra": "Obra", "min": 60}]))
        colunas = {x[1] for tab in ("onde", "cidades") for x in self.c.execute(f"pragma table_info({tab})")}
        self.assertFalse(colunas & {"ip", "dados"})

    def test_trocar_de_cidade_no_meio_divide_o_tempo(self):
        for t, ip in ((1000, "1"), (1600, "1"), (1605, "2"), (2205, "2"), (2210, "1"), (2810, "1")):
            self.ler(t, ip)
        self.assertEqual([(x["nome"], x["min"]) for x in self.tela()["cidades"]], [("Recife", 20), ("Goiânia", 10)])

    def test_reconectar_continua_a_mesma_linha(self):
        self.ler(1000)
        with self.c:
            self.c.execute("delete from agora")
            self.c.execute("insert into agora values('nova',1000,1000,null,'{}')")
        self.ler(1600, chave="nova")
        self.assertEqual(self.c.execute("select count(*) from onde").fetchone()[0], 1)

    def test_sem_cidade_fica_fora_do_mapa_com_o_nome_do_motivo(self):
        for ip, q in (("3", "Ana"), ("4", "Bia"), ("9", "Edu")):
            self.ler(1000, ip, q, chave=q)
            self.ler(1600, ip, q, chave=q)
        r = self.tela()
        self.assertEqual((r["cidades"], sorted((x["nome"], x["min"], len(x["gente"])) for x in r["fora"])),
                         ([], [("cidade não informada", 20, 2), ("pela VPS", 10, 1)]))

    def test_periodo_corta_o_que_veio_antes(self):
        self.ler(86400)
        self.ler(90000)
        self.assertEqual(self.tela(1, 86400 + 88200)["cidades"][0]["min"], 30)
        self.assertEqual(self.tela(1, 86400 * 3)["cidades"], [])

    def test_xaras_ganham_o_estado(self):
        self.ler(1000, "5")
        self.ler(1000, "6", "Ana", chave="a")
        self.assertEqual(sorted(x["nome"] for x in self.tela()["cidades"]), ["Bom Jesus, Goiás", "Bom Jesus, Piauí"])

    def test_emulador_e_teste_com_qualquer_grafia(self):
        for app in ("sdk_gphone64_x86_64", "Sdk_google_atv64_amati_x86_64", "Android SDK built for x86_64", "aparelho-teste"):
            self.assertTrue(dados.eh_teste("Olga", f"Casa Android · {app}"), app)
        for app in ("Telefone novo", "Windows", "AFTSDK4", None):
            self.assertFalse(dados.eh_teste("Olga", app and f"App da Casa · {app}"), app)

    def test_teste_nao_aparece(self):
        self.ler(1000, usuario="conta-teste")
        self.assertEqual(self.tela()["cidades"], [])
        self.assertEqual(len(self.tela(com_teste=True)["cidades"]), 1)

    def test_app_aberto_entra_sem_tempo_e_sem_repetir(self):
        def abriu(visto, ip="1"):
            return {"usuario": "Olga", "visto": visto, "ip": ip, "app": "App · TV"}
        mapa.abriram(self.c, [abriu(1000.7), abriu(900), abriu(2000), abriu(5, "3")], self.lugar)
        mapa.abriram(self.c, [abriu(2000)], self.lugar)
        r = self.tela()
        self.assertEqual([(x["nome"], x["min"], x["ultimo"], x["obras"], len(x["gente"])) for x in r["cidades"]], [("Recife", 0, 2000, [], 1)])
        self.assertEqual(r["fora"], [])


class Api(Base):
    def setUp(self):
        super().setUp()
        self.escrever(linha("2026-12-22T14:00:00-03:00", 10))
        dados.importar(self.c, self.js)
        velho, entrada.ARQ = entrada.ARQ, f"{self.t.name}/login.json"
        self.addCleanup(setattr, entrada, "ARQ", velho)
        self.s = self.subir(modo_bancada=True, segredo="segredo-de-teste")

    def subir(self, **k):
        s = servidor.criar(0, self.db, **k)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return s

    def pedir(self, caminho, corpo=None, em=None, **h):
        c = http.client.HTTPConnection("127.0.0.1", (em or self.s).server_port, timeout=10)
        c.request("GET" if corpo is None else "POST", caminho, None if corpo is None else json.dumps(corpo), h)
        r = c.getresponse()
        dado = r.read()
        c.close()
        self.biscoito = (r.getheader("Set-Cookie") or "").split(";")[0]
        return r.status, dado

    def postar(self, caminho, corpo=None, **h):
        s, d = self.pedir(caminho, corpo or {}, **{"X-Painel": "1", **h})
        return s, json.loads(d)


class Servidor(Api):
    H = {"X-Chave": "segredo-de-teste"}
    ROTAS = ["/", "/index.html", "/tela.js", "/acoes.js", "/estilo.css", "/comum.js", "/extras.js", "/ficha.js", "/api/mapa", "/entrar.html", "/sw.js", "/capa/" + "a" * 32,
             "/nao-existe", *("/api/" + x for x in ("agora", "vivo", "dia", "historico", "numeros", "servidor", "nunca", "lugares", "conta", "moradores", "avisos",
                                              "nada"))]

    def test_sem_login_401_em_tudo(self):
        real = self.subir()      # como vai rodar de verdade: sem a chave de teste
        for s, h in ((self.s, {}), (self.s, {"X-Chave": "errada"}), (self.s, {**self.H, "Host": "mau.exemplo"}), (real, {}), (real, self.H),
                     (real, {"Cookie": "assistindo=segredo-de-teste; sessao=inventada"})):
            for p in self.ROTAS:
                self.assertEqual(self.pedir(p, em=s, **h)[0], 401, (p, h))
        for p in ("/api/sair", "/api/convite", "/api/remover", "/api/avisos", "/api/mensagem", "/api/encerrar", "/api/nada"):
            self.assertEqual(self.pedir(p, {}, em=real, **{"X-Painel": "1"})[0], 401, p)
            self.assertEqual(self.pedir(p, {}, **self.H)[0], 403, p)      # sem o cabeçalho próprio, nem com chave
            self.assertEqual(self.pedir(p, {}, **self.H, **{"X-Painel": "1", "Origin": "https://mau.exemplo"})[0], 403, p)

    def test_ajustes_dos_avisos(self):
        X = {**self.H, "X-Painel": "1"}
        quem = conf.DONO or "dona"
        antes = json.loads(self.pedir("/api/avisos", **self.H)[1])
        self.assertEqual((antes["ligado"], [t for t, v in antes["tipos"].items() if v], antes["silencio"]), (True, ["comecou"], None))
        self.assertEqual({p["nome"].casefold(): p["avisar"] for p in antes["pessoas"]}[quem], False)      # o dono fica fora por padrão
        st, corpo = self.pedir("/api/avisos", {"tipo": "recorde", "avisar": True}, **X)
        self.assertEqual((st, json.loads(corpo)["tipos"]["recorde"]), (200, True))
        self.assertTrue(json.loads(self.pedir("/api/avisos", **self.H)[1])["tipos"]["recorde"])
        for ruim in ({}, {"tipo": "outro", "avisar": True}, {"silencio": {"de": "07:00", "ate": "07:00"}}, [1], "x"):
            self.assertEqual(self.pedir("/api/avisos", ruim, **X)[0], 400, ruim)

    def test_socket_privado(self):
        """O que vai para a internet atende num arquivo 0600, sem porta e sem a chave de teste."""
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        cam = pasta.name + "/nova/s"
        servidor.criar(0, self.db, sock=cam).server_close()      # instalação limpa: a pasta ainda não existe
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(cam)).st_mode), 0o700)
        os.unlink(cam)
        with socket.socket(socket.AF_UNIX) as velho:      # sobra de um servidor que caiu: não pode impedir de subir
            velho.bind(cam)
        self.subir(sock=cam)
        self.assertEqual(stat.S_IMODE(os.stat(cam).st_mode), 0o600)

        def pede(caminho, **h):
            c = http.client.HTTPConnection(conf.HOST)
            c.sock = socket.socket(socket.AF_UNIX)
            c.sock.connect(cam)
            c.request("GET", caminho, None, h)
            r = c.getresponse()
            r.read()
            c.close()
            return r.status
        for p in self.ROTAS:
            self.assertEqual(pede(p, **self.H), 401, p)
        self.assertEqual(pede("/entrar.js"), 200)
        for k in ({"sock": cam}, {"sock": cam + "2", "modo_bancada": True, "segredo": "x"}):      # já ocupado; chave de teste
            with self.assertRaises(SystemExit):
                servidor.criar(0, self.db, **k)

    def test_rajada_no_socket_nao_e_recusada(self):
        """A página pede umas 11 coisas de uma vez; com a fila padrão (5) o socket Unix recusava o resto (502, 25/12)."""
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        cam = pasta.name + "/s"
        srv = servidor.criar(0, self.db, sock=cam)      # escuta, mas ainda não atende: é a fila que segura todo mundo
        self.addCleanup(srv.server_close)
        for i in range(40):
            c = socket.socket(socket.AF_UNIX)
            self.addCleanup(c.close)
            c.setblocking(False)
            self.assertEqual(c.connect_ex(cam), 0, f"conexão {i + 1} recusada")

    def test_o_que_abre_sem_login_nao_tem_dado(self):
        for p in servidor.ABERTOS:
            codigo, corpo = self.pedir(p)
            self.assertEqual(codigo, 200, p)
            self.assertNotIn(b"Olga", corpo)
        self.assertIn(conf.NOME.encode(), self.pedir("/app.webmanifest")[1])
        self.assertEqual(json.loads(self.pedir("/app.webmanifest")[1])["madoakari"], 1, "o app do Android reconhece o painel por este campo, com qualquer nome")
        self.assertEqual(self.pedir("/.well-known/../../config.json")[0], 401)

    def test_imagem_pela_metade_e_pedida_de_novo(self):
        """O Jellyfin entrega o arquivo vazio ou cortado enquanto o gera (14 de 20 tamanhos em 22/12)."""
        inteira, fila = b"\xff\xd8" + b"x" * 50 + b"\xff\xd9", []

        class Falso(BaseHTTPRequestHandler):
            def do_GET(self):
                corpo = fila.pop(0) if fila else inteira
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *a):
                pass
        j = ThreadingHTTPServer(("127.0.0.1", 0), Falso)
        threading.Thread(target=j.serve_forever, daemon=True).start()
        self.addCleanup(j.server_close)
        self.addCleanup(j.shutdown)
        self.addCleanup(setattr, fontes, "ligar", fontes.ligar)
        fontes.ligar = lambda prazo: http.client.HTTPConnection(*j.server_address, timeout=prazo)
        fila[:] = [b"", inteira[:20]]
        self.assertEqual(self.pedir("/capa/" + "a" * 32, **self.H), (200, inteira))
        fila[:] = [b""] * 9
        self.assertEqual(self.pedir("/capa/" + "a" * 32, **self.H)[0], 404, "nunca entrega (nem manda guardar) imagem quebrada")

    def test_nome_vem_so_da_configuracao(self):
        velho, conf.NOME = conf.NOME, "Nome de Prova"
        self.addCleanup(setattr, conf, "NOME", velho)
        for p in ("/", "/sw.js", "/app.webmanifest"):
            corpo = self.pedir(p, **self.H)[1].decode()
            self.assertIn("Nome de Prova", corpo, p)
            self.assertNotIn(">Assistindo<", corpo, p)
        self.assertIn("Nome de Prova", self.pedir("/")[1].decode())      # tela de entrada

    def test_com_chave(self):
        for p in ("agora", "dia?data=2026-12-22", "historico?pessoa=olga", "numeros?dias=0", "servidor", "nunca", "conta"):
            self.assertEqual(self.pedir("/api/" + p, **self.H)[0], 200, p)
        self.assertEqual(self.pedir("/api/agora", Cookie="assistindo=segredo-de-teste")[0], 200)
        self.assertEqual(json.loads(self.pedir("/api/historico?pessoa=olga", **self.H)[1])["minutos"], 10)

    def test_entrada_ruim(self):
        for p in ("/api/dia?data=ontem", "/api/numeros?dias=x"):
            self.assertEqual(self.pedir(p, **self.H)[0], 400, p)
        for p in ("/../dados.py", "/%2e%2e/dados.py", "/capa/../../System/Info"):
            self.assertEqual(self.pedir(p, **self.H)[0], 404, p)
        self.assertEqual(self.pedir("/api/remover", [1], **self.H, **{"X-Painel": "1"})[0], 400)
        self.assertEqual(self.pedir("/api/remover", {"x": "a" * 21000}, **self.H, **{"X-Painel": "1"})[0], 413)

    def test_so_local(self):
        self.assertEqual(self.s.server_address[0], "127.0.0.1")

    def test_ao_vivo_empurra_so_o_que_mudou_e_fecha_quando_o_login_acaba(self):
        tk = None
        with entrada._mudar() as d:
            tk = entrada._nova_sessao(d, "celular", "k1")
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=10)
        c.request("GET", "/api/vivo", headers={"Cookie": f"{entrada.COOKIE}={tk}"})
        r = c.getresponse()
        self.assertEqual((r.status, r.getheader("X-Accel-Buffering")), (200, "no"))

        def proximo():
            linhas = []
            while (x := r.readline().decode()) not in ("\n", ""):
                linhas.append(x.strip())
            return linhas
        self.assertEqual(json.loads(proximo()[0][6:])["gente"], [])
        self.assertEqual(self.s.pulso.olhando, 1)
        self.s.pulso.bateu()
        self.assertNotIn("gente", json.loads(proximo()[0][6:]))
        coletor.aplicar(self.c, {"jf:1:a": dict(S)}, lambda ip: "Natal, RJ")
        self.s.pulso.bateu()
        self.assertEqual(len(json.loads(proximo()[0][6:])["gente"]), 1)
        entrada.sair(tk)
        self.s.pulso.bateu()
        self.assertEqual(proximo()[0], "event: saiu")
        self.assertEqual(r.read(), b"")
        c.close()


class Acoes(Api):
    """Jellyfin falso: `sessoes` é o que ele mostra, `mandados` é o que chegou nele. Nada aqui fala com o de verdade."""
    ITEM = "b" * 32

    def setUp(self):
        super().setUp()
        self.mandados, self.obedece = [], True
        self.sessao = {"Id": "s1", "UserName": "conta-teste", "SupportsMediaControl": True, "SupportedCommands": ["DisplayMessage"],
                       "NowPlayingItem": {"Id": self.ITEM}}

    def pedir_jf(self, _):
        return [json.loads(json.dumps(self.sessao))]

    def mandar_jf(self, caminho, corpo=None):
        self.mandados.append((caminho, corpo))
        if caminho.endswith("/Stop") and self.obedece:
            self.sessao.pop("NowPlayingItem", None)

    def fazer(self, tipo, so_teste=False, **k):
        corpo = {"id": f"jf:s1:{self.ITEM}", "quem": "conta-teste", **k}
        return acoes.fazer(tipo, corpo, so_teste, self.pedir_jf, self.mandar_jf, lambda _: None)

    def test_mensagem_vai_limpa_e_so_ela(self):
        self.assertEqual(self.fazer("mensagem", texto="  Oi,\n\x00 tudo\tbem? "), (200, {"ok": True}))
        self.assertEqual(self.mandados, [("/Sessions/s1/Message", {"Header": "Servidor da Ana", "Text": "Oi, tudo bem?", "TimeoutMs": 15000})])

    def test_texto_vazio_comprido_ou_de_outro_tipo_nao_sai(self):
        for ruim in ("", " \n ", None, "a" * 201, ["oi"], 5):
            with self.assertRaises(ValueError, msg=ruim):
                self.fazer("mensagem", texto=ruim)
        with self.assertRaises(ValueError):
            self.fazer("encerrar", texto="a" * 201)
        self.assertEqual(self.mandados, [])

    def test_encerrar_diz_se_parou_de_verdade(self):
        self.assertEqual(self.fazer("encerrar"), (200, {"ok": True, "parou": True}))
        self.assertEqual([x for x, _ in self.mandados], ["/Sessions/s1/Playing/Stop"])
        self.sessao["NowPlayingItem"], self.obedece = {"Id": self.ITEM}, False
        self.assertEqual(self.fazer("encerrar"), (200, {"ok": True, "parou": False}), "o Jellyfin aceitou, mas o aparelho continuou")

    def test_motivo_vai_antes_da_parada(self):
        self.fazer("encerrar", texto="Manutenção")
        self.assertEqual([x for x, _ in self.mandados], ["/Sessions/s1/Message", "/Sessions/s1/Playing/Stop"])
        self.mandados.clear()
        self.sessao.update(SupportedCommands=[], NowPlayingItem={"Id": self.ITEM})
        self.fazer("encerrar", texto="Manutenção")
        self.assertEqual([x for x, _ in self.mandados], ["/Sessions/s1/Playing/Stop"], "sem mensagem no app, só a parada")

    def test_nunca_atinge_outra_pessoa_nem_outra_obra(self):
        for k in ({"quem": "outra"}, {"quem": None}, {"id": f"jf:s2:{self.ITEM}"}, {"id": "jf:s1:" + "c" * 32}):
            self.assertEqual(self.fazer("encerrar", **k)[0], 409, k)
        for ruim in (None, "", "st:x", 5, "jf:s1", f"jf:s1:{self.ITEM}:x"):
            with self.assertRaises(ValueError, msg=ruim):
                self.fazer("encerrar", id=ruim)
        self.sessao.pop("NowPlayingItem")
        self.assertEqual(self.fazer("encerrar")[0], 409)
        self.assertEqual(self.mandados, [])

    def test_app_que_nao_aceita(self):
        self.sessao["SupportedCommands"] = []
        self.assertEqual((fontes.aceita(self.sessao), self.fazer("mensagem", texto="oi")[0]), (["encerrar"], 409))
        self.sessao["SupportsMediaControl"] = False
        self.assertEqual((fontes.aceita(self.sessao), self.fazer("encerrar")[0]), ([], 409))
        self.assertEqual(self.mandados, [])

    def test_bancada_so_mexe_na_conta_de_teste(self):
        self.sessao.update(UserName="pessoa", DeviceName="Bancada")      # aparelho de teste não basta
        self.assertEqual(self.fazer("encerrar", so_teste=True, quem="pessoa")[0], 403)
        self.assertEqual(self.mandados, [])

    def test_rotas(self):
        self.s = self.subir(modo_bancada=True, segredo="segredo-de-teste")
        antes, vistos = acoes.fazer, []
        self.addCleanup(setattr, acoes, "fazer", antes)
        acoes.fazer = lambda tipo, corpo, so_teste: vistos.append((tipo, corpo, so_teste)) or (200, {"ok": True})
        for tipo in ("mensagem", "encerrar"):
            self.assertEqual(self.postar("/api/" + tipo, {"id": "x"}, **{"X-Chave": "segredo-de-teste"}), (200, {"ok": True}))
        self.assertEqual(vistos, [("mensagem", {"id": "x"}, True), ("encerrar", {"id": "x"}, True)])
        acoes.fazer = antes
        self.assertEqual(self.postar("/api/encerrar", {"id": "x"}, **{"X-Chave": "segredo-de-teste"})[0], 400)


class ComPlex(Api):
    """Um servidor Plex de mentira (plex_falso.py) no lugar do de um amigo. Nenhum Plex de verdade entra aqui."""
    def setUp(self):
        super().setUp()
        self.px = falso.Falso()
        self.addCleanup(self.px.fechar)
        self.segredo = f"{self.t.name}/chave"
        with open(self.segredo, "w") as f:
            f.write(falso.CHAVE + "\n")
        os.chmod(self.segredo, 0o600)
        self.p = plex.Plex(1, "Casa do João", self.px.endereco, self.segredo)
        plex.SERVIDORES[1] = self.p
        self.addCleanup(plex.SERVIDORES.clear)

    def ler(self, *tocando):
        self.px.tocando = list(tocando)
        return self.p.sessoes()

    def uma(self, s):
        return next(iter(self.ler(s).values()))


class PlexLeitura(ComPlex):
    def test_direto_traz_tudo_que_a_ficha_mostra(self):
        [(chave, s)] = self.ler(falso.sessao()).items()
        self.assertEqual(chave, "px:1:s1:501")
        self.assertEqual((s["usuario"], s["titulo"], s["modo"], s["pct"], s["qualidade"]), ("conta-teste", "O Castelo Animado (2004)", "direto", 25, "4K HEVC HDR10"))
        self.assertEqual((s["app"], s["ip"], s["capa"], s["tem_fundo"], s["conversao"]), ("Plex for Android (TV) · SHIELD da sala", "203.0.113.9", "p1-501", True, None))
        self.assertEqual((s["arquivo"]["audio"]["canais"], s["arquivo"]["legenda"]["codec"]), ("5.1", "SRT"))
        self.assertLessEqual(set(coletor.GUARDAR), set(s) | {"cidade", "pos_em"})

    def test_convertendo_mostra_o_original_e_o_que_mudou(self):
        s = self.uma(falso.convertendo())
        self.assertEqual((s["modo"], s["arquivo"]["video"]["codec"], s["conversao"]["vcodec"], s["conversao"]["res"]), ("convertendo vídeo", "HEVC", "H.264", "1080p"))
        self.assertEqual(s["conversao"]["motivos"], ["vídeo de HEVC para H.264", "imagem de 4K para 1080p", "áudio de E-AC-3 para AAC"])
        self.assertEqual((s["banda"], s["banda_de"]), (8_200_000, "conversão"))

    def test_convertendo_sem_a_ficha_ainda_aparece(self):
        self.px.fichas.clear()
        s = self.uma(falso.convertendo())
        self.assertEqual((s["titulo"], s["modo"]), ("O Castelo Animado (2004)", "convertendo vídeo"))

    def test_so_audio_e_so_formato(self):
        ts = falso.convertendo()["TranscodeSession"]
        audio = self.uma(falso.convertendo(TranscodeSession={**ts, "videoDecision": "copy", "videoCodec": "hevc", "width": 3840, "height": 2160}))
        self.assertEqual((audio["conversao"]["video"], audio["conversao"]["audio"]), (False, True))
        self.assertEqual(audio["conversao"]["motivos"], ["áudio de E-AC-3 para AAC"])
        formato = self.uma(falso.convertendo(TranscodeSession={**ts, "videoDecision": "copy", "audioDecision": "copy", "videoCodec": "hevc", "audioCodec": "eac3",
                                                               "width": 3840, "height": 2160}))
        self.assertEqual((formato["conversao"]["video"], formato["conversao"]["audio"], formato["conversao"]["motivos"]), (False, False, ["formato de MKV para MPEGTS"]))

    def test_legenda_gravada_na_imagem_e_motivo(self):
        ts = {**falso.convertendo()["TranscodeSession"], "subtitleDecision": "burn"}
        s = self.uma(falso.convertendo(TranscodeSession=ts))
        self.assertIn("legenda gravada na imagem", s["conversao"]["motivos"])
        self.assertIsNone(s["arquivo"]["legenda"], "em uso, mas o Plex não disse qual: não é desligada")
        self.assertEqual(self.uma(falso.convertendo())["arquivo"]["legenda"], {"desligada": True})

    def test_episodio_usa_a_capa_da_serie(self):
        s = self.uma(falso.sessao(type="episode", ratingKey="900", grandparentRatingKey="77", grandparentTitle="Gintama", parentIndex=2, index=3, title="O começo"))
        self.assertEqual((s["titulo"], s["tipo"], s["capa"]), ("Gintama S02E03 · O começo", "Episode", "p1-77"))

    def test_ao_vivo_nao_tem_fim_nem_capa(self):
        m = [{**falso.midia(falso.VIDEO)[0], "channelTitle": "Canal 4"}]
        s = self.uma(falso.sessao(live="1", type="clip", ratingKey="/livetv/sessions/x", Media=m, duration=None))
        self.assertEqual((s["titulo"], s["tipo"], s["dur"], s["pct"], s["capa"]), ("Canal 4", "TvChannel", None, None, None))

    def test_musica_e_foto_ficam_de_fora(self):
        self.assertEqual(self.ler(falso.sessao(type="track"), falso.sessao(2, type="photo")), {})
        self.assertEqual(self.ler(), {})

    def test_dado_faltando_ou_torto_nao_derruba_a_leitura(self):
        nua = {"type": "movie", "sessionKey": "9", "title": "Sem nada", "User": {"title": "conta-teste"}}
        tortas = [nua, {**nua, "Media": [], "Player": None, "Session": None, "TranscodeSession": None}, {**nua, "Media": [{"Part": []}]},
                  {**nua, "Media": [{"Part": [{"Stream": None}]}], "TranscodeSession": {"progress": "x", "speed": None, "width": ""}},
                  {**nua, "viewOffset": "abc", "duration": 0, "year": "", "ratingKey": "../../x"}, {**falso.sessao(), "Media": falso.midia({"streamType": 1}, {"streamType": 2}, {})}]
        for t in tortas:
            s = self.uma(t)
            self.assertIsNone(json.loads(json.dumps(s))["pct"] if t.get("type") and "viewOffset" not in t else None, t)
            self.assertNotIn("/", s["capa"] or "")
        self.assertEqual(self.ler({"type": "movie", "title": "Sem dono"}), {}, "sem pessoa nem aparelho não entra")

    def test_servidor_sem_dono_manda_a_pessoa_vazia(self):
        s = lambda conta: falso.sessao(User={}, Player={"userID": conta, "title": "Chrome", "state": "playing"})
        self.assertEqual(self.uma(s(1))["usuario"], "conta-teste")
        self.assertEqual(self.uma(s(2))["usuario"], "Olga")
        self.assertEqual(sum(c.startswith("/accounts") for _, c in self.px.pedidos), 1, "a lista de contas fica guardada")
        self.assertEqual(self.uma(s(9))["usuario"], "Sem conta")
        self.p.nomes = (0, {})
        self.px.contas = []
        self.assertEqual(self.uma(s(1))["usuario"], "Sem conta")

    def test_tamanho_da_imagem_convertida(self):
        real = falso.convertendo()
        ts = real["TranscodeSession"]
        self.assertNotIn("width", ts)
        self.assertIn("imagem de 4K para 1080p", self.uma(real)["conversao"]["motivos"])
        antigo = json.loads(json.dumps(real))                  # versão que manda o tamanho na própria conversão
        del antigo["Media"][0]["Part"][0]["decision"]
        antigo["TranscodeSession"].update(width=1280, height=720)
        self.assertIn("imagem de 4K para 720p", self.uma(antigo)["conversao"]["motivos"])
        del antigo["TranscodeSession"]["width"], antigo["TranscodeSession"]["height"]
        self.assertFalse([m for m in self.uma(antigo)["conversao"]["motivos"] if m.startswith("imagem")], "sem saber o tamanho não inventa")

    def test_conversao_que_falhou(self):
        s = falso.convertendo()
        s["TranscodeSession"]["error"] = True
        self.assertEqual(self.uma(s)["conversao"]["motivos"], ["a conversão falhou no servidor"])

    def test_encerrar_so_aparece_com_plex_pass(self):
        self.assertEqual(self.uma(falso.sessao())["aceita"], ["encerrar", "motivo"])
        self.px.passe, self.p.passe = False, (0, False)
        self.assertEqual(self.uma(falso.sessao())["aceita"], [])

    def test_chave_so_no_cabecalho_e_nunca_no_erro(self):
        self.ler(falso.convertendo())
        self.assertFalse([c for _, c in self.px.pedidos if falso.CHAVE in c])
        for codigo in (302, 401, 500):
            self.px.quebra = codigo
            with self.assertRaises(vigia.Recusou) as e:
                self.p.sessoes()
            self.assertEqual(e.exception.codigo, codigo, "desvio não é seguido")
            self.assertNotIn(falso.CHAVE, repr(e.exception) + str(e.exception))

    def test_chave_aberta_para_outros_e_recusada(self):
        os.chmod(self.segredo, 0o644)
        with self.assertRaises(PermissionError):
            self.p.sessoes()
        self.assertEqual(self.px.pedidos, [])

    def test_com_mais_de_um_o_nome_do_servidor_aparece(self):
        dois = plex.abrir([{"nome": "Casa", "endereco": "http://127.0.0.1:1", "segredo": "/x"}, {"nome": "Plex da Ana", "endereco": "https://ana.exemplo", "segredo": "/y"}])
        self.assertEqual([(p.fonte, p.servico, p.casa) for p in dois.values()], [("px:1:", "Plex", ("127.0.0.1", 1)), ("px:2:", "Plex da Ana", ("ana.exemplo", 443))],
                         "o primeiro guarda o nome de sempre: acrescentar outro não muda o histórico")
        um = plex.abrir([{"nome": "Plex", "endereco": "http://127.0.0.1:1", "segredo": "/x"}])[1]
        self.assertEqual((um.servico, um.rotulo), ("Plex", "Plex"), "o --conferir não escreve “Plex Plex”")
        with self.assertRaises(ValueError):
            plex.abrir([{"endereco": "arquivo", "segredo": "/x"}])


class PlexNoPainel(ComPlex):
    T0 = 1_800_000_000

    def gravar(self, atuais, agora, cegos=()):
        return coletor.aplicar(self.c, atuais, lambda ip: "Natal, BR", agora, cegos=cegos)

    def test_servidor_sem_resposta_segura_a_pessoa_por_cinco_minutos(self):
        s = self.ler(falso.sessao())
        jf = {"jf:a:b": {**S, "usuario": "Olga"}}
        self.gravar({**s, **jf}, self.T0)
        self.assertEqual(self.gravar({}, self.T0 + 200, ["px:1:"])[1], ["jf:a:b"], "quem não está no servidor cego sai na hora")
        self.gravar(s, self.T0 + 290)
        self.assertEqual(self.c.execute("select inicio from agora where chave like 'px:%'").fetchone()[0], self.T0, "voltou: é a mesma sessão")
        self.gravar({}, self.T0 + 290 + 301, ["px:1:"])
        self.gravar({}, self.T0 + 290 + 310, ["px:1:"])
        self.assertEqual(self.c.execute("select count(*) from agora where chave like 'px:%'").fetchone()[0], 0)

    def test_historico_do_plex_e_gravado_aqui_e_fecha_onde_parou(self):
        s = self.ler(falso.sessao(quem="Olga"))
        for t in range(0, 601, 60):
            self.gravar(s, self.T0 + t)
        for t in (610, 1000):
            self.gravar({}, self.T0 + t)
        l = [tuple(r) for r in self.c.execute("select inicio, fim, minutos, servico, usuario, obra, origem, cidade from sessoes where servico='Plex'")]
        self.assertEqual(l, [(self.T0, self.T0 + 600, 10, "Plex", "Olga", "O Castelo Animado (2004)", "coletor", "Natal, BR")])

    def test_aparelho_que_caiu_nao_conta_o_tempo_parado(self):
        """O Plex de verdade deixa quem caiu "tocando" no mesmo segundo por até 3 min."""
        chave, s = next(iter(self.ler(falso.sessao(quem="Olga")).items()))
        jf = {**s, "servico": "Jellyfin"}
        for pausado, minutos in ((False, 10), (True, 13)):
            with self.c:
                self.c.execute("delete from sessoes")
                dados.gravar_meta(self.c, "corte", self.T0 - 1)
            for t in range(0, 781, 60):
                x = {"pos": 60 + min(t, 600), "pausado": pausado and t > 600}
                self.gravar({chave: {**s, **x}, "jf:a:b": {**jf, **x}}, self.T0 + t)
            for t in (790, 1200):
                self.gravar({}, self.T0 + t)
            l = {r["servico"]: r["minutos"] for r in self.c.execute("select servico, minutos from sessoes")}
            self.assertEqual(l, {"Plex": minutos, "Jellyfin": 13}, "pausa continua contando, e o Jellyfin não muda")

    def test_tela_agora_mostra_capa_fundo_e_servidor_calado(self):
        self.gravar(self.ler(falso.sessao(quem="Olga")), int(time.time()))
        with self.c:
            dados.gravar_meta(self.c, "cegas", json.dumps([{"nome": "Casa do João", "desde": 1}]))
        d = coletor.ao_vivo(self.c)
        self.assertEqual((d["gente"][0]["capa"], d["gente"][0]["fundo"], d["cegas"][0]["nome"]), ("p1-501", "p1-501", "Casa do João"))
        self.assertNotIn("203.0.113.9", json.dumps(d) + "".join(r[0] for r in self.c.execute("select dados from agora")), "IP não é guardado")

    def test_calado_so_depois_de_trinta_segundos(self):
        t = self.p.nasceu
        self.assertIsNone(self.p.calado(t + 10))
        self.assertEqual(self.p.calado(t + 60)["nome"], "Casa do João")
        self.p.atualizar()
        self.assertTrue(self.p.recente())
        self.assertIsNone(self.p.calado())

    def test_a_tela_separa_chave_ruim_de_servidor_fora_do_ar(self):
        def volta(quebra=None):
            self.px.quebra, parar = quebra, threading.Event()
            self.p.vigiar(parar, lambda: 0, lambda *_: parar.set()) if quebra else self.p.atualizar()
            return self.p.calado(time.time() + 60).get("chave")
        self.assertEqual([volta(401), volta(500), volta(403)], [True, None, True])
        os.chmod(self.segredo, 0o644)
        parar = threading.Event()
        self.p.vigiar(parar, lambda: 0, lambda *_: parar.set())
        self.assertTrue(self.p.calado(time.time() + 60)["chave"], "arquivo aberto para outras contas também é problema de chave")

    def test_laco_inteiro_com_o_plex_caindo_e_voltando(self):
        self.ler(falso.sessao(quem="Olga"))
        pulso, parar, erros = coletor.Pulso(), threading.Event(), []
        for alvo, nome, troca in ((coletor, "erro", lambda onde, e: erros.append((onde, type(e).__name__))), (vigia, "VALE", 1),
                                  (coletor, "RITMO", 1), (conf, "STREMIO", False), (fontes.Fontes, "jellyfin", lambda _: {})):
            antigo = vars(alvo)[nome]
            setattr(alvo, nome, troca)
            self.addCleanup(setattr, alvo, nome, antigo)

        def ate(cond, diz):
            fim = time.time() + 15
            while not cond():
                self.assertLess(time.time(), fim, diz)
                time.sleep(.1)
        meta = lambda k, x="": dados.meta(self.c, k, x)  # noqa: E731
        linha = threading.Thread(target=coletor.rodar, args=(self.db, pulso, parar))
        linha.start()
        try:
            ate(lambda: self.c.execute("select 1 from agora where chave='px:1:s1:501'").fetchone(), "o coletor não leu o Plex")
            self.px.quebra = 500
            ate(lambda: "Casa do João" in meta("cegas"), "a queda não apareceu")
            self.assertIsNone(self.c.execute("select saiu from agora").fetchone()[0], "a pessoa segue na tela durante a queda")
            self.px.quebra = None
            ate(lambda: meta("cegas") == "[]", "a volta não apareceu")
        finally:
            parar.set()
            pulso.acorda.set()
            linha.join(10)
        self.assertEqual({e for e in erros if e[0].startswith("plex")}, {("plex 1", "Recusou")})
        self.assertEqual(sum(e[0] == "plex 1" for e in erros), 1, "um registro por queda, não um por leitura")
        self.assertGreater(int(meta("lido:px:1:", 0)), 0)

    def test_contas_somam_e_falha_nao_tira_ninguem(self):
        with self.c:
            self.c.execute("delete from contas")
        quem = lambda: {r[0] for r in self.c.execute("select pessoa from contas")}  # noqa: E731
        coletor.atualizar_contas(self.c, lambda _: [{"Name": "Davi"}])
        self.assertEqual(quem(), {"davi", "conta-teste", "olga"})
        self.px.quebra = 500
        coletor.atualizar_contas(self.c, lambda _: [{"Name": "Bento"}])
        self.assertEqual(quem(), {"davi", "bento", "conta-teste", "olga"})
        self.px.quebra, self.px.contas = None, ["Olga"]
        coletor.atualizar_contas(self.c, lambda _: [{"Name": "Bento"}])
        self.assertEqual(quem(), {"bento", "olga"})

    def test_imagem_sai_pelo_painel_e_so_imagem_de_verdade(self):
        self.assertEqual(servidor.Pedido.pedir_imagem("capa", "p1-501", 300), (200, "image/jpeg", falso.JPEG))
        self.assertIn("width=300&height=450", self.px.pedidos[-1][1])
        servidor.Pedido.pedir_imagem("fundo", "p1-501", 1600)
        self.assertIn("url=%2Flibrary%2Fmetadata%2F501%2Fart%2F1700000000&width=1600&height=900", self.px.pedidos[-1][1])
        for ruim in ("p1-999", "p2-501"):
            self.assertEqual(servidor.Pedido.pedir_imagem("capa", ruim, 300)[0], 404)
        self.px.fichas["501"]["thumb"], self.p.fichas = "http://outro.exemplo/x.jpg", {}
        self.assertEqual(servidor.Pedido.pedir_imagem("capa", "p1-501", 300)[0], 404, "endereço de fora não é buscado")
        self.px.quebra = 500
        self.p.fichas = {}
        self.assertEqual(servidor.Pedido.pedir_imagem("capa", "p1-501", 300)[0], 404)


class PlexBiblioteca(ComPlex):
    def setUp(self):
        super().setUp()
        f = falso.ficha
        self.px.biblioteca = {"1": ("movie", [f(501), f(502, title="Nunca Aberto", year=2019, addedAt=1_790_000_000), f(503, title="Pela Metade", year=2001, viewOffset="60000"),
                                              f(504, title="Trocou de Número", year=2004), f(505, title="Sem Ano", year=None, thumb=None, art=None)]),
                              "2": ("show", [f(601, type="show", title="Frieren"), f(602, type="show", title="Parada", year=2022), f(603, type="show", title="Da Dona", viewedLeafCount=3)]),
                              "3": ("artist", [f(701, type="artist", title="Banda")])}
        self.px.historico = [falso.visto(501, "O Castelo Animado"), falso.visto(99, "Trocou de Número"), falso.visto(98, "Parada", originallyAvailableAt=None),
                             falso.visto(97, "Episódio 1", type="episode", grandparentKey="/library/metadata/601", grandparentTitle="Frieren")]
        self.addCleanup(setattr, conf, "JELLYFIN", conf.JELLYFIN)
        self.addCleanup(setattr, coletor, "erro", coletor.erro)
        self.erros = []
        coletor.erro = lambda onde, e: self.erros.append(onde)
        with self.c:
            self.c.execute("delete from obras")

    def obras(self):
        return {r["nome"]: (r["item"], r["visto"]) for r in self.c.execute("select nome, item, visto from obras")}

    @staticmethod
    def jellyfin(*nomes, vistos=()):
        """O Jellyfin de mentira: `nomes` são filmes, `vistos` os que a Olga terminou."""
        ids = {n: f"{i:032x}" for i, n in enumerate(nomes, 1)}

        def pedir(p):
            if p == "/Users":
                return [{"Id": "u1", "Name": "Olga"}]
            if "Filters=IsPlayed" in p:
                return {"Items": [{"Id": ids[n]} for n in vistos]}
            return {"Items": [] if "Filters" in p else [{"Id": ids[n], "Name": n, "Type": "Movie"} for n in nomes]}
        return pedir

    def test_quem_ja_viu_vale_por_numero_por_nome_e_pela_conta_dona(self):
        r = {l[0]: l for l in self.p.biblioteca()}
        self.assertEqual({n: l[7] for n, l in r.items()}, {
            "O Castelo Animado (2004)": 1, "Nunca Aberto (2019)": 0, "Pela Metade (2001)": 1, "Trocou de Número (2004)": 1, "Sem Ano": 0,
            "Frieren": 1, "Parada": 0, "Da Dona": 1}, "filme chamado Parada no histórico não marca a série de mesmo nome; música fica de fora")
        self.assertEqual(r["Nunca Aberto (2019)"][1:7], ("p1-502", 2019, "Movie", 1, 1, 1_790_000_000))
        self.assertEqual(r["Sem Ano"][1:7], ("p1-505", None, "Movie", 0, 0, None))

    def test_lista_grande_vem_em_paginas(self):
        self.px.biblioteca = {"1": ("movie", [falso.ficha(1000 + n, title=f"Filme {n}") for n in range(1203)])}
        self.assertEqual(len({l[1] for l in self.p.biblioteca()}), 1203)
        self.assertEqual(sum("/library/sections/1/all" in p for _, p in self.px.pedidos), 3)

    def test_historico_do_painel_ganha_capa_e_nunca_vistos_enche(self):
        conf.JELLYFIN = False
        self.assertEqual(coletor.atualizar_obras(self.c, None), {})
        self.assertEqual(dados.capas(self.c)["Frieren"]["item"], "p1-601")
        nunca = json.dumps(dados.nunca_vistos(self.c), ensure_ascii=False)
        self.assertIn("p1-502", nunca)
        self.assertNotIn("p1-501", nunca)

    def test_junta_com_o_jellyfin_sem_repetir_a_obra(self):
        conf.JELLYFIN = True
        self.px.biblioteca["1"][1].append(falso.ficha(506, title="Só Visto Lá", year=None, viewCount=1))
        coletor.atualizar_obras(self.c, self.jellyfin("Só Visto Lá", "Sem Ano", "Do Jellyfin", vistos=["Sem Ano"]))
        o = self.obras()
        self.assertEqual((o["Só Visto Lá"], o["Sem Ano"]), ((f"{1:032x}", 1), (f"{2:032x}", 1)), "fica a ficha do Jellyfin; vista em um, vista nos dois")
        self.assertEqual((len(o), o["Nunca Aberto (2019)"]), (10, ("p1-502", 0)))

    def test_servidor_fora_do_ar_fica_com_a_copia_e_so_ele_e_pedido_de_novo(self):
        conf.JELLYFIN = True
        self.px.biblioteca["1"][1].append(falso.ficha(506, title="Só Visto Lá", year=None, viewCount=1))
        jf = self.jellyfin("Só Visto Lá")
        coletor.atualizar_obras(self.c, jf)
        antes = self.obras()
        self.px.quebra = 503
        self.assertEqual(coletor.atualizar_obras(self.c, jf), {"p1": self.p})
        self.assertEqual((self.obras(), self.erros), (antes, ["biblioteca do plex 1"]))
        self.px.quebra = None
        self.px.biblioteca["2"][1].append(falso.ficha(604, type="show", title="Chegou Agora"))
        self.assertEqual(coletor.atualizar_obras(self.c, None, {"p1": self.p}), {})
        self.assertEqual(self.obras(), {**antes, "Chegou Agora": ("p1-604", 0)}, "a parte do Jellyfin não é pedida nem perdida")

    def test_biblioteca_vazia_de_repente_nao_apaga(self):
        conf.JELLYFIN = False
        coletor.atualizar_obras(self.c, None)
        antes = self.obras()
        self.px.biblioteca = {}
        coletor.atualizar_obras(self.c, None)
        self.assertEqual((len(antes), self.obras()), (8, antes))

    def test_servidor_que_saiu_da_configuracao_leva_as_obras_dele(self):
        conf.JELLYFIN = True
        coletor.atualizar_obras(self.c, self.jellyfin("Do Jellyfin"))
        self.assertEqual(len(self.obras()), 9)
        plex.SERVIDORES.clear()
        self.assertNotEqual(dados.meta(self.c, "vistos_de"), coletor.origem())
        coletor.atualizar_obras(self.c, self.jellyfin("Do Jellyfin"))
        self.assertEqual(list(self.obras()), ["Do Jellyfin"])


class SoPlex(ComPlex):
    """Quem não tem Jellyfin: nada pode chamar por ele."""
    def setUp(self):
        super().setUp()
        for nome, valor in (("JELLYFIN", False), ("STREMIO", False), ("SERVIDOR", "Plex")):
            self.addCleanup(setattr, conf, nome, getattr(conf, nome))
            setattr(conf, nome, valor)

    def test_liga_sem_nada_do_jellyfin_na_maquina(self):
        """Num processo à parte, só com o que vem no pacote: sem chave, sem emenda da casa e sem pasta pronta."""
        casa = f"{self.t.name}/casa/assistindo"
        shutil.copytree(os.path.dirname(os.path.realpath(coletor.__file__)), casa, ignore=shutil.ignore_patterns("__pycache__", "testes", "*.db*", "da_casa.py"))
        with open(os.environ["PAINEL_CONFIG"]) as f:
            d = json.load(f)
        with open(f"{casa}/config.json", "w") as f:
            json.dump({**d, "jellyfin": False}, f)
        r = subprocess.run([sys.executable, "-B", "-c", "import servidor, coletor, fontes, sys; print(coletor.conf.DA_CASA, coletor.conf.SERVIDOR)\n"
                            "try: fontes.pedir('/Users')\nexcept RuntimeError as e: print(e)"], cwd=casa, capture_output=True, text=True, timeout=30,
                           env={**os.environ, "HOME": f"{self.t.name}/casa", "PAINEL_CONFIG": f"{casa}/config.json"})
        self.assertEqual((r.stdout.split("\n")[:2], r.returncode), (["None Plex", "jellyfin desligado na configuração"], 0), r.stderr[-600:])

    def test_contas_vem_so_do_plex_e_vazio_nao_apaga(self):
        with self.c:
            self.c.execute("delete from contas")
        quem = lambda: {r[0] for r in self.c.execute("select pessoa from contas")}  # noqa: E731
        coletor.atualizar_contas(self.c, None)
        self.assertEqual(quem(), {"conta-teste", "olga"})
        self.px.quebra = 500
        coletor.atualizar_contas(self.c, None)
        self.assertEqual(quem(), {"conta-teste", "olga"})

    def test_imagem_do_jellyfin_nao_e_pedida(self):
        self.assertEqual(servidor.Pedido.pedir_imagem("capa", "0" * 32, 300)[0], 404)
        self.assertEqual(servidor.Pedido.pedir_imagem("capa", "p1-501", 300)[0], 200)

    def test_laco_grava_a_pessoa_a_biblioteca_e_as_contas(self):
        class Le:
            def jellyfin(self):
                raise AssertionError("não há Jellyfin para ler")

            def nuvio(self):
                return {}
        self.px.tocando = [falso.sessao(quem="Olga")]
        self.px.biblioteca = {"1": ("movie", [falso.ficha(501), falso.ficha(502, title="Nunca Aberto")])}
        with self.c:
            self.c.execute("delete from obras")
        pulso, parar, erros = coletor.Pulso(), threading.Event(), []
        for alvo, nome, troca in ((fontes, "Fontes", Le), (coletor, "erro", lambda onde, e: erros.append((onde, str(e)))), (coletor, "inicios_de_fora", dict)):
            self.addCleanup(setattr, alvo, nome, getattr(alvo, nome))
            setattr(alvo, nome, troca)
        fio = threading.Thread(target=coletor.rodar, args=(self.db, pulso, parar), daemon=True)
        fio.start()
        prazo = time.time() + 20
        while time.time() < prazo and not (coletor.ao_vivo(self.c)["gente"] and dados.meta(self.c, "vistos_de")):
            time.sleep(.1)
        parar.set()
        pulso.acorda.set()
        fio.join(10)
        d = coletor.ao_vivo(self.c)
        self.assertEqual((erros, [(g["quem"], g["capa"]) for g in d["gente"]], d["vivo"], d["cegas"]), ([], [("Olga", "p1-501")], True, []))
        self.assertEqual(self.c.execute("select count(*) from obras").fetchone()[0], 2)
        self.assertEqual(json.loads(self.pedir("/api/servidor", **{"X-Chave": "segredo-de-teste"})[1])["programa"], "Plex")


class CargaPlex(Base):
    proc = Carga.proc

    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, conf, "SERVIDOR", conf.SERVIDOR)
        conf.SERVIDOR = "Plex"

    def test_mede_o_plex_e_a_conversao_dele(self):
        hz = os.sysconf("SC_CLK_TCK")
        m = carga.Carga(self.proc(0, (0,), "Plex Media Serv", "Plex Transcoder"))
        m.ler(lambda: 100)
        self.proc(hz * 10, (hz * 40,), "Plex Media Serv", "Plex Transcoder")
        r = m.ler(lambda: 110)
        self.assertEqual((r["programa"], r["ligado"], r["processos"], r["nucleosConversao"]), ("Plex", True, 1, 4.0))

    def test_plex_em_outra_maquina_fica_sem_medida_e_a_banda_continua(self):
        r = carga.Carga(self.proc(0)).ler()
        self.assertEqual((r["programa"], r["ligado"]), ("Plex", None))
        with self.c:
            carga.guardar(self.c, r, 8_000_000, 1, 86400)
        [cheia] = [x for x in carga.serie(self.c, 86400 + 3600, horas=2) if x.get("banda") is not None]
        self.assertEqual((cheia["nucleos"], cheia["banda"]), (None, 8_000_000))


class PlexAvisos(ComPlex):
    T0 = 1_800_000_000

    def setUp(self):
        super().setUp()
        self.hora, self.antes, self.lido = self.T0, None, 0
        self.s = self.ler(falso.sessao(quem="Olga"))

    def passar(self, seg, atuais, cego=False, passo=10):
        for _ in range(seg // passo):
            self.hora += passo
            coletor.aplicar(self.c, {} if cego else atuais, lambda ip: None, self.hora, cegos=["px:1:"] if cego else [])
            avisos.olhar(self.c, self.hora, self.antes, {} if cego else {"px:1:": self.lido}, ["Plex"] if cego else [])
            self.antes = self.hora
            self.lido = self.lido if cego else self.hora

    def avisados(self):
        return [r[0].split("|")[0] for r in self.c.execute("select chave from avisos order by id")]

    def test_comeco_avisa_e_queda_longa_nao_inventa_outro(self):
        self.passar(60, {})
        self.passar(300, self.s)
        self.assertEqual(self.avisados(), ["comecou"])
        self.passar(3600, {}, cego=True)
        self.passar(600, self.s)
        self.assertEqual(self.avisados(), ["comecou"], "voltou a responder com a mesma pessoa na tela")

    def test_terminou_nao_sai_com_o_servidor_calado(self):
        with self.c:
            dados.gravar_meta(self.c, "avisos", json.dumps({"tipos": {"terminou": True}}))
        self.passar(60, {})
        self.passar(300, self.s)
        self.passar(3600, {}, cego=True)
        self.assertEqual(self.avisados(), ["comecou"])

    def test_terminou_sai_com_o_servidor_respondendo(self):
        with self.c:
            dados.gravar_meta(self.c, "avisos", json.dumps({"tipos": {"terminou": True}}))
        self.passar(60, {})
        self.passar(300, self.s)
        self.passar(3600, {})
        self.assertEqual(self.avisados(), ["comecou", "terminou"])


class PlexAcoes(ComPlex):
    def setUp(self):
        super().setUp()
        self.px.tocando = [falso.sessao(1), falso.sessao(2, "Olga")]

    def fazer(self, tipo="encerrar", so_teste=False, **k):
        return acoes.fazer(tipo, {"id": "px:1:s1:501", "quem": "conta-teste", **k}, so_teste, self.proibido, self.proibido, lambda _: None)

    def proibido(self, *_):
        raise AssertionError("ação do Plex não pode chegar ao Jellyfin")

    def test_encerra_a_sessao_certa_com_o_motivo(self):
        self.assertEqual(self.fazer(texto="Manutenção às 22h"), (200, {"ok": True, "parou": True}))
        self.assertEqual(self.px.mortos, [{"sessionId": "s1", "reason": "Manutenção às 22h"}])
        self.assertEqual([x["User"]["title"] for x in self.px.tocando], ["Olga"])

    def test_diz_quando_nao_parou(self):
        self.px.obedece = False
        self.assertEqual(self.fazer(), (200, {"ok": True, "parou": False}))

    def test_nunca_atinge_outra_pessoa_nem_outra_obra(self):
        for k in ({"quem": "Olga"}, {"quem": None}, {"id": "px:1:s2:501"}, {"id": "px:1:s1:502"}, {"id": "px:1:s1"}):
            self.assertEqual(self.fazer(**k)[0], 409, k)
        self.assertEqual(self.fazer(id="px:2:s1:501")[0], 409, "servidor que não está na configuração")
        self.assertEqual(self.fazer(so_teste=True, id="px:1:s2:501", quem="Olga")[0], 403)
        self.assertEqual(self.px.mortos, [])

    def test_sem_plex_pass_diz_o_motivo(self):
        self.px.passe = False
        codigo, r = self.fazer()
        self.assertEqual(codigo, 409)
        self.assertIn("Plex Pass", r["erro"])

    def test_mensagem_solta_nao_existe_no_plex(self):
        self.assertEqual(self.fazer("mensagem", texto="oi")[0], 409)
        self.assertEqual(self.px.mortos, [])


class Aparelho(Api):
    """Um autenticador de mentira assina como o celular assinaria."""

    def setUp(self):
        super().setUp()
        self.k, self.cid, self.conta = ec.generate_private_key(ec.SECP256R1()), os.urandom(16), 0

    def cliente(self, tipo, desafio, origem=None):
        return json.dumps({"type": tipo, "challenge": desafio, "origin": origem or conf.ORIGEM}).encode()

    def ad(self, flags):
        self.conta += 1
        return hashlib.sha256(conf.HOST.encode()).digest() + bytes([flags]) + self.conta.to_bytes(4, "big")

    def cadastro(self, convite, desafio=None):
        s, o = self.postar("/api/cadastro/opcoes", {"convite": convite})
        if s != 200 and not desafio:
            return s, o
        pub = self.k.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        ad = self.ad(0x45) + bytes(16) + len(self.cid).to_bytes(2, "big") + self.cid
        return self.postar("/api/cadastro", {"convite": convite, "id": entrada.b64u(self.cid), "alg": -7, "publicKey": entrada.b64u(pub),
                                             "clientDataJSON": entrada.b64u(self.cliente("webauthn.create", desafio or o["challenge"])),
                                             "authenticatorData": entrada.b64u(ad), "aparelho": "Celular"})

    def assina(self, flags=0x05, origem=None):
        cru = self.cliente("webauthn.get", self.postar("/api/entrar/opcoes")[1]["challenge"], origem)
        ad = self.ad(flags)
        return {"id": entrada.b64u(self.cid), "clientDataJSON": entrada.b64u(cru), "authenticatorData": entrada.b64u(ad),
                "signature": entrada.b64u(self.k.sign(ad + hashlib.sha256(cru).digest(), ec.ECDSA(hashes.SHA256())))}

    def convite(self):
        return entrada.convite().split("#convite=")[1]


class Entrada(Aparelho):
    def test_convite_vale_uma_vez_e_entrada_completa(self):
        convite = self.convite()
        self.assertEqual(self.cadastro("inventado")[0], 403)
        self.assertEqual(self.cadastro(convite)[0], 200)
        cookie = self.biscoito
        self.assertEqual(self.pedir("/api/agora", Cookie=cookie)[0], 200)
        self.assertEqual(self.cadastro(convite)[0], 403)
        self.assertEqual(self.postar("/api/sair", Cookie=cookie)[0], 200)
        self.assertEqual(self.pedir("/api/agora", Cookie=cookie)[0], 401)
        a = self.assina()
        self.assertEqual(self.postar("/api/entrar", a)[0], 200)
        cookie = self.biscoito
        self.assertEqual(self.pedir("/api/agora", Cookie=cookie)[0], 200)
        self.assertEqual(self.postar("/api/entrar", a)[0], 401, "a mesma assinatura não entra duas vezes")
        self.assertEqual(self.postar("/api/remover", {"id": entrada.b64u(self.cid)}, Cookie=cookie)[0], 409, "a última passkey não sai")
        guardado = open(entrada.ARQ).read()
        self.assertNotIn("127.0.0.1", guardado)
        self.assertNotIn(cookie.split("=")[1], guardado)
        self.assertEqual(os.stat(entrada.ARQ).st_mode & 0o777, 0o600)

    def test_assinatura_ruim_nao_entra(self):
        self.cadastro(self.convite())
        for nome, a in (("outro site", self.assina(origem="https://mau.exemplo")), ("sem confirmar a pessoa", self.assina(flags=0x01)),
                        ("assinatura trocada", {**self.assina(), "signature": self.assina()["signature"]}), ("vazio", {}),
                        ("chave desconhecida", {**self.assina(), "id": "AAAA"})):
            self.assertEqual(self.postar("/api/entrar", a)[0], 401, nome)
        velha = self.assina()
        self.assertEqual(self.postar("/api/entrar", self.assina())[0], 200)
        self.assertEqual(self.postar("/api/entrar", velha)[0], 401, "contador menor que o último: passkey copiada")

    def test_passkey_vinda_do_app_do_android(self):
        """O Android pode pôr a impressão da chave do app no lugar do endereço. Só a do app oficial entra."""
        self.cadastro(self.convite())
        links = json.loads(self.pedir("/.well-known/assetlinks.json")[1])
        self.assertEqual([a["target"]["package_name"] for a in links], ["app.madoakari.painel"])
        self.assertIn("delegate_permission/common.get_login_creds", links[0]["relation"])
        impressao = bytes.fromhex(links[0]["target"]["sha256_cert_fingerprints"][0].replace(":", ""))
        self.assertEqual(len(impressao), 32)
        for nome, origem in (("outro app", bytes(32)), ("quase igual", impressao[:-1] + b"x")):
            self.assertEqual(self.postar("/api/entrar", self.assina(origem="android:apk-key-hash:" + entrada.b64u(origem)))[0], 401, nome)
        self.assertEqual(self.postar("/api/entrar", self.assina(origem="android:apk-key-hash:" + entrada.b64u(impressao)))[0], 200)

    def test_tirar_passkey_fecha_as_sessoes_dela(self):
        self.cadastro(self.convite())
        primeira, velha = self.biscoito, entrada.b64u(self.cid)
        self.k, self.cid = ec.generate_private_key(ec.SECP256R1()), os.urandom(16)
        self.assertEqual(self.cadastro(self.convite())[0], 200)
        segunda = self.biscoito
        self.assertEqual(self.postar("/api/remover", {"id": velha}, Cookie=segunda)[0], 200)
        self.assertEqual((self.pedir("/api/agora", Cookie=primeira)[0], self.pedir("/api/agora", Cookie=segunda)[0]), (401, 200))


class Senha(Aparelho):
    """Usuário e senha: para o computador que não tem a passkey."""
    BOA = {"usuario": "Fulano", "senha": "senha de mentira 1", "aparelho": "Computador"}

    def setUp(self):
        super().setUp()
        self.addCleanup(entrada._FALHAS.clear)
        self.cadastro(self.convite())
        self.dono = self.biscoito
        self.assertEqual(self.mudar(self.BOA)[0], 200)

    def mudar(self, corpo, cookie=None):
        return self.postar("/api/senha", corpo, Cookie=cookie or self.dono)

    def tenta(self, ip="203.0.113.7", **k):
        r = self.postar("/api/entrar/senha", {**self.BOA, **k}, **{"X-Real-IP": ip})
        return r[0], r[1].get("erro", "")

    def test_entra_com_a_certa_e_so_com_ela(self):
        for k in ({"senha": "outra senha 123"}, {"usuario": "Sicrano"}, {"senha": self.BOA["senha"].upper()}):
            self.assertEqual(self.tenta(**k), (401, "Usuário ou senha não conferem."), k)
            self.assertEqual(self.biscoito, "")
        self.assertEqual(self.tenta(usuario="")[0], 400)
        self.assertEqual(self.tenta(usuario=" fulano ")[0], 200, "maiúscula e espaço no usuário não atrapalham")
        self.assertEqual(self.pedir("/api/agora", Cookie=self.biscoito)[0], 200)
        d = json.loads(self.pedir("/api/conta", Cookie=self.dono)[1])
        self.assertEqual((d["senha"]["nome"], sorted(d["senha"]), [s["senha"] for s in d["sessoes"]].count(True)), ("Fulano", ["criada", "nome", "usada"], 1))
        with open(entrada.ARQ) as f:
            guardado = f.read()
        for x in (self.BOA["senha"], "203.0.113.7"):
            self.assertNotIn(x, guardado)

    def test_sem_senha_cadastrada_ninguem_entra(self):
        self.assertEqual(self.mudar({"tirar": True})[0], 200)
        self.assertEqual(self.tenta()[0], 409)
        self.assertEqual(self.mudar({"tirar": True})[0], 404)

    def test_cinco_erros_travam_so_aquela_rede(self):
        for _ in range(5):
            self.assertEqual(self.tenta(senha="errada errada")[0], 401)
        self.assertEqual(self.tenta()[0], 429, "nem a certa entra durante a espera")
        self.assertEqual(self.tenta("198.51.100.9")[0], 200)
        self.assertEqual(self.postar("/api/entrar", self.assina())[0], 200, "a passkey não trava junto")
        for n in range(5):
            self.assertEqual(self.tenta(f"2001:db8:1:2::{n}", senha="errada errada")[0], 401)
        self.assertEqual((self.tenta("2001:db8:1:2::99")[0], self.tenta("2001:db8:1:3::1")[0]), (429, 200), "IPv6 conta por casa")

    def test_teto_geral_segura_quem_troca_de_rede(self):
        velho, entrada.TETO = entrada.TETO, 4
        self.addCleanup(setattr, entrada, "TETO", velho)
        for n in range(4):
            self.assertEqual(self.tenta(f"203.0.113.{n}", senha="errada errada")[0], 401)
        self.assertEqual(self.tenta("203.0.113.200")[0], 429)

    def test_trocar_ou_tirar_fecha_quem_entrou_com_a_senha(self):
        for corpo in ({"usuario": "Fulano", "senha": "senha de mentira 2"}, {"tirar": True}):
            self.mudar(self.BOA)
            self.assertEqual(self.tenta()[0], 200)
            fora = self.biscoito
            self.assertEqual(self.mudar(corpo)[0], 200)
            self.assertEqual((self.pedir("/api/agora", Cookie=fora)[0], self.pedir("/api/agora", Cookie=self.dono)[0]), (401, 200), corpo)
            self.assertIn(self.tenta()[0], (401, 409), "a antiga não vale mais")

    def test_recusas_ao_criar(self):
        for corpo in ({"usuario": "Fulano", "senha": "curta"}, {"usuario": "", "senha": "senha de mentira"}, {"usuario": "a" * 61, "senha": "senha de mentira"},
                      {"usuario": "fulanofulano", "senha": "FulanoFulano"}, {}):
            self.assertEqual(self.mudar(corpo)[0], 400, corpo)
        self.assertEqual(self.tenta()[0], 200, "recusa não estraga a que valia")
        self.assertEqual(self.postar("/api/senha", self.BOA)[0], 401, "criar senha é só de quem está dentro")


class Entrega(Api):
    """Peso e memória dos arquivos: o que faz o painel abrir rápido."""
    H = {"X-Chave": "segredo-de-teste"}

    def pega(self, caminho, **h):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=10)
        c.request("GET", caminho, None, {**self.H, **h})
        r = c.getresponse()
        d = r.read()
        c.close()
        return r.status, r.headers, d

    def test_nome_e_versao_trocados_em_todas_as_telas(self):
        pasta = f"{servidor.AQUI}/telas"
        for f in sorted(os.listdir(pasta)):
            if os.path.isfile(f"{pasta}/{f}"):
                s, _, d = self.pega("/" + f)
                self.assertEqual((s, d.count(b"{{")), (200, 0), f)

    def test_arquivo_com_versao_fica_um_ano_e_o_resto_pergunta(self):
        s, h, _ = self.pega(f"/comum.js?v={servidor.versao()}")
        self.assertEqual((s, "immutable" in h["Cache-Control"]), (200, True))
        s, h, _ = self.pega("/comum.js?v=velha")
        self.assertEqual((s, h["Cache-Control"]), (200, "no-cache"))
        s, h2, d = self.pega("/comum.js", **{"If-None-Match": h["ETag"]})
        self.assertEqual((s, d, h2["ETag"]), (304, b"", h["ETag"]))
        self.assertEqual(self.pega("/api/dia", **{"If-None-Match": h["ETag"]})[1]["Cache-Control"], "no-store", "dado de pessoa não fica no aparelho")

    def test_texto_grande_vai_comprimido(self):
        _, h, cru = self.pega("/estilo.css")
        self.assertIsNone(h["Content-Encoding"])
        _, h, menor = self.pega("/estilo.css", **{"Accept-Encoding": "gzip, br"})
        self.assertEqual((h["Content-Encoding"], gzip.decompress(menor)), ("gzip", cru))
        self.assertLess(len(menor), len(cru) / 2)

    def test_varios_pedidos_na_mesma_ligacao(self):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=10)
        self.addCleanup(c.close)
        for caminho, codigo in (("/api/dia", 200), ("/comum.js", 200), ("/nao-existe", 404), ("/api/moradores", 200)):
            c.request("GET", caminho, None, self.H)
            r = c.getresponse()
            r.read()
            self.assertEqual((r.status, r.will_close), (codigo, False), caminho)


if __name__ == "__main__":
    unittest.main()
