import logging
from os import environ
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from fastapi import HTTPException
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from backend.models.facture import Facture
from backend.schemas.facture import FactureLue
from backend.services.extraction_facture import extraire_facture

TAILLE_MAX = 10 * 1024 * 1024
TAILLE_REQUETE_MAX = TAILLE_MAX + 64 * 1024
DOSSIER_UPLOADS = Path(
    environ.get("FACTUSCAN_UPLOADS_PATH", Path(__file__).resolve().parents[2] / "uploads")
)
FORMATS_IMAGES = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}
logger = logging.getLogger(__name__)


def verifier_contenu(fichier: BinaryIO, extension: str) -> None:
    try:
        if extension == ".pdf":
            if not fichier.read(5) == b"%PDF-":
                raise ValueError("Signature PDF invalide")
            fichier.seek(0)
            pdf = PdfReader(fichier, strict=True)
            if pdf.is_encrypted or len(pdf.pages) == 0:
                raise ValueError("PDF chiffré ou sans page")
        else:
            with Image.open(fichier, formats=[FORMATS_IMAGES[extension]]) as image:
                if image.width * image.height > 25_000_000:
                    raise ValueError("Image trop grande")
                image.verify()
            fichier.seek(0)
            with Image.open(fichier, formats=[FORMATS_IMAGES[extension]]) as image:
                image.load()
    except (PyPdfError, Image.DecompressionBombError, OSError, ValueError,
            SyntaxError, EOFError, RecursionError) as erreur:
        raise HTTPException(
            status_code=422,
            detail="Fichier illisible, chiffré ou incompatible avec son extension.",
        ) from erreur


def enregistrer_import(upload: UploadFile, session: Session) -> FactureLue:
    nom = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    extension = Path(nom).suffix.lower()
    if extension not in FORMATS_IMAGES and extension != ".pdf":
        raise HTTPException(status_code=415, detail="Formats acceptés : PDF, JPG et PNG.")
    if len(nom) > 255 or any(ord(caractere) < 32 for caractere in nom):
        raise HTTPException(status_code=422, detail="Nom de fichier invalide.")
    if not upload.size:
        raise HTTPException(status_code=422, detail="Le fichier est vide.")
    if upload.size > TAILLE_MAX:
        raise HTTPException(status_code=413, detail="Taille maximale : 10 Mio.")
    verifier_contenu(upload.file, extension)
    upload.file.seek(0)

    destination = DOSSIER_UPLOADS / f"{uuid4().hex}{extension}"
    fichier_cree = False
    try:
        DOSSIER_UPLOADS.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as sortie:
            fichier_cree = True
            while bloc := upload.file.read(1024 * 1024):
                sortie.write(bloc)
        extraction = extraire_facture(destination)
        facture = Facture(
            **extraction.champs,
            statut=statut_apres_extraction(extraction.erreur),
            nom_fichier=nom, fichier_stocke=destination.name,
            message_extraction=extraction.erreur,
            confiance_ocr=extraction.confiance_ocr or None,
        )
        session.add(facture)
        session.flush()
        resultat = FactureLue.model_validate(facture)
        session.commit()
        return resultat
    except Exception as erreur:
        if fichier_cree:
            try:
                destination.unlink(missing_ok=True)
            except OSError:
                logger.exception("Impossible de retirer le fichier d’un import échoué")
        if isinstance(erreur, (OSError, SQLAlchemyError)):
            logger.exception("Échec de l’enregistrement d’un fichier importé")
            raise HTTPException(status_code=500, detail="Impossible d’enregistrer la facture.") from erreur
        raise


def statut_apres_extraction(erreur: str | None) -> str:
    return "erreur" if erreur else "en_attente"
