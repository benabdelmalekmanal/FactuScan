"""Mesure exploratoire sur les deux exemples de démonstration du projet."""

from datetime import date
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

import pymupdf
from PIL import Image, ImageDraw, ImageFilter

from backend.services.extraction_facture import extraire_facture

DOSSIER = Path(__file__).resolve().parent
REFERENCES = {
    "DEMO-101.pdf": ("Atelier Horizon", "DEMO-101", date(2026, 11, 26), 12450),
    "DEMO-202.png": ("Papeterie du Lac", "DEMO-202", date(2026, 11, 27), 8640),
}
CHAMPS = ("fournisseur", "numero", "date", "montant_centimes")
VARIANTES = ("Propre", "Rotation 5°", "Flou (rayon 2)", "Bruit (1 %)", "Basse résolution (÷3)")


def image_document(chemin):
    if chemin.suffix == ".pdf":
        with pymupdf.open(chemin) as document:
            pixels = document[0].get_pixmap(matrix=pymupdf.Matrix(2.5, 2.5))
            return Image.frombytes("RGB", (pixels.width, pixels.height), pixels.samples)
    with Image.open(chemin) as image:
        return image.convert("RGB")


def variantes(image):
    yield image.copy()
    yield image.rotate(5, resample=Image.Resampling.BICUBIC, expand=True, fillcolor="white")
    yield image.filter(ImageFilter.GaussianBlur(2))
    bruit = image.copy()
    dessin = ImageDraw.Draw(bruit)
    aleatoire = Random(2026)
    for position in aleatoire.sample(range(image.width * image.height), image.width * image.height // 100):
        dessin.point((position % image.width, position // image.width), fill=aleatoire.choice(("black", "white")))
    yield bruit
    yield image.resize((image.width // 3, image.height // 3), Image.Resampling.LANCZOS)


def evaluer():
    resultats = [[] for _ in VARIANTES]
    with TemporaryDirectory() as dossier:
        for nom, attendus in REFERENCES.items():
            with image_document(DOSSIER / "demonstration" / nom) as image:
                for index, variante in enumerate(variantes(image)):
                    with variante:
                        fichier = Path(dossier) / f"partie-{index}.png"
                        variante.save(fichier)
                    resultat = extraire_facture(fichier)
                    if resultat.erreur:
                        raise RuntimeError(f"{nom} / {VARIANTES[index]} : {resultat.erreur}")
                    resultats[index].append(tuple(resultat.champs[champ] == attendu
                                                  for champ, attendu in zip(CHAMPS, attendus)))
    return resultats


def main():
    resultats = evaluer()
    print("| Variante | Fournisseur | Numéro | Date | TTC | Factures entièrement justes |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    graphique = Image.new("RGB", (840, 340), "white")
    dessin = ImageDraw.Draw(graphique)
    dessin.text((24, 22), "Exactitude OCR par variante (sur 8 champs)", fill="#172533", font_size=22)
    for index, (variante, lignes) in enumerate(zip(VARIANTES, resultats)):
        comptes = [sum(colonne) for colonne in zip(*lignes)]
        complet = sum(all(ligne) for ligne in lignes)
        valeurs = " | ".join(f"{score}/{len(lignes)}" for score in (*comptes, complet))
        print(f"| {variante} | {valeurs} |")
        y = 76 + 48 * index
        nombre = sum(comptes)
        maximum = len(lignes) * len(CHAMPS)
        dessin.text((24, y + 3), variante, fill="#172533", font_size=16)
        dessin.rectangle((240, y, 720, y + 25), fill="#e5edf3")
        if nombre:
            dessin.rectangle((240, y, 240 + 480 * nombre / maximum, y + 25), fill="#196896")
        dessin.text((735, y + 3), f"{nombre}/{maximum}", fill="#172533", font_size=16)
    graphique.save(DOSSIER / "evaluation-ocr.png")


if __name__ == "__main__":
    main()
