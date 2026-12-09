import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pymupdf
from PIL import Image

from backend.services.extraction_facture import analyser_texte, extraire_facture, lire_centimes


class ExtractionFactureTests(unittest.TestCase):
    def test_montant_suisse_et_separateurs_incoherents(self):
        self.assertEqual(lire_centimes("CHF 1’234.50"), 123450)
        self.assertEqual(lire_centimes("CHF 1'234'567.50"), 123456750)
        self.assertIsNone(lire_centimes("1'234,567.50"))

    def test_libelles_et_montant_ttc(self):
        champs = analyser_texte(
            "Atelier Horizon SARL\nN° de facture : FAC-42\n"
            "Date d’émission : 22 novembre 2026\nTotal HT : 1 000,00\n"
            "Total TTC : 1 234,50 EUR"
        )
        self.assertEqual(champs, {
            "numero": "FAC-42",
            "fournisseur": "Atelier Horizon SARL",
            "date": date(2026, 11, 22),
            "montant_centimes": 123450,
        })

    def test_valeurs_absentes_ou_contradictoires(self):
        champs = analyser_texte(
            "Client : Horizon SARL\nDate échéance : 22/11/2026\n"
            "Total TTC : 10,00\nTotal TTC : 20,00"
        )
        self.assertTrue(all(valeur is None for valeur in champs.values()))

    def test_pdf_texte_sans_tesseract(self):
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "facture.pdf"
            with pymupdf.open() as pdf:
                page = pdf.new_page()
                page.insert_text((30, 60), "Fournisseur : Atelier Horizon\nFacture N. : FAC-42\n"
                                 "Date : 22/11/2026\nTotal TTC : 10,00 EUR")
                pdf.save(chemin)
            with patch.dict("os.environ", {"FACTUSCAN_TESSERACT": "inexistant.exe"}):
                extraction = extraire_facture(chemin)
            self.assertIsNone(extraction.erreur)
            self.assertEqual(extraction.champs["montant_centimes"], 1000)

    def test_image_avec_executable_inaccessible(self):
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "facture.png"
            Image.new("RGB", (60, 60), "white").save(chemin)
            with patch.dict("os.environ", {"FACTUSCAN_TESSERACT": str(chemin.with_suffix(".exe"))}):
                extraction = extraire_facture(chemin)
            self.assertIn("Tesseract", extraction.erreur)
            self.assertTrue(all(valeur is None for valeur in extraction.champs.values()))
