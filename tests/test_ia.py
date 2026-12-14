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

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ia  # noqa: E402
from comparator import PriceComparator  # noqa: E402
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
    """Escolhe pelo nome (ou None) e guarda o que recebeu."""

    def __init__(self, escolhas=None, confianca="alta", erro=None):
        self.escolhas = escolhas or {}
        self.confianca = confianca
        self.erro = erro
        self.recebido = None
        self.chamadas = 0

    def __call__(self, om, candidatos):
        self.chamadas += 1
        self.recebido = candidatos
        if self.erro:
            raise self.erro
        out = {}
        for loja, itens in candidatos.items():
            alvo = self.escolhas.get(loja)
            idx = next((i for i, c in enumerate(itens) if c.concorrente.nome == alvo), None)
            out[loja] = ia.Veredito(idx, self.confianca, f"motivo {loja}")
        return out


def _comparador(juiz, lojas=None) -> PriceComparator:
    comp = PriceComparator(juiz=juiz)
    comp._om_scraper = _OM()
    lojas = lojas if lojas is not None else {"Dental Cremer": CREMER}
    comp._fetchers = {nome: (lambda t, p=prods: list(p)) for nome, prods in lojas.items()}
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
        self.assertNotIn("d2", skus)  # outra marca com nota baixa não ocupa vaga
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

    def test_candidatos_no_maximo_oito_mesma_marca_primeiro(self):
        muitos = CREMER + [
            _prod(f"Sonda Exploradora Nº 5 Modelo {i} - Ice", f"x{i}", 13.0) for i in range(6)
        ] + [replace(_prod("Sonda Exploradora Nº 5 - Golgran", "g1", 13.0), marca="Golgran")]
        juiz = _Juiz({})
        _comparador(juiz, {"Dental Cremer": muitos}).compare_by_sku("143026")
        itens = juiz.recebido["Dental Cremer"]
        self.assertEqual(len(itens), 8)
        self.assertNotIn("g1", [i.concorrente.sku for i in itens])  # 9 da mesma marca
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


if __name__ == "__main__":
    unittest.main()
