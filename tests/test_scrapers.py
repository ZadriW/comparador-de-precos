"""
Testes da leitura das respostas da Dental Paiva (SmartHint). Usam respostas
de exemplo no formato real (10/2026); não acessam a internet.

Rodar:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scrapers.dentalpaiva import DentalPaivaScraper  # noqa: E402

PAIVA_ITEM = {
    "Title": "Lima Manual K - Maillefer",
    "Price": 69.9,
    "SalePrice": 69.9,
    "BankSlipPrice": 66.4,
    "Availability": "in stock",
    "ProductId": "FWFPV",
    "Link": "//www.dentalpaivanovo.com/lima-manual-k-661854637cf33/",
    "ImageLink": "https://assets.sistemawbuy.com.br/lima.png",
    "Brand": "MAILLEFER",
    "Mpn": "2799988",
    "Sku": "N/A",
    "Description": "Embalagem com 6 unidades.",
    "AditionalFeatures": {"g:quantity": "1"},
    "Specifications": [{
        "sku": "N/A",
        "specificationId": "2799988",
        "availability": "in stock",
        "variations": [{"Name": "Gênero", "Value": "unisex"}],
        "changes": [
            {"valueDouble": 69.9, "name": "Price"},
            {"valueDouble": 69.9, "name": "SalePrice"},
            {"valueDouble": 66.4, "name": "BankSlipPrice"},
        ],
    }],
}


class DentalPaivaTests(unittest.TestCase):
    def setUp(self):
        self.scraper = DentalPaivaScraper()

    def test_parses_feed_item(self):
        [p] = self.scraper._parsear_produtos({"Products": [PAIVA_ITEM]})
        self.assertEqual(p.nome, "Lima Manual K - Maillefer")  # sem "unisex"
        self.assertEqual(p.variacao, "")
        self.assertEqual(p.sku, "2799988")
        self.assertEqual(p.preco_final, 69.9)
        self.assertEqual(p.preco_pix, 66.4)
        self.assertEqual(p.fonte, "Dental Paiva")
        self.assertEqual(p.url, "https://www.dentalpaivanovo.com/lima-manual-k-661854637cf33/")

    def test_real_variations_are_kept(self):
        item = dict(PAIVA_ITEM, Specifications=[
            {"sku": "A", "variations": [{"Name": "Gênero", "Value": "unisex"},
                                        {"Name": "Tamanho", "Value": "25mm"}], "changes": []},
            {"sku": "B", "variations": [{"Name": "Tamanho", "Value": "31mm"}], "changes": []},
        ])
        nomes = [p.nome for p in self.scraper._parsear_produtos({"Products": [item]})]
        self.assertEqual(nomes, ["Lima Manual K 25mm - Maillefer", "Lima Manual K 31mm - Maillefer"])

    def test_pix_not_below_price_is_ignored(self):
        item = dict(PAIVA_ITEM, BankSlipPrice=69.9, Specifications=[])
        [p] = self.scraper._parsear_produtos({"Products": [item]})
        self.assertIsNone(p.preco_pix)


if __name__ == "__main__":
    unittest.main()
