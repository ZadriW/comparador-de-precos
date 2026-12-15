"""
Testes da IA de apoio (ia.py e a aplicação do veredito no comparador).
Não acessam a internet nem chamam o Claude: o juiz é falso.

Rodar:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from dataclasses import replace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ia  # noqa: E402
from comparator import ComparisonResult, PriceComparator  # noqa: E402
from scrapers.base import ScraperError  # noqa: E402
from scrapers.dentalcremer import DentalCremerProduct  # noqa: E402
from scrapers.odontomaster import OdontoMasterProduct  # noqa: E402

OM = OdontoMasterProduct(
    name="Sonda Exploradora Nº 5 - ICE", sku="143026", product_id=1, variant_id=1,
    price=13.0, list_price=13.0, url="https://om/sonda", brand="ICE",
    package_text="Embalagem com 1 unidade.",
)


def _prod(nome: str, sku: str, price: float, ean: str = "") -> DentalCremerProduct:
    return DentalCremerProduct(
        nome=nome, sku=sku, preco_original=price, preco_final=price, preco_pix=None,
        percentual_desconto=0, url=f"https://loja/{sku}", imagem_url="",
        disponivel=True, marca="Ice", categoria="", ean=ean,
    )


# Regras: o Nº 5 é exato; o "Colors" é provável; o Nº 17 tem conflito, mas
# ainda vira candidato (nota ≥ 0,25)
CREMER = [
    _prod("Sonda Exploradora Nº 5 - Ice", "c1", 13.5),
    _prod("Sonda Exploradora Nº 5 Colors - Ice", "c2", 14.0),
    _prod("Sonda Exploradora Nº 17 - Ice", "c3", 12.0),
]


class _OM:
    def get_by_sku(self, sku):
        return OM


class _Juiz:
    """
    Escolhe pelo nome (ou None) e guarda o que recebeu. Sem escolha, sugere
    os ``termos`` da loja (busca de resgate). ``erro_na``: nº da chamada que
    falha (None = todas, se houver ``erro``).
    """

    def __init__(self, escolhas=None, confianca="alta", erro=None, termos=None, erro_na=None):
        self.escolhas = escolhas or {}
        self.confianca = confianca
        self.erro = erro
        self.erro_na = erro_na
        self.termos = termos or {}
        self.recebido = None
        self.chamadas = 0
        self.historico = []  # (candidatos, termos já buscados) de cada chamada

    def __call__(self, om, candidatos, termos=None):
        self.chamadas += 1
        self.recebido = candidatos
        self.historico.append((candidatos, termos))
        if self.erro and self.erro_na in (None, self.chamadas):
            raise self.erro
        out = {}
        for loja, itens in candidatos.items():
            alvo = self.escolhas.get(loja)
            idx = next((i for i, c in enumerate(itens) if c.concorrente.nome == alvo), None)
            sugeridos = tuple(self.termos.get(loja, ())) if idx is None else ()
            out[loja] = ia.Veredito(idx, self.confianca, f"motivo {loja}", sugeridos)
        return out


def _comparador(juiz, lojas=None) -> PriceComparator:
    """``lojas``: nome → lista de produtos (qualquer termo) ou função(termo)."""
    comp = PriceComparator(juiz=juiz)
    comp._om_scraper = _OM()
    lojas = lojas if lojas is not None else {"Dental Cremer": CREMER}
    comp._fetchers = {
        nome: p if callable(p) else (lambda t, p=p: list(p)) for nome, p in lojas.items()
    }
    return comp


class AplicarVereditoTests(unittest.TestCase):
    def test_sem_juiz_regras_valem(self):
        r = _comparador(None).compare_by_sku("143026")
        bm = r.stores["Dental Cremer"].best_match
        self.assertEqual(bm.concorrente.sku, "c1")
        self.assertIsNone(bm.ia)
        self.assertIsNone(r.ia_erro)

    def test_ia_confirma_a_escolha_das_regras(self):
        juiz = _Juiz({"Dental Cremer": "Sonda Exploradora Nº 5 - Ice"})
        bm = _comparador(juiz).compare_by_sku("143026").stores["Dental Cremer"].best_match
        self.assertEqual(bm.concorrente.sku, "c1")
        self.assertEqual(bm.ia, "confirmado")
        self.assertEqual(bm.ia_motivo, "motivo Dental Cremer")

    def test_ia_escolhe_outro_candidato(self):
        juiz = _Juiz({"Dental Cremer": "Sonda Exploradora Nº 17 - Ice"})
        st = _comparador(juiz).compare_by_sku("143026").stores["Dental Cremer"]
        self.assertEqual(st.best_match.concorrente.sku, "c3")
        self.assertEqual(st.best_match.ia, "escolhido")
        skus = [m.concorrente.sku for m in st.matches]
        self.assertEqual(skus.count("c3"), 1)
        self.assertNotIn("c3", [m.concorrente.sku for m in st.similares])
        self.assertIn("c3", st.to_dict()["best_match"]["concorrente"]["sku"])
        self.assertEqual(st.to_dict()["best_match"]["ia"], "escolhido")

    def test_ia_nenhum_com_confianca_media_mantem_escolha_com_aviso(self):
        juiz = _Juiz({}, confianca="media")
        st = _comparador(juiz).compare_by_sku("143026").stores["Dental Cremer"]
        self.assertEqual(st.best_match.concorrente.sku, "c1")
        self.assertEqual(st.best_match.ia, "rejeitado")

    def test_ia_nenhum_com_confianca_alta_deixa_a_loja_sem_correspondencia(self):
        st = _comparador(_Juiz({})).compare_by_sku("143026").stores["Dental Cremer"]
        self.assertIsNone(st.best_match)
        self.assertEqual(st.similares[0].concorrente.sku, "c1")
        self.assertEqual(st.similares[0].ia, "rejeitado")
        self.assertEqual(st.similares[0].ia_motivo, "motivo Dental Cremer")
        self.assertEqual([i.concorrente.sku for i in st.similares], ["c1", "c2"])

    def test_mesma_marca_vai_para_a_ia_mesmo_com_nota_zero(self):
        # Nome enganoso para as regras (nota 0), mas da mesma marca
        certo = _prod("Cureta Nº 5 - Ice", "d1", 13.0)
        outra_marca = replace(_prod("Cureta Nº 5 - Hu-Friedy", "d2", 13.0), marca="Hu-Friedy")
        juiz = _Juiz({"Dental Cremer": "Cureta Nº 5 - Ice"})
        st = _comparador(juiz, {"Dental Cremer": CREMER + [certo, outra_marca]}).compare_by_sku(
            "143026"
        ).stores["Dental Cremer"]
        skus = [i.concorrente.sku for i in juiz.recebido["Dental Cremer"]]
        self.assertIn("d1", skus)
        self.assertIn("d2", skus)  # outra marca com nota baixa também vai, depois
        self.assertLess(skus.index("d1"), skus.index("d2"))
        self.assertEqual(st.best_match.concorrente.sku, "d1")
        self.assertEqual(st.best_match.ia, "escolhido")

    def test_outras_marcas_nao_tiram_a_vaga_da_mesma_marca(self):
        # 135203 na Surya: cinco "Sugador Endodôntico" de outras marcas têm nota
        # de nome maior que o da SSPlus ("Plastico Endo"), a escolha das regras
        marcas = ["WA", "2I", "Maquira", "Indusbello", "Andrade Gomes", "Biodinamica", "Kulzer", "SDI"]
        outras = [
            replace(_prod(f"Sonda Exploradora Nº 5 - {m}", f"o{i}", 13.0), marca=m)
            for i, m in enumerate(marcas)
        ]
        certo = _prod("Sonda Exploradora Plastica Descartavel Colors Nº 5 - Ice", "ice", 13.0)
        juiz = _Juiz({})
        st = _comparador(juiz, {"Surya Dental": outras + [certo]}).compare_by_sku(
            "143026"
        ).stores["Surya Dental"]
        itens = juiz.recebido["Surya Dental"]
        self.assertEqual(itens[0].concorrente.sku, "ice")
        self.assertLess(itens[0].relevance_score, max(i.relevance_score for i in itens))
        # a IA viu a escolha das regras e disse "nenhum": aí sim a loja fica sem
        self.assertIsNone(st.best_match)
        self.assertEqual(st.similares[0].concorrente.sku, "ice")

    def test_confianca_baixa_nao_muda_nada(self):
        juiz = _Juiz({"Dental Cremer": "Sonda Exploradora Nº 17 - Ice"}, confianca="baixa")
        bm = _comparador(juiz).compare_by_sku("143026").stores["Dental Cremer"].best_match
        self.assertEqual(bm.concorrente.sku, "c1")
        self.assertIsNone(bm.ia)

    def test_mesmo_ean_nao_vai_para_a_ia(self):
        om_ean = "7891234567895"
        lojas = {
            "Dental Cremer": CREMER,
            "Dental Shop": [_prod("Sonda Nº 5 - Ice", "s1", 13.0, ean=om_ean)],
        }
        juiz = _Juiz({})
        comp = _comparador(juiz, lojas)
        original = OM.ean
        OM.ean = om_ean
        try:
            r = comp.compare_by_sku("143026")
        finally:
            OM.ean = original
        self.assertEqual(set(juiz.recebido), {"Dental Cremer"})
        self.assertIsNone(r.stores["Dental Shop"].best_match.ia)

    def test_candidatos_no_maximo_trinta_mesma_marca_primeiro(self):
        muitos = CREMER + [
            _prod(f"Sonda Exploradora Nº 5 Modelo {i} - Ice", f"x{i}", 13.0) for i in range(28)
        ] + [replace(_prod("Sonda Exploradora Nº 5 - Golgran", "g1", 13.0), marca="Golgran")]
        juiz = _Juiz({})
        _comparador(juiz, {"Dental Cremer": muitos}).compare_by_sku("143026")
        itens = juiz.recebido["Dental Cremer"]
        self.assertEqual(len(itens), 30)
        self.assertNotIn("g1", [i.concorrente.sku for i in itens])  # 31 da mesma marca
        notas = [i.relevance_score for i in itens]
        self.assertEqual(notas, sorted(notas, reverse=True))

    def test_erro_da_ia_nao_derruba_a_comparacao(self):
        juiz = _Juiz(erro=ia.IAError("timeout"))
        r = _comparador(juiz).compare_by_sku("143026")
        self.assertEqual(r.stores["Dental Cremer"].best_match.concorrente.sku, "c1")
        self.assertIn("timeout", r.ia_erro)
        self.assertIn("timeout", r.to_dict()["ia_erro"])

    def test_veredito_em_cache_e_refresh_refaz(self):
        juiz = _Juiz({"Dental Cremer": "Sonda Exploradora Nº 5 - Ice"})
        comp = _comparador(juiz)
        comp.compare_by_sku("143026")
        comp.compare_by_sku("143026")
        self.assertEqual(juiz.chamadas, 1)
        comp.compare_by_sku("143026", use_cache=False)
        self.assertEqual(juiz.chamadas, 2)

    def test_loja_com_erro_nao_vai_para_a_ia(self):
        def falha(_t):
            raise ScraperError("fora do ar")

        juiz = _Juiz({})
        comp = _comparador(juiz)
        comp._fetchers["Dental Speed"] = falha
        comp.compare_by_sku("143026")
        self.assertEqual(set(juiz.recebido), {"Dental Cremer"})


# Produto que só a busca de resgate acha (nome que as regras não geram)
RESGATE = _prod("Explorador Odontológico Nº 5 - Ice", "r1", 13.0)
TERMO_IA = "explorador odontologico"


def _loja(por_termo: dict, padrao=CREMER, chamados: list = None):
    """fetch que devolve produtos conforme o termo (e registra os termos)."""
    def fetch(termo):
        if chamados is not None:
            chamados.append(termo)
        if termo in por_termo and isinstance(por_termo[termo], Exception):
            raise por_termo[termo]
        return list(por_termo.get(termo, padrao))
    return fetch


class BuscaCompletaTests(unittest.TestCase):
    def test_com_ia_roda_todos_os_termos_mesmo_com_exato(self):
        sem_ia, com_ia = [], []
        _comparador(None, {"Dental Cremer": _loja({}, chamados=sem_ia)}).compare_by_sku("143026")
        juiz = _Juiz({"Dental Cremer": "Sonda Exploradora Nº 5 - Ice"})
        _comparador(juiz, {"Dental Cremer": _loja({}, chamados=com_ia)}).compare_by_sku("143026")
        self.assertEqual(len(sem_ia), 1)  # o 1º termo já deu "exato"
        self.assertGreater(len(com_ia), 1)

    def test_outra_marca_com_nota_baixa_chega_a_ia_e_pode_ser_escolhida(self):
        # a loja informa a distribuidora como marca e outro nome: nota 0 e só
        # em "Todos os produtos" (antes ficava de fora da IA)
        certo = replace(_prod("Instrumento Clinico Duplo Ponta - Golgran", "g1", 13.0), marca="Golgran")
        juiz = _Juiz({"Dental Cremer": certo.nome})
        st = _comparador(juiz, {"Dental Cremer": CREMER + [certo]}).compare_by_sku(
            "143026"
        ).stores["Dental Cremer"]
        enviado = next(i for i in juiz.recebido["Dental Cremer"] if i.concorrente.sku == "g1")
        self.assertLess(enviado.relevance_score, 0.25)
        self.assertIs(enviado.brand_match, False)
        self.assertEqual(st.best_match.concorrente.sku, "g1")
        self.assertEqual(st.best_match.ia, "escolhido")


class ResgateTests(unittest.TestCase):
    def test_ia_sugere_termo_e_o_resgate_acha_o_produto(self):
        juiz = _Juiz({"Dental Cremer": RESGATE.nome}, termos={"Dental Cremer": [TERMO_IA]})
        loja = _loja({TERMO_IA: CREMER + [RESGATE]})
        r = _comparador(juiz, {"Dental Cremer": loja}).compare_by_sku("143026")
        st = r.stores["Dental Cremer"]
        self.assertEqual(juiz.chamadas, 2)
        # 2ª chamada: só o produto novo, e com o termo sugerido entre os já buscados
        candidatos, termos = juiz.historico[1]
        self.assertEqual([i.concorrente.sku for i in candidatos["Dental Cremer"]], ["r1"])
        self.assertIn(TERMO_IA, termos["Dental Cremer"])
        self.assertEqual(st.best_match.concorrente.sku, "r1")
        self.assertEqual(st.best_match.ia, "escolhido")
        self.assertIn("busca extra", st.best_match.ia_motivo)
        self.assertIn(TERMO_IA, st.termos_usados)
        self.assertIn("r1", [p.sku for p in st.all_produtos])
        self.assertEqual(st.total, 4)
        self.assertIsNone(r.ia_erro)
        # a escolha das regras, que a IA rejeitou, continua marcada
        self.assertEqual(st.similares[0].ia, "rejeitado")

    def test_resgate_sem_produto_novo_deixa_a_loja_como_no_1o_veredito(self):
        juiz = _Juiz({}, termos={"Dental Cremer": [TERMO_IA]})
        st = _comparador(juiz, {"Dental Cremer": _loja({})}).compare_by_sku(
            "143026"
        ).stores["Dental Cremer"]
        self.assertEqual(juiz.chamadas, 1)
        self.assertIsNone(st.best_match)
        self.assertEqual(st.similares[0].ia, "rejeitado")
        self.assertIn(TERMO_IA, st.termos_usados)

    def test_loja_sem_nenhum_produto_vai_a_ia_e_e_resgatada(self):
        juiz = _Juiz({"Dental Cremer": RESGATE.nome}, termos={"Dental Cremer": [TERMO_IA]})
        loja = _loja({TERMO_IA: [RESGATE]}, padrao=[])
        st = _comparador(juiz, {"Dental Cremer": loja}).compare_by_sku(
            "143026"
        ).stores["Dental Cremer"]
        self.assertEqual(juiz.historico[0][0], {"Dental Cremer": []})
        self.assertEqual(st.best_match.concorrente.sku, "r1")
        self.assertEqual(st.best_match.ia, "escolhido")

    def test_termo_ja_buscado_nao_gera_nova_busca(self):
        from matching import build_queries

        ja_usado = build_queries(OM.name, OM.brand)[0].upper()
        chamados = []
        juiz = _Juiz({}, termos={"Dental Cremer": [ja_usado]})
        comp = _comparador(juiz, {"Dental Cremer": _loja({}, chamados=chamados)})
        comp.compare_by_sku("143026")
        self.assertNotIn(ja_usado, chamados)
        self.assertEqual(juiz.chamadas, 1)

    def test_sem_termos_nao_ha_resgate(self):
        juiz = _Juiz({})
        _comparador(juiz).compare_by_sku("143026")
        self.assertEqual(juiz.chamadas, 1)

    def test_falha_no_resgate_nao_vira_erro_da_ia(self):
        # 2ª chamada da IA falha
        juiz = _Juiz({"Dental Cremer": RESGATE.nome}, termos={"Dental Cremer": [TERMO_IA]},
                     erro=ia.IAError("timeout"), erro_na=2)
        loja = _loja({TERMO_IA: CREMER + [RESGATE]})
        r = _comparador(juiz, {"Dental Cremer": loja}).compare_by_sku("143026")
        st = r.stores["Dental Cremer"]
        self.assertEqual(juiz.chamadas, 2)
        self.assertIsNone(r.ia_erro)
        self.assertIsNone(st.best_match)
        self.assertIn("r1", [p.sku for p in st.all_produtos])
        # a busca de resgate falha
        juiz = _Juiz({}, termos={"Dental Cremer": [TERMO_IA]})
        loja = _loja({TERMO_IA: ScraperError("fora do ar")})
        r = _comparador(juiz, {"Dental Cremer": loja}).compare_by_sku("143026")
        self.assertEqual(juiz.chamadas, 1)
        self.assertIsNone(r.ia_erro)
        self.assertNotIn(TERMO_IA, r.stores["Dental Cremer"].termos_usados)

    def test_resgate_com_confianca_baixa_nao_muda_nada(self):
        juiz = _Juiz({"Dental Cremer": RESGATE.nome}, termos={"Dental Cremer": [TERMO_IA]},
                     confianca="baixa")
        loja = _loja({TERMO_IA: CREMER + [RESGATE]})
        st = _comparador(juiz, {"Dental Cremer": loja}).compare_by_sku(
            "143026"
        ).stores["Dental Cremer"]
        # baixa no 1º veredito: a escolha das regras fica; no resgate: nada entra
        self.assertEqual(juiz.chamadas, 2)
        self.assertEqual(st.best_match.concorrente.sku, "c1")
        self.assertIsNone(st.best_match.ia)


class PromptTests(unittest.TestCase):
    def test_prompt_traz_produto_e_candidatos_numerados(self):
        juiz = _Juiz({})
        _comparador(juiz).compare_by_sku("143026")
        prompt = ia.montar_prompt(OM, juiz.recebido)
        self.assertIn("Sonda Exploradora Nº 5 - ICE", prompt)
        self.assertIn("Embalagem com 1 unidade.", prompt)
        self.assertIn("LOJA: Dental Cremer", prompt)
        self.assertIn("[0] Sonda Exploradora Nº 5 - Ice", prompt)
        self.assertIn("[2] ", prompt)
        self.assertIn("R$ 13.50", prompt)

    def test_prompt_traz_termos_buscados_e_loja_vazia(self):
        prompt = ia.montar_prompt(
            OM, {"Dental Cremer": [], "Dental Speed": []},
            {"Dental Cremer": ["Sonda Exploradora", "Sonda Exploradora ICE"]},
        )
        self.assertIn("Termos já buscados: Sonda Exploradora; Sonda Exploradora ICE", prompt)
        self.assertEqual(prompt.count("(nenhum produto encontrado)"), 2)


class LerRespostaTests(unittest.TestCase):
    CAND = {"Dental Cremer": [object(), object()]}

    def _saida(self, **campos) -> str:
        return json.dumps({"type": "result", "is_error": False, **campos})

    def test_structured_output(self):
        dados = {"lojas": [{"loja": "Dental Cremer", "escolha": 1,
                            "confianca": "alta", "motivo": "mesma numeração"}]}
        v = ia.ler_resposta(self._saida(structured_output=dados), self.CAND)
        self.assertEqual(v["Dental Cremer"], ia.Veredito(1, "alta", "mesma numeração"))

    def test_result_com_json(self):
        dados = {"lojas": [{"loja": "Dental Cremer", "escolha": None,
                            "confianca": "media", "motivo": "nenhum"}]}
        v = ia.ler_resposta(self._saida(result=json.dumps(dados)), self.CAND)
        self.assertIsNone(v["Dental Cremer"].escolha)

    def test_termos_limpos_e_no_maximo_tres(self):
        dados = {"lojas": [{"loja": "Dental Cremer", "escolha": None, "confianca": "alta",
                            "motivo": "", "termos": [" Explorador  Duplo ", "", "explorador duplo",
                                                     "Sonda 5", "Sonda Ice", "Sonda nº5"]}]}
        v = ia.ler_resposta(self._saida(structured_output=dados), self.CAND)
        self.assertEqual(v["Dental Cremer"].termos, ("Explorador Duplo", "Sonda 5", "Sonda Ice"))

    def test_sem_termos_na_resposta(self):
        dados = {"lojas": [{"loja": "Dental Cremer", "escolha": 0,
                            "confianca": "alta", "motivo": ""}]}
        v = ia.ler_resposta(self._saida(structured_output=dados), self.CAND)
        self.assertEqual(v["Dental Cremer"].termos, ())

    def test_confianca_desconhecida_vira_baixa(self):
        dados = {"lojas": [{"loja": "Dental Cremer", "escolha": 0,
                            "confianca": "total", "motivo": ""}]}
        v = ia.ler_resposta(self._saida(structured_output=dados), self.CAND)
        self.assertEqual(v["Dental Cremer"].confianca, "baixa")

    def test_rejeita_loja_desconhecida_e_indice_fora(self):
        for loja, escolha in (("Loja X", 0), ("Dental Cremer", 2), ("Dental Cremer", True)):
            dados = {"lojas": [{"loja": loja, "escolha": escolha,
                                "confianca": "alta", "motivo": ""}]}
            with self.assertRaises(ia.IAError):
                ia.ler_resposta(self._saida(structured_output=dados), self.CAND)

    def test_rejeita_erro_e_texto_invalido(self):
        with self.assertRaises(ia.IAError):
            ia.ler_resposta("não é json", self.CAND)
        with self.assertRaises(ia.IAError):
            ia.ler_resposta(json.dumps({"is_error": True, "result": "limite"}), self.CAND)
        with self.assertRaises(ia.IAError):
            ia.ler_resposta(self._saida(result="texto solto"), self.CAND)


class AvaliarTests(unittest.TestCase):
    def test_acertou(self):
        from avaliar import acertou

        st = _comparador(None).compare_by_sku("143026").stores["Dental Cremer"]
        self.assertTrue(acertou(st, "c1")[0])
        self.assertFalse(acertou(st, "c3")[0])
        self.assertFalse(acertou(st, None)[0])  # a loja não vende, mas houve escolha
        self.assertTrue(acertou(None, None)[0])
        rejeitado = _comparador(_Juiz({})).compare_by_sku("143026").stores["Dental Cremer"]
        self.assertTrue(acertou(rejeitado, None)[0])
        self.assertFalse(acertou(rejeitado, "c1")[0])


# ── Gemini e seletor de IA ────────────────────────────────────────────────

CHAVE = {"GEMINI_API_KEY": "chave-teste"}


def _resp(status=200, corpo=None, texto=""):
    r = mock.Mock(status_code=status, text=texto)
    r.json.return_value = corpo if corpo is not None else {}
    return r


def _gemini(resposta: dict, fim="STOP", pensamento=False) -> dict:
    partes = [{"text": "pensando…", "thought": True}] if pensamento else []
    partes.append({"text": json.dumps(resposta)})
    return {"candidates": [{"content": {"parts": partes}, "finishReason": fim}]}


UMA_LOJA = {"lojas": [{"loja": "Dental Cremer", "escolha": 1, "confianca": "alta",
                       "motivo": "mesma numeração", "termos": []}]}


class GeminiTests(unittest.TestCase):
    CAND = {"Dental Cremer": [object(), object()]}

    @mock.patch.dict(os.environ, CHAVE)
    @mock.patch("ia.requests.post")
    def test_pedido_com_schema_e_chave_so_no_header(self, post):
        post.return_value = _resp(corpo=_gemini(UMA_LOJA))
        ia._chamar_gemini("o prompt")
        url = post.call_args.args[0]
        kw = post.call_args.kwargs
        self.assertIn(ia.GEMINI_MODELO, url)
        self.assertNotIn("chave-teste", url)
        self.assertEqual(kw["headers"], {"x-goog-api-key": "chave-teste"})
        self.assertEqual(kw["json"]["systemInstruction"]["parts"][0]["text"], ia.SISTEMA)
        self.assertEqual(kw["json"]["contents"][0]["parts"][0]["text"], "o prompt")
        gc = kw["json"]["generationConfig"]
        self.assertEqual(gc["responseMimeType"], "application/json")
        self.assertEqual(gc["responseJsonSchema"], ia.SCHEMA)

    @mock.patch.dict(os.environ, CHAVE)
    @mock.patch("ia.requests.post")
    def test_erros_http_viram_mensagens_claras(self, post):
        import requests

        for resposta, trecho in (
            (_resp(429), "cota gratuita"),
            (_resp(403), "chave do Gemini"),
            (_resp(500, texto="falha interna"), "HTTP 500"),
        ):
            post.return_value = resposta
            with self.assertRaisesRegex(ia.IAError, trecho):
                ia._chamar_gemini("p")
        post.side_effect = requests.Timeout()
        with self.assertRaisesRegex(ia.IAError, "não respondeu"):
            ia._chamar_gemini("p")

    @mock.patch.dict(os.environ, CHAVE)
    @mock.patch("ia.time.sleep")
    @mock.patch("ia.requests.post")
    def test_sobrecarga_tenta_de_novo_uma_vez(self, post, _sleep):
        post.side_effect = [_resp(503), _resp(corpo=_gemini(UMA_LOJA))]
        self.assertIn("candidates", ia._chamar_gemini("p"))
        post.side_effect = [_resp(503), _resp(503)]
        with self.assertRaisesRegex(ia.IAError, "sobrecarregado"):
            ia._chamar_gemini("p")
        self.assertEqual(post.call_count, 4)

    @mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""})
    def test_sem_chave(self):
        with self.assertRaisesRegex(ia.IAError, "GEMINI_API_KEY"):
            ia._chamar_gemini("p")

    def test_le_resposta_e_ignora_pensamento(self):
        v = ia.ler_resposta_gemini(_gemini(UMA_LOJA, pensamento=True), self.CAND)
        self.assertEqual(v["Dental Cremer"], ia.Veredito(1, "alta", "mesma numeração"))

    def test_resposta_invalida(self):
        casos = [
            {"promptFeedback": {"blockReason": "SAFETY"}},
            {"candidates": []},
            _gemini(UMA_LOJA, fim="MAX_TOKENS"),
            {"candidates": [{"content": {"parts": [{"text": "sem json"}]}, "finishReason": "STOP"}]},
            _gemini({"lojas": [{"loja": "Loja X", "escolha": 0, "confianca": "alta", "motivo": ""}]}),
            _gemini({"lojas": [{"loja": "Dental Cremer", "escolha": 5, "confianca": "alta", "motivo": ""}]}),
        ]
        for dados in casos:
            with self.assertRaises(ia.IAError):
                ia.ler_resposta_gemini(dados, self.CAND)

    @mock.patch.dict(os.environ, CHAVE)
    @mock.patch("ia.requests.post")
    def test_julgar_gemini_ponta_a_ponta(self, post):
        resposta = {"lojas": [{"loja": "Dental Cremer", "escolha": None, "confianca": "alta",
                               "motivo": "nenhum", "termos": ["Explorador Nº5"]}]}
        post.return_value = _resp(corpo=_gemini(resposta))
        juiz = _Juiz({})
        _comparador(juiz).compare_by_sku("143026")
        v = ia.julgar_gemini(OM, juiz.recebido, {"Dental Cremer": ["Sonda Exploradora"]})
        self.assertEqual(v["Dental Cremer"].termos, ("Explorador Nº5",))
        prompt = post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
        self.assertIn("Termos já buscados: Sonda Exploradora", prompt)


class ProvedoresTests(unittest.TestCase):
    def _env(self, chave="", cli=True, comparador_ia=None):
        env = {"GEMINI_API_KEY": chave}
        if comparador_ia is not None:
            env["COMPARADOR_IA"] = comparador_ia
        patches = [
            mock.patch.dict(os.environ, env),
            mock.patch("ia.shutil.which", return_value="claude.exe" if cli else None),
        ]
        if comparador_ia is None:
            patches.append(mock.patch.dict(os.environ, {"COMPARADOR_IA": ""}))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_disponiveis(self):
        self._env(chave="", cli=False)
        motivos = ia.disponiveis()
        self.assertIn("Claude Code", motivos["claude"])
        self.assertIn("GEMINI_API_KEY", motivos["gemini"])

    def test_padrao_prefere_gemini_depois_claude(self):
        self._env(chave="k", cli=True)
        self.assertEqual(ia.padrao(), "gemini")

    def test_padrao_claude_sem_chave_e_desligada_sem_nada(self):
        self._env(chave="", cli=True)
        self.assertEqual(ia.padrao(), "claude")
        with mock.patch("ia.shutil.which", return_value=None):
            self.assertEqual(ia.padrao(), ia.DESLIGADA)

    def test_comparador_ia_cli_continua_valendo(self):
        self._env(chave="k", cli=True, comparador_ia="cli")
        self.assertEqual(ia.padrao(), "claude")

    def test_escolher_valida_o_pedido_do_navegador(self):
        self._env(chave="", cli=True)
        self.assertEqual(ia.escolher("claude"), "claude")
        self.assertEqual(ia.escolher("off"), ia.DESLIGADA)
        self.assertEqual(ia.escolher("gemini"), "claude")  # sem chave: cai no padrão
        self.assertEqual(ia.escolher("<script>"), "claude")
        self.assertEqual(ia.escolher(None), "claude")
        self.assertIs(ia.juiz("gemini"), ia.julgar_gemini)
        self.assertIsNone(ia.juiz(ia.DESLIGADA))


class JuizPorComparacaoTests(unittest.TestCase):
    def test_juiz_da_chamada_nao_altera_o_do_construtor(self):
        padrao, outro = _Juiz({}), _Juiz({"Dental Cremer": "Sonda Exploradora Nº 5 - Ice"})
        comp = _comparador(padrao)
        st = comp.compare_by_sku("143026", juiz=outro).stores["Dental Cremer"]
        self.assertEqual(st.best_match.ia, "confirmado")
        self.assertEqual((padrao.chamadas, outro.chamadas), (0, 1))
        self.assertIs(comp._juiz, padrao)

    def test_juiz_none_desliga_a_ia_na_chamada(self):
        juiz = _Juiz({})
        r = _comparador(juiz).compare_by_sku("143026", juiz=None)
        self.assertEqual(juiz.chamadas, 0)
        self.assertIsNone(r.ia_provedor)
        self.assertEqual(r.stores["Dental Cremer"].best_match.concorrente.sku, "c1")

    def test_cache_do_veredito_separado_por_provedor(self):
        class _Outro(_Juiz):
            pass

        a, b = _Juiz({}), _Outro({})
        comp = _comparador(None)
        for _ in range(2):
            comp.compare_by_sku("143026", juiz=a)
            comp.compare_by_sku("143026", juiz=b)
        self.assertEqual((a.chamadas, b.chamadas), (1, 1))

    def test_nome_do_provedor_no_resultado(self):
        juiz = _Juiz({})
        with mock.patch.dict(ia.PROVEDORES, {"gemini": ("Gemini", juiz)}):
            r = _comparador(None).compare_by_sku("143026", juiz=juiz)
        self.assertEqual(r.ia_provedor, "Gemini")
        self.assertEqual(r.to_dict()["ia_provedor"], "Gemini")
        self.assertEqual(_comparador(None).compare_by_sku("143026", juiz=_Juiz({})).ia_provedor, "IA")


class SeletorNaTelaTests(unittest.TestCase):
    def setUp(self):
        import app as app_mod

        self.app_mod = app_mod
        self.client = app_mod.app.test_client()
        self.recebido = []

        def falso(sku, use_cache=True, juiz=None):
            self.recebido.append(juiz)
            return ComparisonResult(sku_consultado=sku, odonto_master_product=None, error="x")

        for p in (
            mock.patch.object(app_mod._comparator, "compare_by_sku", side_effect=falso),
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "COMPARADOR_IA": ""}),
            mock.patch("ia.shutil.which", return_value=None),  # sem Claude Code
        ):
            p.start()
            self.addCleanup(p.stop)

    def test_cookie_e_parametro_escolhem_a_ia(self):
        self.client.set_cookie("ia", "off")
        self.client.get("/api/compare?sku=1")
        self.client.get("/api/compare?sku=1&ia=gemini")
        self.client.set_cookie("ia", "claude")  # indisponível aqui → padrão (Gemini)
        self.client.get("/compare?sku=1")
        self.assertEqual(self.recebido, [None, ia.julgar_gemini, ia.julgar_gemini])

    def test_pagina_mostra_o_seletor(self):
        self.client.set_cookie("ia", "gemini")
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn('class="ia-switch"', html)
        self.assertRegex(html, r'data-ia="gemini" aria-pressed="true"')
        self.assertRegex(html, r'data-ia="claude" aria-pressed="false"\s+disabled')


if __name__ == "__main__":
    unittest.main()
