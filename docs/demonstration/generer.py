"""Génère deux factures fictives à importer dans FactuScan."""

from pathlib import Path

import pymupdf


def creer_facture(dossier: Path, reference: str, fournisseur: str, date: str, montant: str, extension: str):
    chemin = dossier / f"{reference}.{extension}"
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((55, 75), "FACTURE DE DEMONSTRATION", fontsize=24)
        texte = (f"Fournisseur : {fournisseur}\nFacture No : {reference}\n"
                 f"Date : {date}\nTotal TTC : {montant}")
        page.insert_text((55, 145), texte, fontsize=18, lineheight=1.6)
        page.insert_text((55, 305), "Exemple fictif - aucun paiement requis.", fontsize=12)
        if extension == "pdf":
            document.save(chemin)
        else:
            page.get_pixmap(matrix=pymupdf.Matrix(2.5, 2.5)).save(chemin)
    return chemin


if __name__ == "__main__":
    dossier = Path(__file__).resolve().parent
    creer_facture(dossier, "DEMO-101", "Atelier Horizon", "26/11/2026", "124.50 CHF", "pdf")
    creer_facture(dossier, "DEMO-202", "Papeterie du Lac", "27/11/2026", "86.40 CHF", "png")
