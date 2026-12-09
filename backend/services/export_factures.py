import csv
from collections.abc import Iterable
from io import BytesIO, StringIO
from xml.etree.ElementTree import Element, SubElement, tostring
from zipfile import ZIP_DEFLATED, ZipFile

from backend.models.facture import Facture

ENTETES = ("Numéro", "Fournisseur", "Date", "Montant", "Statut", "Fichier", "ICE", "Montant HT", "TVA")
STATUTS = {"en_attente": "En attente", "traitee": "Traitée", "erreur": "Erreur"}
TABLEUR = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_DOCUMENT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_PAQUET = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"


def lignes(factures: Iterable[Facture]):
    yield ENTETES
    for facture in factures:
        yield (
            facture.numero, facture.fournisseur,
            facture.date.isoformat() if facture.date else None,
            facture.montant, STATUTS[facture.statut], facture.nom_fichier,
            facture.ice, facture.montant_ht, facture.montant_tva,
        )


def exporter_csv(factures: Iterable[Facture]) -> bytes:
    sortie = StringIO(newline="")
    ecrivain = csv.writer(sortie, delimiter=";")
    for ligne in lignes(factures):
        cellules = []
        for valeur in ligne:
            if isinstance(valeur, str):
                # Un tableur peut interpréter certains textes importés comme des formules.
                if valeur.lstrip().startswith(("=", "+", "-", "@")) or valeur.startswith(("\t", "\r", "\n")):
                    valeur = "'" + valeur
            elif valeur is not None:
                valeur = str(valeur).replace(".", ",")
            cellules.append(valeur)
        ecrivain.writerow(cellules)
    return sortie.getvalue().encode("utf-8-sig")


def exporter_excel(factures: Iterable[Facture]) -> bytes:
    contenu = Element("Types", xmlns=TYPES)
    SubElement(contenu, "Default", Extension="rels",
               ContentType="application/vnd.openxmlformats-package.relationships+xml")
    SubElement(contenu, "Default", Extension="xml", ContentType="application/xml")
    for chemin, type_partie in (("/xl/workbook.xml", "sheet.main"), ("/xl/worksheets/sheet1.xml", "worksheet")):
        SubElement(contenu, "Override", PartName=chemin,
                   ContentType=f"application/vnd.openxmlformats-officedocument.spreadsheetml.{type_partie}+xml")

    classeur = Element("workbook", {"xmlns": TABLEUR, "xmlns:r": REL_DOCUMENT})
    SubElement(SubElement(classeur, "sheets"), "sheet", {"name": "Factures", "sheetId": "1", "r:id": "rId1"})
    relations = Element("Relationships", xmlns=REL_PAQUET)
    SubElement(relations, "Relationship", Id="rId1", Type=f"{REL_DOCUMENT}/officeDocument",
               Target="xl/workbook.xml")
    relations_classeur = Element("Relationships", xmlns=REL_PAQUET)
    SubElement(relations_classeur, "Relationship", Id="rId1", Type=f"{REL_DOCUMENT}/worksheet",
               Target="worksheets/sheet1.xml")

    feuille = Element("worksheet", xmlns=TABLEUR)
    colonnes = SubElement(feuille, "cols")
    for indice, largeur in enumerate((22, 32, 15, 16, 16, 38, 22, 16, 16), start=1):
        SubElement(colonnes, "col", min=str(indice), max=str(indice), width=str(largeur), customWidth="1")
    donnees = SubElement(feuille, "sheetData")
    for indice, ligne in enumerate(lignes(factures), start=1):
        rang = SubElement(donnees, "row", r=str(indice))
        for colonne, valeur in zip("ABCDEFGHI", ligne):
            if valeur is None:
                continue
            cellule = SubElement(rang, "c", r=f"{colonne}{indice}")
            if isinstance(valeur, str):
                cellule.set("t", "inlineStr")
                texte = SubElement(SubElement(cellule, "is"), "t", {"xml:space": "preserve"})
                texte.text = "".join(
                    caractere for caractere in valeur
                    if caractere in "\t\r\n" or "\u0020" <= caractere <= "\ud7ff"
                    or "\ue000" <= caractere <= "\ufffd" or ord(caractere) >= 0x10000
                )
            else:
                SubElement(cellule, "v").text = str(valeur)
    SubElement(feuille, "autoFilter", ref=f"A1:I{len(donnees)}")

    sortie = BytesIO()
    with ZipFile(sortie, "w", compression=ZIP_DEFLATED) as archive:
        for chemin, document in (
            ("[Content_Types].xml", contenu), ("_rels/.rels", relations),
            ("xl/workbook.xml", classeur), ("xl/_rels/workbook.xml.rels", relations_classeur),
            ("xl/worksheets/sheet1.xml", feuille),
        ):
            archive.writestr(chemin, tostring(document, encoding="utf-8", xml_declaration=True))
    return sortie.getvalue()
