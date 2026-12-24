"""Vários servidores no mesmo painel: dois Jellyfin, um Emby e um Plex, todos de mentira."""
import http.client
import json
import os
import threading
import time
import unittest
from urllib.parse import urlencode

from test_assistindo import Api, Base      # também põe a pasta do programa no caminho

import acoes
import coletor
import conf
import dados
import fontes
import jelly
import jelly_falso as falso
import plex
import plex_falso
import rede
import vigia

H = {"X-Chave": "segredo-de-teste"}


class Varios(Api):
    """O primeiro Jellyfin, um segundo ("Praia") e um Emby. O Plex entra só no teste que precisa dele."""
    def setUp(self):
        super().setUp()
        self.a, self.b, self.e = falso.Falso(), falso.Falso(contas=["Dono", "Olga"]), falso.Falso(emby=True, contas=["casa", "conta-teste"])
        for x in (self.a, self.b, self.e):
            self.addCleanup(x.fechar)
        self.segredo = f"{self.t.name}/chave"
        with open(self.segredo, "w") as f:
            f.write(falso.CHAVE + "\n")
        os.chmod(self.segredo, 0o600)
        self.trocar(conf, JELLYFIN=True, JELLYFIN_SEGREDO=self.segredo, STREMIO=False)
        self.ligar([{"endereco": self.a.endereco}, {"nome": "Praia", "endereco": self.b.endereco, "segredo": self.segredo}],
                   [{"nome": "Sítio", "endereco": self.e.endereco, "segredo": self.segredo}])

    def ligar(self, jellyfins, embys):
        um, outros = jelly.abrir(jellyfins, embys)
        self.trocar(jelly, PRINCIPAL=um, SERVIDORES=outros)

    def ler(self):
        for p in rede.todos().values():
            p.atualizar()
        return {k: s for p in rede.todos().values() for k, s in p.leitura[1].items()}

    def laco(self, ate, prazo=20, **trocas):
        """O coletor de verdade, até `ate(ao_vivo)` valer."""
        erros = []
        self.trocar(coletor, erro=lambda onde, e: erros.append((onde, str(e))), inicios_de_fora=dict, RITMO=1, **trocas)
        pulso, parar = coletor.Pulso(), threading.Event()
        fio = threading.Thread(target=coletor.rodar, args=(self.db, pulso, parar), daemon=True)
        fio.start()
        fim = time.time() + prazo
        while time.time() < fim and not ate(coletor.ao_vivo(self.c)):
            time.sleep(.1)
        parar.set()
        pulso.acorda.set()
        fio.join(10)
        return coletor.ao_vivo(self.c), erros


class Marcas(unittest.TestCase):
    def test_de_quem_e_cada_chave(self):
        for chave, quer in (("jf:" + "a" * 32 + ":" + "b" * 32, ""), ("st:x", ""), ("a" * 32, ""), ("e" * 32, ""), ("jf2:s:i", "j2"), ("em1:s:9", "e1"), ("px:3:s:9", "p3"),
                            ("j2-" + "a" * 32, "j2"), ("e1-9", "e1"), ("p1-501", "p1"), (None, ""), (7, ""), ("", "")):
            self.assertEqual(vigia.marca(chave), quer, chave)

    def test_nomes_no_historico(self):
        x = lambda *nomes: [p.servico for p in vigia.batizar([vigia.Vigia(n, nome, "http://x") for n, nome in enumerate(nomes, 1)])]  # noqa: E731
        self.assertEqual(x("Casa do João"), ["Plex"])      # o primeiro guarda o nome do tipo: é o que o histórico antigo já tem
        self.assertEqual(x("Casa", "Praia", "Plex da Lia", "Praia"), ["Plex", "Plex Praia", "Plex da Lia", "Plex 4"])


class Leitura(Varios):
    def test_cada_um_com_a_sua_marca_e_o_seu_nome(self):
        self.a.tocando, self.b.tocando, self.e.tocando = [self.a.sessao()], [self.b.sessao("Olga")], [self.e.sessao()]
        r = self.ler()
        s, h = f"{1:032x}", f"{9:032x}"
        self.assertEqual({k: (x["servico"], x["usuario"], x["capa"]) for k, x in r.items()}, {
            f"jf:{s}:{h}": ("Jellyfin", "conta-teste", h), f"jf2:{s}:{h}": ("Jellyfin Praia", "Olga", f"j2-{h}"), f"em1:{s}:9": ("Emby", "conta-teste", "e1-9")})
        self.assertEqual(rede.lista(), [{"servico": "Jellyfin", "nome": "Jellyfin", "tipo": "Jellyfin"}, {"servico": "Jellyfin Praia", "nome": "Praia", "tipo": "Jellyfin"},
                                        {"servico": "Emby", "nome": "Sítio", "tipo": "Emby"}])

    def test_emby_traz_o_mesmo_que_o_jellyfin(self):
        self.a.tocando, self.e.tocando = [self.a.sessao(converte=True)], [self.e.sessao(converte=True)]
        jf, _, em = (list(p.sessoes().values()) for p in rede.todos().values())
        jf, em = jf[0], em[0]
        for campo in ("titulo", "modo", "pct", "pos", "dur", "qualidade", "banda", "aceita", "ip", "pausado", "arquivo"):
            self.assertEqual(em[campo], jf[campo], campo)
        self.assertEqual((em["qualidade"], em["modo"], em["conversao"]["motivos"], em["conversao"]["placa"], jf["conversao"]["placa"]),
                         ("4K HEVC HDR10", "convertendo vídeo", ["o app não abre vídeo em HEVC"], "NVENC", "nvenc"))

    def test_cores_que_o_emby_informa(self):
        for vem, quer in (("Hdr10", "HDR10"), ("HyperLogGamma", "HLG"), ("DolbyVision", "Dolby Vision"), ("None", None), (None, None)):
            f = {"MediaStreams": [{"Type": "Video", "Codec": "hevc", "VideoRangeType": None, "ExtendedVideoType": vem}]}
            self.assertEqual(fontes.descrever(f)["video"]["hdr"], quer, vem)
        self.assertIsNone(fontes.conversao({"VideoEncoder": "x264", "VideoEncoderIsHardware": False}, {})["placa"])

    def test_segunda_versao_do_filme_no_emby(self):
        """A busca por ID não traz; cada um tem o seu caminho com uma conta junto."""
        self.e.tocando, self.b.tocando = [self.e.sessao()], [self.b.sessao("Olga")]
        self.e.obras, self.b.obras = {}, {}
        r = self.ler()
        self.assertEqual({x["servico"]: x["qualidade"] for x in r.values()}, {"Emby": "4K HEVC HDR10", "Jellyfin Praia": "4K HEVC HDR10"})

    def test_ultimos_abertos_somam_os_servidores_e_um_mudo_nao_atrapalha(self):
        self.a.tocando, self.b.tocando, self.e.tocando = [self.a.sessao()], [self.b.sessao("Olga")], [self.e.sessao()]
        self.trocar(coletor, erro=lambda *_: None)
        self.assertEqual(sorted(x["usuario"] for x in coletor.abertos()), ["Olga", "conta-teste", "conta-teste"])
        self.a.quebra = 500
        self.assertEqual(sorted(x["usuario"] for x in coletor.abertos()), ["Olga", "conta-teste"])

    def test_chave_nao_vai_no_endereco_nem_segue_desvio(self):
        self.ler()
        self.b.quebra = 302
        with self.assertRaises(vigia.Recusou) as x:
            rede.de("jf2:a:b").sessoes()
        self.assertEqual(str(x.exception), "jellyfin respondeu 302")
        self.assertFalse([p for f in (self.a, self.b, self.e) for p in f.pedidos if falso.CHAVE in p[1]])


class Juntos(Varios):
    def test_mesmo_nome_e_mesma_obra_em_dois_servidores_sao_duas_sessoes(self):
        self.a.tocando, self.e.tocando = [self.a.sessao("Olga")], [self.e.sessao("Olga")]
        coletor.aplicar(self.c, self.ler(), lambda ip: None, 1000)
        self.a.tocando = []
        coletor.aplicar(self.c, self.ler(), lambda ip: None, 1010)      # parou num; o do Emby não é a volta dela
        g = {x["servico"]: x["saiu"] for x in map(dict, self.c.execute("select json_extract(dados,'$.servico') servico, saiu from agora"))}
        self.assertEqual({k: bool(v) for k, v in g.items()}, {"Jellyfin": True, "Emby": False})
        self.a.tocando = [self.a.sessao("Olga", n=5)]      # sessão nova no mesmo servidor: é ela que voltou
        coletor.aplicar(self.c, self.ler(), lambda ip: None, 1020)
        self.assertEqual(self.c.execute("select count(*) from agora").fetchone()[0], 2)

    def test_um_mudo_nao_derruba_os_outros_nem_fecha_o_que_tocava(self):
        self.a.tocando, self.b.tocando, self.e.tocando = [self.a.sessao("Olga")], [self.b.sessao("Olga")], [self.e.sessao("casa")]
        d, erros = self.laco(lambda d: len(d["gente"]) == 3)
        self.assertEqual((erros, len(d["gente"]), d["cegas"]), ([], 3, []))
        self.assertEqual([x["servico"] for x in d["servidores"]], ["Jellyfin", "Jellyfin Praia", "Emby"])
        self.a.quebra = 503
        for p in rede.todos().values():
            p.leitura = (0, {})
        self.trocar(vigia, VALE=1)
        d, erros = self.laco(lambda d: d["cegas"])
        self.assertEqual([x["servico"] for x in d["cegas"]], ["Jellyfin"])
        self.assertEqual((len(d["gente"]), erros), (3, [("jellyfin 1", "jellyfin respondeu 503")]))
        self.assertEqual(self.c.execute("select count(*) from agora where saiu is not null").fetchone()[0], 0)

    def test_os_quatro_na_mesma_tela(self):
        px = plex_falso.Falso()
        self.addCleanup(px.fechar)
        plex.SERVIDORES[1] = plex.Plex(1, "Casa do João", px.endereco, self.segredo)
        self.addCleanup(plex.SERVIDORES.clear)
        self.a.tocando, self.b.tocando, self.e.tocando, px.tocando = [self.a.sessao()], [self.b.sessao("Olga")], [self.e.sessao()], [plex_falso.sessao(quem="Olga")]
        self.trocar(dados, CONTAS_TESTE=set())
        self.trocar(fontes, ligar=lambda prazo=60: http.client.HTTPConnection("127.0.0.1", self.a.server_port, timeout=prazo))
        self.laco(lambda d: len(d["gente"]) == 4 and dados.meta(self.c, "vistos_de"))
        d = json.loads(self.pedir("/api/agora", **H)[1])
        self.assertEqual(sorted(x["servico"] for x in d["gente"]), ["Emby", "Jellyfin", "Jellyfin Praia", "Plex"])
        self.assertEqual([(x["servico"], x["nome"]) for x in d["servidores"]],
                         [("Jellyfin", "Jellyfin"), ("Jellyfin Praia", "Praia"), ("Emby", "Sítio"), ("Plex", "Casa do João")])
        for g in d["gente"]:
            self.assertEqual(self.pedir(f"/capa/{g['capa']}", **H)[0], 200, g["capa"])

    def test_um_so_continua_como_sempre(self):
        self.ligar([{"endereco": self.a.endereco}], [])
        self.assertEqual((rede.todos(), rede.lista(), rede.de("jf:a:b")), ({}, [], None))

    def test_so_emby(self):
        self.ligar([], [{"endereco": self.e.endereco, "segredo": self.segredo}])
        self.trocar(conf, JELLYFIN=False)
        self.e.tocando = [self.e.sessao("casa")]
        d, erros = self.laco(lambda d: d["gente"])
        self.assertEqual((erros, [(x["quem"], x["servico"], x["capa"]) for x in d["gente"]], d["servidores"]), ([], [("casa", "Emby", "e1-9")], []))


class Guardados(Varios):
    def test_contas_de_todos_e_um_mudo_nao_apaga(self):
        quem = lambda: {r[0] for r in self.c.execute("select pessoa from contas")}  # noqa: E731
        coletor.atualizar_contas(self.c, jelly.PRINCIPAL.pedir)
        self.assertEqual(quem(), {"analima", "olga", "conta-teste", "dono", "casa"})
        self.b.quebra = 500
        coletor.atualizar_contas(self.c, jelly.PRINCIPAL.pedir)
        self.assertIn("dono", quem())

    def test_biblioteca_junta_os_tres_com_o_ano_do_emby(self):
        self.b.obras[falso.ide(20, False)] = self.b.obra(20, "Só na Praia", 1999)
        self.e.obras["21"] = self.e.obra(21, "Só no Emby", 1988)
        self.assertEqual(coletor.atualizar_obras(self.c, jelly.PRINCIPAL.pedir), {})
        lidas = lambda: {n: (i, a, v) for n, i, a, v in self.c.execute("select nome, item, ano, visto from obras")}  # noqa: E731
        l, h = lidas(), falso.ide
        self.assertEqual(l, {"O Castelo Animado (2004)": (h(9, False), 2004, 1), "Cidade de Papel": (h(11, False), 2020, 1), "Outra Obra (2021)": (h(14, False), 2021, 0),
                             "Só na Praia (1999)": ("j2-" + h(20, False), 1999, 0), "Só no Emby (1988)": ("e1-21", 1988, 0)})
        self.e.quebra = 500      # mudo: a parte dele fica como estava
        self.trocar(coletor, erro=lambda *_: None)
        self.assertEqual(list(coletor.atualizar_obras(self.c, jelly.PRINCIPAL.pedir)), ["e1"])
        self.assertEqual(lidas(), l)

    def test_imagem_pela_marca(self):
        h = f"{9:032x}"
        for item, quer in ((f"j2-{h}", 200), ("e1-9", 200), ("e1-14", 404), ("e7-9", 404)):
            self.assertEqual(self.pedir(f"/capa/{item}", **H)[0], quer, item)
        self.assertTrue([p for p in self.b.pedidos if p[1].startswith(f"/Items/{h}/Images/Primary?maxWidth=")])
        self.assertFalse([p for p in self.a.pedidos if "Images" in p[1]])


class PorServidor(Varios):
    """O filtro da tela: o mesmo histórico, visto por um servidor de cada vez."""
    def setUp(self):
        super().setUp()
        self.trocar(conf, STREMIO=True)
        self.agora = int(time.time())
        self.c.execute("delete from sessoes")
        for i, (quem, servico, obra) in enumerate((("Olga", "Jellyfin", "A"), ("Dono", "Stremio/Nuvio", "B"), ("Olga", "Jellyfin Praia", "C"), ("casa", "Emby", "D"), ("Olga", "Emby", "A"))):
            fim = self.agora - 600 * i - 60
            d = {"titulo": f"{obra} S01E01 · Nome", "usuario": quem, "servico": servico, "app": "App · TV", "modo": "Direto", "minutos": 9}
            self.c.execute(dados.GRAVAR, dados.registro(d, fim - 540, fim, "coletor"))
        self.c.commit()

    def api(self, rota):
        s, d = self.pedir("/api/" + rota, **{"X-Chave": "segredo-de-teste"})
        self.assertEqual(s, 200, rota)
        return json.loads(d)

    def test_cada_tela_por_servidor(self):
        obras = lambda **k: [x["obra"] for x in self.api("historico?" + urlencode(k))["sessoes"]]  # noqa: E731
        self.assertEqual(sorted(obras()), ["A", "A", "B", "C", "D"])
        for servidor, quer in (("Jellyfin", ["A", "B"]), ("Jellyfin Praia", ["C"]), ("Emby", ["A", "D"]), ("Saiu da configuração", ["A", "A", "B", "C", "D"])):
            self.assertEqual(sorted(obras(servidor=servidor)), quer, servidor)
        self.assertEqual(obras(servidor="Emby", pessoa="Olga"), ["A"])
        self.assertEqual(self.api("numeros?dias=0&servidor=Emby")["sessoes"], 2)
        hoje = {s["obra"] for d in {dados.dia_de(self.agora), dados.dia_de(self.agora - 3600)} for s in self.api(f"dia?data={d}&servidor=Jellyfin%20Praia")["sessoes"]}
        self.assertEqual(hoje, {"C"})

    def test_janelas_de_cada_predio(self):
        d = self.api("moradores")
        self.assertEqual(sorted(d["nomes"]), ["Dono", "Olga", "casa"])
        self.assertEqual({k: sorted(v) for k, v in d["por"].items()}, {"Jellyfin": ["Dono", "Olga"], "Jellyfin Praia": ["Olga"], "Emby": ["Olga", "casa"]})

    def test_quem_acabou_de_parar_segue_o_filtro(self):
        self.b.tocando = [self.b.sessao("Olga")]
        self.laco(lambda v: any(g["servico"] == "Jellyfin Praia" for g in v["gente"]))
        self.c.execute("update agora set inicio=?, visto=?, saiu=?", (self.agora - 900, self.agora, self.agora))
        self.c.commit()
        quem = lambda so: [s["servico"] for s in dados.saindo(self.c, self.agora - 1000, self.agora + 1, so)]  # noqa: E731
        self.assertEqual((quem(None), quem(rede.servicos("Jellyfin Praia")), quem(rede.servicos("Emby"))), (["Jellyfin Praia"], ["Jellyfin Praia"], []))


class AcoesVarios(Varios):
    def test_mensagem_e_parar_vao_ao_servidor_certo(self):
        self.a.tocando, self.b.tocando, self.e.tocando = [self.a.sessao("Olga")], [self.b.sessao("Olga")], [self.e.sessao("Olga")]
        for chave, s in self.ler().items():
            f = {"jf": self.a, "jf2": self.b, "em1": self.e}[chave.split(":")[0]]
            corpo = {"id": chave, "quem": "Olga", "texto": "Oi"}
            self.assertEqual(acoes.fazer("mensagem", corpo, pedir=None, mandar=None, dorme=lambda _: None), (200, {"ok": True}))
            self.assertEqual((len(f.mandados), f.mandados[0][1:]), (1, ("Message", {"Header": conf.CABECALHO, "Text": "Oi", "TimeoutMs": 15000})))
            self.assertEqual(acoes.fazer("encerrar", {**corpo, "texto": ""}, pedir=None, mandar=None, dorme=lambda _: None), (200, {"ok": True, "parou": True}))
            self.assertEqual((f.mandados[-1][1], f.tocando), ("Playing/Stop", []))
        self.assertEqual([len(f.mandados) for f in (self.a, self.b, self.e)], [2, 2, 2])

    def test_o_que_nao_passa(self):
        self.e.tocando = [{**self.e.sessao("Olga"), "SupportsRemoteControl": False}]
        chave = next(iter(self.ler()))
        f = lambda **k: acoes.fazer("encerrar", {"id": chave, "quem": "Olga", **k}, dorme=lambda _: None)  # noqa: E731
        self.assertEqual(f()[1], acoes.NAO_ACEITA[1])
        self.assertEqual(f(quem="Outra")[1], acoes.SUMIU[1])
        self.assertEqual(f(id=chave.replace("em1", "em4"))[1], acoes.SUMIU[1])      # servidor que saiu da configuração
        with self.assertRaises(ValueError):
            f(id="zz1:a:b")
        self.assertEqual(self.e.mandados, [])
