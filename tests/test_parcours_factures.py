import csv
from contextlib import closing
import io
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zipfile import ZipFile

from PIL import Image
import pymupdf

RACINE = Path(__file__).resolve().parents[1]
DEMOS = RACINE / "docs" / "demonstration"
LANCER_SERVEUR = """
import sys
from threading import Thread
import uvicorn

serveur = uvicorn.Server(uvicorn.Config("main:app", port=int(sys.argv[1]), log_level="error"))

def attendre_arret():
    sys.stdin.buffer.read(1)
    serveur.should_exit = True

Thread(target=attendre_arret, daemon=True).start()
serveur.run()
"""


class ParcoursFacturesTests(unittest.TestCase):
    def setUp(self):
        self.dossier = Path(self.enterContext(TemporaryDirectory()))
        self.db = self.dossier / "factuscan.sqlite3"
        self.uploads = self.dossier / "uploads"
        self.serveur = None
        self.addCleanup(self.arreter)

    def demarrer(self):
        with socket.socket() as port:
            port.bind(("127.0.0.1", 0))
            numero = port.getsockname()[1]
        self.url = f"http://127.0.0.1:{numero}"
        self.serveur = subprocess.Popen(
            [sys.executable, "-c", LANCER_SERVEUR, str(numero)],
            cwd=RACINE, stdin=subprocess.PIPE,
            env={**os.environ, "FACTUSCAN_DB_PATH": str(self.db), "FACTUSCAN_UPLOADS_PATH": str(self.uploads)},
        )
        limite = monotonic() + 15
        while monotonic() < limite and self.serveur.poll() is None:
            try:
                self.requete("/api/dashboard")
                return
            except (URLError, TimeoutError):
                sleep(.1)
        self.fail("Le serveur de test n’a pas démarré.")

    def arreter(self):
        if self.serveur is not None:
            self.serveur.stdin.close()
            self.serveur.wait(timeout=10)
            self.serveur = None

    def requete(self, chemin, methode="GET", corps=None, type_contenu=None, statut=200):
        entetes = {"Content-Type": type_contenu} if type_contenu else {}
        if isinstance(corps, dict):
            corps = json.dumps(corps).encode()
            entetes["Content-Type"] = "application/json"
        try:
            reponse = urlopen(Request(self.url + chemin, corps, entetes, method=methode), timeout=65)
        except HTTPError as erreur:
            reponse = erreur
        with reponse:
            contenu = reponse.read()
            self.assertEqual(reponse.code, statut, contenu[:300])
            if reponse.headers.get_content_type() == "application/json":
                return json.loads(contenu)
            return contenu

    def importer(self, nom, contenu, statut=201):
        limite = "FactuScanIntegration"
        corps = (f'--{limite}\r\nContent-Disposition: form-data; name="fichier"; filename="{nom}"\r\n'
                 f'Content-Type: application/octet-stream\r\n\r\n').encode() + contenu
        corps += f"\r\n--{limite}--\r\n".encode()
        return self.requete("/api/factures/importer", "POST", corps,
                            f"multipart/form-data; boundary={limite}", statut)

    def test_import_ocr_correction_validation_exports_redemarrage_suppression(self):
        self.demarrer()
        self.assertEqual(self.requete("/api/sante"), {"application": "FactuScan", "statut": "ok"})
        pdf = (DEMOS / "DEMO-101.pdf").read_bytes()
        png = (DEMOS / "DEMO-202.png").read_bytes()
        jpg = io.BytesIO()
        with Image.open(io.BytesIO(png)) as image:
            image.convert("RGB").save(jpg, "JPEG", quality=90)
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_image(page.rect, stream=png)
            scan = document.tobytes()

        imports = (
            ("demonstration.pdf", pdf, "DEMO-101", "Atelier Horizon", "2026-11-26", "124.50"),
            ("demonstration.png", png, "DEMO-202", "Papeterie du Lac", "2026-11-27", "86.40"),
            ("demonstration.jpg", jpg.getvalue(), "DEMO-202", "Papeterie du Lac", "2026-11-27", "86.40"),
            ("scan.pdf", scan, "DEMO-202", "Papeterie du Lac", "2026-11-27", "86.40"),
        )
        ids = []
        for nom, contenu, numero, fournisseur, date, montant in imports:
            with self.subTest(nom=nom):
                facture = self.importer(nom, contenu)
                self.assertEqual([facture[cle] for cle in ("numero", "fournisseur", "date", "montant")],
                                 [numero, fournisseur, date, montant])
                self.assertIsNone(facture["message_extraction"])
                if nom == "demonstration.pdf":
                    self.assertIsNone(facture["confiance_ocr"])
                else:
                    self.assertTrue(0 <= facture["confiance_ocr"]["numero"] <= 100)
                self.assertEqual(facture["statut"], "en_attente")
                ids.append(facture["id"])
        self.importer("invalide.png", b"invalide", statut=422)
        self.importer("invalide.txt", pdf, statut=415)
        self.importer("vide.pdf", b"", statut=422)
        self.assertEqual(len(self.requete("/api/factures")), 4)
        self.assertEqual(self.requete("/api/dashboard")["statistiques"]["en_attente"], 4)
        endpoint = f"/api/factures/{ids[0]}"
        self.assertEqual(self.requete(endpoint + "/original"), pdf)
        correction = {"numero": "DEMO-101-B", "fournisseur": "Atelier Horizon Révisé",
                      "date": "2026-11-26", "montant": "125.50"}
        incomplete = {**correction, "fournisseur": None}
        self.requete(endpoint + "/validation", "PUT", incomplete, statut=422)
        self.requete(endpoint + "/validation", "PUT", {**correction, "montant": "1.234"}, statut=422)
        facture = self.requete(endpoint + "/informations", "PUT", incomplete)
        self.assertEqual(facture["statut"], "en_attente")
        self.assertIsNone(facture["fournisseur"])
        facture = self.requete(endpoint + "/extraction", "POST")
        self.assertEqual(facture["fournisseur"], "Atelier Horizon")
        self.assertEqual(facture["numero"], "DEMO-101-B")
        validee = self.requete(endpoint + "/validation", "PUT", correction)
        self.assertEqual(validee["statut"], "traitee")
        self.assertEqual(self.requete(endpoint + "/extraction", "POST"), validee)
        self.assertEqual(self.requete("/api/dashboard")["statistiques"],
                         {"total": 4, "traitee": 1, "en_attente": 3, "erreur": 0})

        self.arreter()
        self.demarrer()
        self.assertEqual(self.requete(endpoint), validee)
        self.assertEqual(self.requete(endpoint + "/original"), pdf)
        texte = self.requete("/api/factures/export/csv").decode("utf-8-sig")
        csv_lignes = list(csv.DictReader(io.StringIO(texte), delimiter=";"))
        self.assertEqual(len(csv_lignes), 4)
        self.assertEqual(csv_lignes[-1]["Fournisseur"], correction["fournisseur"])
        self.assertEqual(csv_lignes[-1]["Montant"], "125,50")
        with ZipFile(io.BytesIO(self.requete("/api/factures/export/xlsx"))) as archive:
            self.assertIsNone(archive.testzip())
            feuille = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        cellules = {element.attrib["r"]: "".join(element.itertext()) for element in feuille.findall(".//{*}c")}
        self.assertEqual(cellules["B5"], correction["fournisseur"])
        self.assertEqual(cellules["D5"], "125.50")
        self.assertEqual(cellules["E5"], "Traitée")
        self.requete(endpoint, "DELETE", statut=204)
        self.requete(endpoint, statut=404)
        self.assertEqual(len(list(self.uploads.iterdir())), 3)
        self.assertEqual(self.requete("/api/dashboard")["statistiques"]["total"], 3)
        self.arreter()
        self.demarrer()
        self.requete(endpoint, statut=404)
        with closing(sqlite3.connect(self.db)) as connexion:
            self.assertEqual(connexion.execute("PRAGMA integrity_check").fetchone(), ("ok",))

    def test_migration_ancienne_base_et_identifiants(self):
        with closing(sqlite3.connect(self.db)) as connexion, connexion:
            connexion.execute("""
                CREATE TABLE factures (id INTEGER PRIMARY KEY, numero VARCHAR NOT NULL,
                fournisseur VARCHAR NOT NULL, date DATE NOT NULL, montant_centimes INTEGER NOT NULL,
                statut VARCHAR NOT NULL, nom_fichier VARCHAR NOT NULL)
            """)
            connexion.execute("""
                INSERT INTO factures VALUES (17, 'A-17', 'Atelier', '2026-11-26', 1002, 'traitee', 'ancien.pdf')
            """)
        self.demarrer()
        ancienne = self.requete("/api/factures/17")
        self.assertEqual((ancienne["numero"], ancienne["montant"], ancienne["statut"], ancienne["fichier_importe"]),
                         ("A-17", "10.02", "traitee", False))
        self.requete("/api/factures/17", "DELETE", statut=204)
        facture = self.importer("nouveau.pdf", (DEMOS / "DEMO-101.pdf").read_bytes())
        self.assertGreater(facture["id"], 17)

    def test_controles_fiscaux_doublon_historique_et_export_filtre(self):
        self.demarrer()
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((50, 70), "Fournisseur : Atelier Horizon\nFacture N. : FAC-15\n"
                             "Date : 26/11/2026\nICE : 001234567890123\n"
                             "Total HT : 100,00\nTVA 20 % : 20,00\nTotal TTC : 121,00")
            pdf = document.tobytes()
        facture = self.importer("fiscale.pdf", pdf)
        self.assertEqual((facture["ice"], facture["montant_ht"], facture["montant_tva"]),
                         ("001234567890123", "100.00", "20.00"))
        self.assertIn("HT + TVA", facture["anomalies"][0])
        url = f"/api/factures/{facture['id']}"
        saisie = {cle: facture[cle] for cle in ("numero", "fournisseur", "date", "montant", "ice",
                                                 "montant_ht", "montant_tva")}
        self.requete(url + "/validation", "PUT", saisie, statut=409)
        self.assertEqual(self.requete(url + "/historique"), [])
        saisie["montant"] = "120.01"
        self.requete(url + "/validation", "PUT", {**saisie, "ice": "123", "date": "1999-12-31"},
                     statut=409)
        validee = self.requete(url + "/validation", "PUT", saisie)
        self.assertEqual(validee["statut"], "traitee")
        correction = self.requete(url + "/historique")[0]["changements"]
        self.assertEqual(correction["montant"], {"avant": "121.00", "apres": "120.01"})
        doublon = self.importer("doublon.pdf", pdf)
        self.assertTrue(any("déjà" in anomalie for anomalie in doublon["anomalies"]))
        self.requete(f"/api/factures/{doublon['id']}/validation", "PUT",
                     {**saisie, "numero": "fac-15", "fournisseur": "ATELIER  HORIZON"}, statut=409)
        lignes = list(csv.DictReader(io.StringIO(self.requete(
            "/api/factures/export/csv?validees=true").decode("utf-8-sig")), delimiter=";"))
        self.assertEqual([ligne["ICE"] for ligne in lignes], ["001234567890123"])
        with ZipFile(io.BytesIO(self.requete("/api/factures/export/xlsx?validees=true"))) as archive:
            feuille = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        ice = feuille.find(".//{*}c[@r='G2']")
        self.assertEqual((ice.attrib["t"], "".join(ice.itertext())), ("inlineStr", "001234567890123"))
        self.arreter()
        self.demarrer()
        self.assertEqual(self.requete(url + "/historique")[0]["changements"], correction)
