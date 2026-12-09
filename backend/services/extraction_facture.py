import logging
import os
import re
import shutil
import subprocess
import unicodedata
from collections import defaultdict
from csv import DictReader, QUOTE_NONE
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from time import monotonic

import pymupdf
from PIL import Image, ImageOps

logger = logging.getLogger(__name__)
MAX_PAGES = 10
CHAMPS = ("numero", "fournisseur", "date", "montant_centimes")
CHAMPS_FISCAUX = ("ice", "ht_centimes", "tva_centimes")
MOIS = "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split()


@dataclass
class Extraction:
    champs: dict
    erreur: str | None = None
    confiance_ocr: dict[str, int] = field(default_factory=dict)


class ErreurOCR(RuntimeError):
    pass


def normaliser(texte: str) -> str:
    return "".join(
        caractere for caractere in unicodedata.normalize("NFD", texte)
        if not unicodedata.combining(caractere)
    )


def valeurs_libelle(lignes: list[str], libelle: str):
    for index, ligne in enumerate(lignes):
        match = re.match(rf"(?:{libelle})\s*(?:[:=–-]\s*)?(.*)$", normaliser(ligne), re.I)
        if match:
            yield (ligne[match.start(1):].strip()
                   or (lignes[index + 1] if index + 1 < len(lignes) else ""))


def valeur_unique(valeurs) -> object | None:
    distinctes = set(valeur for valeur in valeurs if valeur is not None)
    return next(iter(distinctes)) if len(distinctes) == 1 else None


def lire_date(texte: str) -> date | None:
    texte = normaliser(texte).lower()
    mois = re.search(r"\b(\d{1,2})\s+(" + "|".join(MOIS) + r")\s+(\d{4})\b", texte)
    if mois:
        jour, nom, annee = mois.groups()
        texte = f"{jour}/{MOIS.index(nom) + 1}/{annee}"
    chiffres = re.search(r"\b(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4})\b", texte)
    if chiffres:
        valeur = re.sub(r"[-.]", "/", chiffres.group())
        for format_date in ("%Y/%m/%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(valeur, format_date).date()
            except ValueError:
                continue
    return None


def lire_centimes(texte: str) -> int | None:
    valeur = re.fullmatch(
        r"\s*(?:EUR|MAD|USD|CHF|DH|[€$])?\s*(-?\d[\d ,.'’\u00a0\u202f]*)"
        r"\s*(?:EUR|MAD|USD|CHF|DH|[€$])?\s*", texte, re.I,
    )
    if not valeur:
        return None
    nombre = re.sub(r"\s+", "", valeur[1])
    decimal = re.search(r"[.,](\d{1,2})$", nombre)
    entier = nombre[:decimal.start()] if decimal else nombre
    if not re.fullmatch(r"-?(?:\d+|\d{1,3}(?P<separateur>[.,'’])\d{3}(?:(?P=separateur)\d{3})*)", entier):
        return None
    entier = re.sub(r"[.,'’]", "", entier)
    if len(entier.lstrip("-")) > 10:
        return None
    fraction = decimal[1] if decimal else "00"
    return int(Decimal(f"{entier}.{fraction}") * 100)


def analyser_texte(texte: str) -> dict:
    lignes = [ligne.strip() for ligne in unicodedata.normalize("NFC", texte).splitlines() if ligne.strip()]
    numeros = valeurs_libelle(
        lignes, r"(?:facture\s+n(?:[°ºo.]|umero)?|(?:n(?:[°ºo.]|umero)\s+(?:(?:de|du)\s+(?:la\s+)?)?facture)|invoice\s*(?:number|no\.?|#)|facture(?=\s*[:#]))(?:\s*#)?(?=\s|[:=–-]|$)"
    )
    numero = valeur_unique(
        valeur for valeur in numeros
        if re.fullmatch(r"(?=[\w./-]*\d)[\w][\w./-]{0,99}", valeur)
    )
    fournisseurs = list(valeurs_libelle(
        lignes, r"(?:fournisseur|vendeur|emetteur|supplier|vendor)(?=\s|[:=–-]|$)"
    ))
    fournisseur = valeur_unique(
        valeur for valeur in fournisseurs
        if len(valeur) <= 255 and re.search(r"[A-Za-zÀ-ÿ]", valeur)
        and not re.match(r"(?:date|facture|client|total|adresse|ice)\b", normaliser(valeur), re.I)
    )
    if not fournisseurs:
        entete = []
        for ligne in lignes[:5]:
            if re.search(r"\b(?:client|bill to|acheteur|destinataire)\b", normaliser(ligne), re.I):
                break
            entete.append(ligne)
        fournisseur = valeur_unique(
            ligne for ligne in entete if len(ligne) <= 255
            and re.fullmatch(r"[\w &.,'’()/-]+\s+(?:SARL(?:\s+AU)?|SASU?|SA|EURL|SNC|Ltd|LLC)", ligne, re.I)
        )
    date_facture = valeur_unique(
        lire_date(valeur) for valeur in valeurs_libelle(
            lignes, r"(?:date\s+(?:(?:de|du)\s+(?:la\s+)?)?(?:facture|facturation|emission)|date\s+d['’]emission|invoice\s+date|date(?=\s*[:=]|\s+\d))(?=\s|[:=–-]|$)"
        )
    )
    montant = None
    for libelle in (
        r"(?:(?:montant\s+)?total\s*\(?T\.?T\.?C\.?\)?|montant\s+TTC)(?=\s|[:=–-]|$)",
        r"(?:net\s+a\s+payer|(?:total|montant)\s+a\s+payer|grand\s+total|amount\s+due|total\s+due)(?=\s|[:=–-]|$)",
        r"total(?=\s*[:=]|\s+(?:[€$]|\d))",
    ):
        candidats = {centimes for valeur in valeurs_libelle(lignes, libelle)
                     if (centimes := lire_centimes(valeur)) is not None}
        if candidats:
            montant = valeur_unique(candidats)
            break
    return dict(zip(CHAMPS, (numero, fournisseur, date_facture, montant)))


def analyser_fiscalite(texte: str) -> dict:
    lignes = [ligne.strip() for ligne in texte.splitlines() if ligne.strip()]
    montants = []
    for libelle in (
        r"(?:(?:montant|total|sous-total)\s+)?(?:HT|hors\s+taxes)(?=\s|[:=–-]|$)",
        r"(?:(?:total|montant)\s+)?T\.?V\.?A\.?(?:\s*\(?\d+(?:[.,]\d+)?\s*%\)?)?(?=\s|[:=–-]|$)",
    ):
        montants.append(valeur_unique(lire_centimes(valeur) for valeur in valeurs_libelle(lignes, libelle)))
    ice = valeur_unique(
        re.sub(r"\s+", "", valeur)
        for valeur in valeurs_libelle(lignes, r"I\.?C\.?E\.?(?=\s|[:=–-]|$)")
        if re.fullmatch(r"[0-9\s]{1,32}", valeur)
    )
    return dict(zip(CHAMPS_FISCAUX, (ice, *montants)))


def lire_image(png: bytes, limite: float) -> list[tuple[str, float]]:
    configure = os.environ.get("FACTUSCAN_TESSERACT")
    executable = configure or shutil.which("tesseract")
    if not executable:
        chemin = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Tesseract-OCR" / "tesseract.exe"
        if chemin.is_file():
            executable = str(chemin)
    if not executable:
        raise ErreurOCR("Tesseract est introuvable. Installe-le ou configure FACTUSCAN_TESSERACT.")
    delai = limite - monotonic()
    if delai <= 0:
        raise TimeoutError
    langues = os.environ.get("FACTUSCAN_OCR_LANG", "fra+eng")
    dossier_modeles = Path(__file__).resolve().parents[2] / "data" / "tessdata"
    modeles = ["--tessdata-dir", str(dossier_modeles)] if dossier_modeles.is_dir() else []
    try:
        resultat = subprocess.run(
            [executable, "stdin", "stdout", *modeles, "-l", langues, "--psm", "6",
             "-c", "tessedit_create_tsv=1"],
            input=png, capture_output=True, timeout=min(20, delai),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as exc:
        raise ErreurOCR("Tesseract n’a pas pu démarrer. Vérifie FACTUSCAN_TESSERACT.") from exc
    if resultat.returncode != 0 or b"Failed loading language" in resultat.stderr:
        logger.warning("Tesseract a échoué (code %s)", resultat.returncode)
        raise ErreurOCR("L’OCR a échoué. Vérifie les langues installées dans Tesseract.")
    lignes = defaultdict(list)
    tsv = resultat.stdout.decode("utf-8", errors="replace")
    lecteur = DictReader(tsv.splitlines(), delimiter="\t", quoting=QUOTE_NONE)
    colonnes_position = ("page_num", "block_num", "par_num", "line_num")
    if not {"level", "text", "conf", *colonnes_position}.issubset(lecteur.fieldnames or ()):
        raise ErreurOCR("Tesseract a renvoyé un format de reconnaissance inattendu.")
    for ligne in lecteur:
        if ligne["level"] == "5" and ligne["text"]:
            position = tuple(ligne[nom] for nom in colonnes_position)
            lignes[position].append((ligne["text"], float(ligne["conf"])))
    return [(" ".join(mot for mot, _ in mots), min(score for _, score in mots))
            for mots in lignes.values()]


def scores_champs(champs: dict, pages_ocr: list[list[tuple[str, float]]]) -> dict[str, int]:
    scores = {}
    for page in pages_ocr:
        for index, (ligne, score) in enumerate(page):
            candidats = {**analyser_texte(ligne), **analyser_fiscalite(ligne)}
            fenetre = page[index:index + 2]
            texte = "\n".join(texte for texte, _ in fenetre)
            associes = {**analyser_texte(texte), **analyser_fiscalite(texte)}
            for nom, valeur in champs.items():
                if valeur is None:
                    continue
                if candidats[nom] == valeur:
                    note = score
                elif associes[nom] == valeur:
                    note = min(confiance for _, confiance in fenetre)
                else:
                    continue
                scores[nom] = max(scores.get(nom, 0), round(note))
    return scores


def extraire_facture(chemin: Path) -> Extraction:
    textes = []
    pages_ocr = []
    erreur = None
    limite = monotonic() + 45
    try:
        if chemin.suffix.lower() == ".pdf":
            with pymupdf.open(chemin) as pdf:
                for page in pdf.pages(0, min(len(pdf), MAX_PAGES)):
                    texte = page.get_text(sort=True)
                    textes.append(texte)
                    surface = max(page.rect.get_area(), 1)
                    page_scanee = len(re.findall(r"\w", texte)) < 40 or (
                        not all(valeur is not None for valeur in analyser_texte(texte).values())
                        and any(pymupdf.Rect(image["bbox"]).get_area() >= surface * .45
                                for image in page.get_image_info())
                    )
                    if page_scanee:
                        zoom = min(3, (12_000_000 / surface) ** .5)
                        image = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY)
                        try:
                            lignes = lire_image(image.tobytes("png"), limite)
                            pages_ocr.append(lignes)
                            textes.append("\n".join(texte for texte, _ in lignes))
                        except ErreurOCR as exc:
                            erreur = str(exc)
                            # Continuer la lecture des couches texte sur les autres pages.
                if len(pdf) > MAX_PAGES and erreur is None:
                    erreur = f"Seules les {MAX_PAGES} premières pages ont été analysées."
        else:
            with Image.open(chemin) as image:
                image = ImageOps.exif_transpose(image).convert("RGB")
                image.thumbnail((3500, 3500))
                buffer = BytesIO()
                image.save(buffer, "PNG")
                lignes = lire_image(buffer.getvalue(), limite)
                pages_ocr.append(lignes)
                textes.append("\n".join(texte for texte, _ in lignes))
    except (subprocess.TimeoutExpired, TimeoutError):
        erreur = "Le délai maximal de reconnaissance a été dépassé."
    except ErreurOCR as exc:
        erreur = str(exc)
    except (OSError, RuntimeError, ValueError):
        logger.exception("Impossible de lire le document pour l’extraction")
        erreur = "Le document n’a pas pu être analysé."
    texte = "\n".join(textes)
    champs = {**analyser_texte(texte), **analyser_fiscalite(texte)}
    if not erreur and not any(texte.strip() for texte in textes):
        erreur = "Aucun texte lisible n’a été détecté."
    return Extraction(champs, erreur, scores_champs(champs, pages_ocr))
