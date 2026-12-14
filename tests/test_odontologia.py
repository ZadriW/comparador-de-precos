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
    package_with_name,
    parse_name,
    parse_package,
    same_kind,
    score,
    score_package,
    share_quantities,
    with_category,
    with_description,
    with_package,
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
        # Surya chama o adesivo de colagem de "resina ortodôntica"
        ("Adesivo Ortodôntico 3M Transbond XT - Solventum",
         "Resina Ortodontica 3M Transbond XT - Solventum"),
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
        # Linhas Transbond diferentes
        ("Adesivo Ortodôntico 3M Transbond XT - Solventum",
         "Adesivo Ortodontico 3M Transbond Plus Color Change - Solventum"),
        ("Adesivo Ortodôntico 3M Transbond XT - Solventum",
         "Resina Ortodontica 3M Transbond Supreme LV - Solventum"),
        # Resina comum continua outro tipo de produto
        ("Adesivo Ortodôntico 3M Transbond XT - Solventum", "Resina 3M Filtek Z350 XT - Solventum"),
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


class NameDescriptionTests(unittest.TestCase):
    """
    Caso SKU 140915 (Lima Reciprocante V FILE Niti - TDK, embalagem com 6):
    a Paiva vende a "Lima Reciprocante V-File (C/6 Unidades) - Tdk", com a
    quantidade no nome e o "NiTi" só na descrição.
    """

    OM_NAME = "Lima Reciprocante V FILE Niti 25/ 025MM - TDK"
    OM_PKG = "Embalagem com 6 unidades."
    OM_DETAILS = "Marca: TDK. Modelo: V-File. Material: Níquel-Titânio (NiTi). Uso: Mecanizado."

    def _score(self, nome: str, marca: str = "", descricao: str = ""):
        ref_name = parse_name(self.OM_NAME, "TDK")
        ref_pkg = package_with_name(ref_name, parse_package(self.OM_PKG))
        ref = with_description(with_package(ref_name, ref_pkg), self.OM_DETAILS)
        name_sig = with_description(parse_name(nome, marca or None), descricao)
        cand_pkg = package_with_name(name_sig, parse_package(descricao))
        cand = with_package(name_sig, cand_pkg, ref.is_kit)
        ref, cand = share_quantities(ref, ref_pkg, cand, cand_pkg)
        ms = score(ref, cand)
        factor, reasons, _ = score_package(ref_pkg, cand_pkg, ref.is_kit, cand.is_kit)
        return round(ms.value * factor, 3), ms.reasons + reasons, ms

    def test_paiva_vfile_6(self):
        value, reasons, ms = self._score(
            "Lima Reciprocante V-File (C/6 Unidades) - Tdk", "TDK",
            "A Lima Reciprocante V-FILE da TDK É utilizada em sistemas de movimento "
            "reciprocante.CaracterísticasLimas estéreis;Flexíveis;Com núcleo em NiTi;",
        )
        self.assertGreaterEqual(value, PROBABLE_THRESHOLD, reasons)
        self.assertFalse(ms.conflict, reasons)
        self.assertIn("niti confirmado(s) pela descrição", reasons)
        self.assertIn("mesma embalagem", reasons)

    def test_other_files_are_not_vfile_6(self):
        for nome in (
            "Lima Reciprocante V-File (C/3 Unidades) - TDK",
            "Lima Reciprocante W-File (C/3 Unidades) - TDK",
            "Lima Reciprocante V+File (C/6 Unidades) - TDK",
            "Lima Reciprocante W+ File Sortida 25mm - AllPrime Select",
        ):
            value, reasons, _ = self._score(nome)
            self.assertLess(value, PROBABLE_THRESHOLD, (nome, reasons))

    def test_distributor_brand(self):
        # Surya: TDK no nome, Eurodonto (distribuidora) como marca
        value, reasons, ms = self._score("Limas Reciprocantes V-File TDK - Eurodonto", "Eurodonto")
        self.assertTrue(ms.brand_match, reasons)
        self.assertGreaterEqual(value, PROBABLE_THRESHOLD, reasons)
        # MedSul: quantidade na descrição, tamanho no nome
        value, reasons, ms = self._score(
            "Lima Reciprocante 25mm V-File - Eurodonto", descricao="Embalagem com 6 unidades."
        )
        self.assertTrue(ms.brand_match, reasons)

    def test_letter_lines(self):
        self.assertIn("vfile", parse_name("Lima Reciprocante V FILE Niti").words)
        self.assertIn("vfile", parse_name("Lima Reciprocante V-File").words)
        self.assertIn("vplusfile", parse_name("Lima Reciprocante V+File").words)
        self.assertIn("wplusfile", parse_name("Lima Reciprocante W+ File").words)
        # "+" colado à letra não é combo; "Resina + Discos" continua sendo
        self.assertFalse(parse_name("Lima Reciprocante V+File").is_combo)
        self.assertTrue(parse_name("Resina Z350 + Discos").is_combo)
        self.assertEqual(
            build_queries("Lima Reciprocante V FILE Niti - TDK", "TDK")[0],
            "Lima Reciprocante V-FILE Niti",
        )
        # R25 de lima reciprocante = Nº25
        self.assertIn("iso25", parse_name("Lima Reciprocante V-FILE Blister c/ 6 R25 25MM").numbers)

    def test_quantity_is_not_a_measure(self):
        r = _score("Lima Reciprocante V-File Nº25 25mm", "Lima Reciprocante V-File c/ 6 unidades")
        self.assertNotIn("medidas/números diferentes", r.reasons)
        self.assertIn("quantidade 3 un. × 6 un.",
                      _score("Luva c/ 6 unidades", "Luva c/ 3 unidades").reasons)

    def test_description_only_confirms(self):
        # Atributos negados ou divergentes na descrição não confirmam
        self.assertEqual(
            with_description(parse_name("Luva Cirúrgica"), "Luva livre de látex, de nitrilo").described,
            {"material da luva": {"nitrilo"}},
        )
        cand = with_description(parse_name("Luva Cirúrgica"), "Disponível em látex e nitrilo")
        self.assertNotIn("latex confirmado(s) pela descrição",
                         score(parse_name("Luva Cirúrgica Látex"), cand).reasons)
        # A descrição não cria conflito: só o nome
        cand = with_description(parse_name("Luva Cirúrgica"), "Luva de nitrilo")
        self.assertFalse(score(parse_name("Luva Cirúrgica Látex"), cand).conflict)

    def test_unlisted_letter_file_and_kinematics(self):
        # Surya: "X-File" (rotatória) não é a V+File (reciprocante)
        r = _score("Lima Reciprocante V+File 25 25mm - TDK", "Limas Rotatorias X-File TDK - Eurodonto")
        self.assertTrue(r.conflict, r.reasons)
        self.assertLess(r.value, PROBABLE_THRESHOLD, r.reasons)
        self.assertIn("reciprocante × rotatoria", r.reasons)

    def test_description_confirms_the_same_word(self):
        # Descrição com "Flexofile" não confirma uma Lima K-File
        ref = parse_name("Lima Manual K Nº25 21mm - Maillefer")
        cand = with_description(
            parse_name("Lima 1ª Série Nº 25 21mm - Dentsply"), "Lima K-Flexofile de aço inoxidável"
        )
        self.assertFalse(any("confirmado" in r and "kfile" in r for r in score(ref, cand).reasons))

    def test_missing_measure_is_not_exact(self):
        r = _score("Cone de Guta Percha Bassi 35.05 - EASY", "Cone de Guta Percha Bassi com 60 unidades - Easy")
        self.assertLess(r.value, EXACT_THRESHOLD, r.reasons)

    def test_package_from_name(self):
        sig = parse_name("Lima Reciprocante V-File (C/6 Unidades)")
        pkg = package_with_name(sig, None)
        self.assertEqual((pkg.count, pkg.unit, pkg.is_kit), (6, "unidade", False))
        # Descrição com embalagem prevalece
        pkg = package_with_name(sig, parse_package("Embalagem com 1 blister."))
        self.assertNotEqual(pkg.count, 6)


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
