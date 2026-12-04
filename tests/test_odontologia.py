"""
Testes do vocabulário odontológico (odontologia.py) aplicado à correspondência.

Rodar:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from matching import (  # noqa: E402
    EXACT_THRESHOLD,
    PROBABLE_THRESHOLD,
    build_queries,
    normalize,
    parse_name,
    same_kind,
    score,
    with_category,
)


def _score(a: str, b: str):
    return score(parse_name(a), parse_name(b))


class SameDentalProductTests(unittest.TestCase):
    """Mesmo produto com nomes diferentes: deve dar "exato"."""

    CASES = [
        ("Boticão Adulto Nº 18R - Golgran", "Fórceps Adulto 18R - Golgran"),
        ("Ponta Diamantada FG 1012 - KG Sorensen", "Broca Diamantada FG 1012 - KG Sorensen"),
        ("Lima K-File 25mm 1ª Série - Maillefer", "Lima Tipo K 25mm Nº 15-40 - Maillefer"),
        ("Lima Manual K - Maillefer", "Lima K-File - Maillefer"),
        ("Agulha Gengival 30G Curta - Injex", "Agulha Gengival Curta 0,3 x 21mm - Injex"),
        ("Lençol de Borracha - Madeitex", "Dique de Borracha - Madeitex"),
        ("Corrente Elástica - Morelli", "Elástico Corrente Ortodôntico - Morelli"),
        ("Bracket Metálico Roth - Morelli", "Braquete Metálico Roth - Morelli"),
        ("Silicone de Adição Pesado - Zhermack", "Polivinilsiloxano Putty - Zhermack"),
        ("Anestésico Mepivacaína 3% c/ 50 tubetes - DFL",
         "Anestésico Mepivacaína 3% Cx 50 carpules - DFL"),
        ("Anestésico Lidocaína 2% c/ Adrenalina - DFL", "Anestésico Lidocaína 2% com Epinefrina - DFL"),
        ("Resina Composta Filtek Z350 XT A2 - 3M", "Resina Filtek Z350 XT A2 - 3M"),
        # Surya abrevia 1:100.000 como 1:100
        ("Anestésico Articaine 4% 1:100.000 - NOVA DFL", "Anestesico Articaine 4% 1:100 - DFL"),
    ]

    def test_exact(self):
        for a, b in self.CASES:
            with self.subTest(a=a, b=b):
                r = _score(a, b)
                self.assertGreaterEqual(r.value, EXACT_THRESHOLD, r.reasons)
                self.assertFalse(r.conflict, r.reasons)


class DifferentDentalProductTests(unittest.TestCase):
    """Produtos diferentes com nomes parecidos: nunca passam de "similar"."""

    CASES = [
        ("Lima Manual K 25mm - Maillefer", "Lima Manual H 25mm - Maillefer"),
        ("Lima K-File 25mm - Maillefer", "Lima Hedstroem 25mm - Maillefer"),
        ("Resina Filtek Z350 XT A2 - 3M", "Resina Filtek Z350 XT Flow A2 - 3M"),
        ("Resina Opus Bulk Fill A2 - FGM", "Resina Opus A2 - FGM"),
        ("Disco de Lixa Sof-Lex - 3M", "Tira de Lixa Sof-Lex - 3M"),
        ("Broca Carbide FG 245 - SS White", "Broca Carbide CA 245 - SS White"),
        ("Agulha Gengival Extra Curta 30G - Injex", "Agulha Gengival Curta 30G - Injex"),
        ("Agulha Gengival Curta 30G - Injex", "Agulha Gengival Curta 27G - Injex"),
        ("Resina Acrílica Autopolimerizável - Vipi", "Resina Acrílica Termopolimerizável - Vipi"),
        ("Fio de Sutura Seda 4-0 - Ethicon", "Fio de Sutura Seda 5-0 - Ethicon"),
        ("Fio de Sutura Seda 4-0 - Procare", "Fio de Sutura Nylon 4-0 - Procare"),
        ("Anestésico Mepivacaína 3% sem vasoconstritor - DFL",
         "Anestésico Mepivacaína 3% com Epinefrina - DFL"),
        ("Anestésico Septanest 4% c/ Epinefrina 1:100.000 - Septodont",
         "Anestésico Lidocaína 2% c/ Epinefrina 1:100.000 - Septodont"),
        ("Silicone de Adição Leve - Zhermack", "Silicone de Adição Pesado - Zhermack"),
        ("Silicone de Adição Leve - Zhermack", "Silicone de Condensação Leve - Zhermack"),
        ("Clareador Peróxido de Carbamida 10% - FGM", "Clareador Peróxido de Hidrogênio 10% - FGM"),
        # Casos da regressão ao vivo
        ("Lima Manual K Nº25 21mm - Maillefer", "Lima K 1ª Série Maillefer Nº 15-40 21mm - Dentsply Sirona"),
        ("Lima Manual Hedstroem 45/80 21MM - Maillefer", "Lima Manual Flexofile Maillefer 21mm - Dentsply"),
        ("Lima Manual K NiTi 45/80 25MM - TDK", "Lima K-File Aço Segunda série 25MM N.º 45/80 - TDK"),
        ("Anestésico Lidocaína 2% 1:50.000 Lidostesim - DLA", "Anestésico Lidostesim AD 2% 1:100.000 - DLA"),
        ("Anestésico Articaine 4% 1:100.000 - NOVA DFL", "Anestesico Articaine 4% 1:200 - DFL"),
        ("Agulha Gengival Curta 30G 21mm - Injex", "Agulha Gengival Curta 27G 21mm - Injex"),
    ]

    def test_not_probable(self):
        for a, b in self.CASES:
            with self.subTest(a=a, b=b):
                r = _score(a, b)
                self.assertLess(r.value, PROBABLE_THRESHOLD, r.reasons)
                self.assertTrue(r.conflict, r.reasons)

    def test_reasons(self):
        self.assertIn("kfile × hedstroem", _score("Lima K 25mm", "Lima H 25mm").reasons)
        self.assertIn("tipo diferente (disco × tira)",
                      _score("Disco de Lixa Sof-Lex", "Tira de Lixa Sof-Lex").reasons)
        self.assertIn("versão flow só no concorrente",
                      _score("Resina Z350 XT", "Resina Z350 XT Flow").reasons)


class DentalSignatureTests(unittest.TestCase):
    def test_kind(self):
        self.assertEqual(parse_name("Boticão Infantil 5").kind, "forceps")
        self.assertEqual(parse_name("Ponta Diamantada 1012").kind, "broca")
        # O tipo vem do início do nome, não da embalagem
        self.assertEqual(parse_name("Resina Z350 XT Seringa 4g").kind, "resina")
        self.assertEqual(parse_name("Seringa Carpule com Refluxo").kind, "seringa carpule")
        self.assertEqual(parse_name("Anestésico Lidocaína 2%").kind, "anestesico")
        self.assertEqual(parse_name("Septanest 4% 1:100.000").kind, "anestesico")
        self.assertEqual(parse_name("Pinça Para Colagem De Bráquetes").kind, "pinca")
        self.assertEqual(parse_name("Protetor de Luz para Fotopolimerizador").kind, "")

    def test_context_rules(self):
        self.assertEqual(parse_name("Agulha Gengival 30G").numbers, {"g30"})
        self.assertEqual(parse_name("Agulha Gengival 0,4 x 25mm").numbers, {"g27", "25mm"})
        # Fora de agulha, "30g" continua sendo gramas
        self.assertEqual(parse_name("Alginato 30g").numbers, {"30g"})
        self.assertEqual(parse_name("Lima K 2ª Série 25mm").numbers, {"iso45a80", "25mm"})
        self.assertEqual(parse_name("Lima K Nº 45/80 25mm").numbers, {"iso45a80", "25mm"})
        self.assertEqual(parse_name("Lima K Nº25 21mm").numbers, {"iso25", "21mm"})
        # Vasoconstritor: 1:100.000 = 1:100 (abreviado pela Surya)
        self.assertEqual(parse_name("Anestésico Articaine 4% 1:100.000").numbers, {"4", "v100"})
        self.assertEqual(parse_name("Anestesico Articaine 4% 1:100").numbers, {"4", "v100"})
        self.assertIn("usp4", parse_name("Fio de Sutura Nylon 4.0").words)
        self.assertEqual(parse_name("Resina Fluida A2").variants, {"flow"})

    def test_normalize_numbers(self):
        self.assertIn("100000", normalize("Lidocaína 1:100.000").split())
        self.assertEqual(normalize("Gaze 7,5x7,5cm"), "gaze 7.5 x 7.5cm")
        self.assertIn("q50", normalize("Caixa com 50 tubetes").split())
        # "3% Cx 50" é a caixa com 50, não 3 caixas (kit)
        self.assertFalse(parse_name("Anestésico 3% Cx 50 - DFL").is_kit)
        self.assertTrue(parse_name("Luva Látex 10 Caixas - Medix").is_kit)

    def test_variation_not_confirmed(self):
        # MedSul lista configuráveis sem a cor/tamanho: no máximo "provável"
        for ref, cand in (
            ("Resina 3M Filtek Z350 Xt A1B - Solventum", "Resina Composta Filtek Z350 XT - 3M"),
            ("Luva De Procedimento De Látex Com Pó EX PEQUENO - Supermax", "Luva Látex Com Pó - Supermax"),
            ("Lima Manual K Nº25 21mm - Maillefer", "Lima Manual K-File Maillefer - Dentsply"),
        ):
            r = _score(ref, cand)
            self.assertLess(r.value, EXACT_THRESHOLD, r.reasons)
            self.assertGreaterEqual(r.value, PROBABLE_THRESHOLD, r.reasons)
            self.assertIn("variação (cor/tamanho/modelo) não informada", r.reasons)

    def test_spec_reasons(self):
        self.assertIn("numeração 25 × 15-40", _score("Lima K Nº25", "Lima K 1ª Série").reasons)
        self.assertIn("vasoconstritor 1:50.000 × 1:100.000",
                      _score("Anestésico Lidocaína 2% 1:50.000", "Anestésico Lidocaína 2% 1:100.000").reasons)

    def test_negated_facet_does_not_count(self):
        self.assertNotIn("material da luva", parse_name("Luva Cirúrgica Sem Látex").facets)


class LineBrandTests(unittest.TestCase):
    """A linha comercial indica a marca quando o nome não a traz."""

    def test_brand_from_line(self):
        r = _score("Resina Filtek Z350 XT A2", "Resina Filtek Z350 XT A2 - 3M")
        self.assertTrue(r.brand_match)
        # Dental Shop: o campo de marca traz a linha
        shop = score(parse_name("Resina Z350 XT A2 - 3M"), parse_name("Resina Z350 XT A2", "Z350 XT"))
        self.assertTrue(shop.brand_match)
        self.assertIn("ultradent", parse_name("Fotopolimerizador Valo Grand").brand_keys)

    def test_accessory_line_is_not_brand(self):
        self.assertEqual(parse_name("Ponteira para Valo - Maquira").brand_keys, {"maquira"})

    def test_new_aliases(self):
        self.assertTrue(_score("Resina Vittra APS - FGM", "Resina Vittra APS - Dentscare").brand_match)


class DentalQueryTests(unittest.TestCase):
    def test_alias_query(self):
        queries = build_queries("Boticão Adulto 18R - Golgran", "Golgran")
        self.assertEqual(queries[-1], "forceps adulto 18r")
        self.assertIn("dique borracha", build_queries("Lençol De Borracha - Madeitex", "Madeitex"))

    def test_no_alias(self):
        self.assertEqual(
            build_queries("Sonda Exploradora - ICE", "ICE"),
            ["Sonda Exploradora", "Sonda Exploradora ICE"],
        )


class KindFromCategoryTests(unittest.TestCase):
    def test_category_fills_kind(self):
        ref = parse_name("Resina Filtek Z350 XT A2 - 3M")
        cand = with_category(parse_name("Filtek Z350 XT A2 4g - 3M"), "Resinas Compostas")
        self.assertEqual(cand.kind, "resina")
        self.assertTrue(same_kind(ref, cand))

    def test_category_ignored_for_accessories(self):
        cand = with_category(
            parse_name("Protetor de Luz para Fotopolimerizador Radii"), "Fotopolimerizadores"
        )
        self.assertEqual(cand.kind, "")


if __name__ == "__main__":
    unittest.main()
