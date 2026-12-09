import logging
import re
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from backend.database.sqlite import SessionSQLite
from backend.models.facture import CorrectionFacture, Facture
from backend.schemas.facture import (
    CorrectionLue, FactureLue, FactureModification, FactureSaisie, InformationsFacture, InformationsValidation,
)
from backend.services.export_factures import exporter_csv, exporter_excel
from backend.services.extraction_facture import CHAMPS, CHAMPS_FISCAUX, extraire_facture
from backend.services.import_facture import (
    DOSSIER_UPLOADS, TAILLE_REQUETE_MAX, enregistrer_import, statut_apres_extraction,
)

router = APIRouter(prefix="/api/factures", tags=["Factures"])
logger = logging.getLogger(__name__)
MONTANTS = {"montant": "montant_centimes", "montant_ht": "ht_centimes", "montant_tva": "tva_centimes"}


class ImportTropVolumineux(MultiPartException):
    pass


async def flux_import(request: Request):
    taille = 0
    async for bloc in request.stream():
        taille += len(bloc)
        if taille > TAILLE_REQUETE_MAX:
            raise ImportTropVolumineux("Taille maximale : 10 Mio.")
        yield bloc


@router.post(
    "/importer", response_model=FactureLue, status_code=201,
    openapi_extra={"requestBody": {"required": True, "content": {
        "multipart/form-data": {"schema": {
            "type": "object", "required": ["fichier"],
            "properties": {"fichier": {"type": "string", "format": "binary"}},
        }},
    }}},
)
async def importer_facture(request: Request, session: SessionSQLite):
    media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if media_type != "multipart/form-data":
        raise HTTPException(status_code=415, detail="Un formulaire avec un fichier est requis.")
    try:
        formulaire = await MultiPartParser(
            request.headers, flux_import(request), max_files=1, max_fields=0
        ).parse()
    except ImportTropVolumineux as erreur:
        raise HTTPException(status_code=413, detail=erreur.message) from erreur
    except MultiPartException as erreur:
        raise HTTPException(status_code=400, detail="Envoie un seul fichier à la fois.") from erreur

    try:
        fichier = formulaire.get("fichier")
        if not isinstance(fichier, UploadFile):
            raise HTTPException(status_code=422, detail="Aucun fichier reçu.")
        facture = await run_in_threadpool(enregistrer_import, fichier, session)
        return presenter(lire_ou_404(session, facture.id), session)
    finally:
        await formulaire.close()


def lire_ou_404(session: Session, facture_id: int) -> Facture:
    facture = session.get(Facture, facture_id)
    if facture is None:
        raise HTTPException(status_code=404, detail="Facture introuvable.")
    return facture


def valeurs_stockees(saisie: FactureSaisie | InformationsFacture) -> dict:
    champs = saisie.model_dump(exclude_unset=True)
    for champ, colonne in MONTANTS.items():
        if champ in champs:
            valeur = champs.pop(champ)
            champs[colonne] = int(valeur * 100) if valeur is not None else None
    return champs


def anomalies_facture(facture: Facture, session: Session) -> list[str]:
    anomalies = []
    if facture.ice is not None and not re.fullmatch(r"[0-9]{15}", facture.ice):
        anomalies.append("L’ICE doit contenir exactement 15 chiffres.")
    if facture.date and not date(2000, 1, 1) <= facture.date <= date.today() + timedelta(days=7):
        anomalies.append("La date doit être comprise entre 2000 et les sept prochains jours.")
    ht, tva, ttc = facture.ht_centimes, facture.tva_centimes, facture.montant_centimes
    if (ht is None) != (tva is None):
        anomalies.append("Renseigne les deux montants HT et TVA.")
    elif ht is not None and ttc is not None and abs(ht + tva - ttc) > 1:
        anomalies.append("Le total HT + TVA diffère du TTC de plus de 0,01.")
    if facture.numero and facture.fournisseur:
        def normaliser(valeur: str) -> str:
            return " ".join(valeur.split()).casefold()

        cle = (normaliser(facture.numero), normaliser(facture.fournisseur))
        autres = session.execute(select(Facture.numero, Facture.fournisseur).where(
            Facture.id != facture.id, Facture.numero.is_not(None), Facture.fournisseur.is_not(None),
            # Une facture déjà traitée reste valide si un doublon arrive ensuite.
            (Facture.id < facture.id) | (Facture.statut == "traitee"),
        ))
        if any((normaliser(numero), normaliser(fournisseur)) == cle for numero, fournisseur in autres):
            anomalies.append("Une facture de ce fournisseur porte déjà ce numéro.")
    return anomalies


def presenter(facture: Facture, session: Session, *, verifier: bool = True) -> FactureLue:
    resultat = FactureLue.model_validate(facture)
    if facture.confiance_ocr:
        champs_publics = {colonne: champ for champ, colonne in MONTANTS.items()}
        resultat.confiance_ocr = {champs_publics.get(champ, champ): score
                                   for champ, score in facture.confiance_ocr.items()}
    if verifier and facture.statut != "traitee":
        resultat.anomalies = anomalies_facture(facture, session)
    return resultat


def verifier_validation(facture: Facture, session: Session) -> None:
    anomalies = anomalies_facture(facture, session)
    if anomalies:
        raise HTTPException(status_code=409, detail=" ".join(anomalies))


@router.post("", response_model=FactureLue, status_code=201)
def ajouter_facture(saisie: FactureSaisie, session: SessionSQLite):
    facture = Facture(**{**valeurs_stockees(saisie), "statut": saisie.statut})
    session.add(facture)
    session.flush()
    if facture.statut == "traitee":
        verifier_validation(facture, session)
    resultat = presenter(facture, session)
    session.commit()
    return resultat


@router.get("", response_model=list[FactureLue])
def lister_factures(session: SessionSQLite):
    return [presenter(facture, session, verifier=False)
            for facture in session.scalars(select(Facture).order_by(Facture.id.desc()))]


@router.get("/export/{format_fichier}")
def exporter_factures(format_fichier: str, session: SessionSQLite, validees: bool = False):
    formats = {
        "csv": (exporter_csv, "text/csv"),
        "xlsx": (exporter_excel, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    }
    if format_fichier not in formats:
        raise HTTPException(status_code=404, detail="Format d’export inconnu.")
    exporter, type_contenu = formats[format_fichier]
    requete = select(Facture).order_by(Facture.id.desc())
    if validees:
        requete = requete.where(Facture.statut == "traitee")
    factures = session.scalars(requete)
    return Response(
        exporter(factures), media_type=type_contenu,
        headers={"Content-Disposition": f'attachment; filename="factures.{format_fichier}"'},
    )


@router.get("/{facture_id}", response_model=FactureLue)
def consulter_facture(facture_id: int, session: SessionSQLite):
    return presenter(lire_ou_404(session, facture_id), session)


@router.get("/{facture_id}/historique", response_model=list[CorrectionLue])
def historique_facture(facture_id: int, session: SessionSQLite):
    lire_ou_404(session, facture_id)
    return session.scalars(select(CorrectionFacture).where(
        CorrectionFacture.facture_id == facture_id,
    ).order_by(CorrectionFacture.id.desc())).all()


@router.get("/{facture_id}/original", response_class=FileResponse)
def telecharger_original(facture_id: int, session: SessionSQLite):
    facture = lire_ou_404(session, facture_id)
    chemin = chemin_original(facture.fichier_stocke)
    if chemin is None or not chemin.is_file():
        raise HTTPException(status_code=404, detail="Le fichier original est introuvable.")
    return FileResponse(chemin, filename=facture.nom_fichier, media_type="application/octet-stream")


def chemin_original(nom: str | None):
    if nom and "/" not in nom and "\\" not in nom and ":" not in nom and nom not in {".", ".."}:
        return DOSSIER_UPLOADS / nom
    return None


@router.delete("/{facture_id}", status_code=204)
def supprimer_facture(facture_id: int, session: SessionSQLite):
    supprimee = session.execute(
        delete(Facture).where(Facture.id == facture_id).returning(Facture.fichier_stocke)
    ).one_or_none()
    if supprimee is None:
        raise HTTPException(status_code=404, detail="Facture introuvable.")
    session.execute(delete(CorrectionFacture).where(CorrectionFacture.facture_id == facture_id))
    session.commit()
    chemin = chemin_original(supprimee[0])
    if chemin is not None:
        try:
            chemin.unlink(missing_ok=True)
        except OSError:
            logger.exception("Impossible de supprimer le fichier original de la facture %s", facture_id)
    return Response(status_code=204)


@router.put("/{facture_id}", response_model=FactureLue)
def modifier_facture(facture_id: int, saisie: FactureModification, session: SessionSQLite):
    return enregistrer_changements(facture_id, valeurs_stockees(saisie), session)


@router.put("/{facture_id}/informations", response_model=FactureLue)
def corriger_informations(facture_id: int, saisie: InformationsFacture, session: SessionSQLite):
    return enregistrer_informations(facture_id, saisie, session, valider=False)


@router.put("/{facture_id}/validation", response_model=FactureLue)
def valider_facture(facture_id: int, saisie: InformationsValidation, session: SessionSQLite):
    return enregistrer_informations(facture_id, saisie, session, valider=True)


def enregistrer_informations(facture_id: int, saisie: InformationsFacture, session: Session, *, valider: bool):
    champs = {**valeurs_stockees(saisie), "statut": "traitee" if valider else "en_attente"}
    if valider:
        champs["message_extraction"] = None
    return enregistrer_changements(facture_id, champs, session)


def enregistrer_changements(facture_id: int, champs: dict, session: Session) -> FactureLue:
    # Réserve l’écriture avant la lecture des valeurs à historiser.
    session.execute(update(Facture).where(Facture.id == facture_id).values(id=Facture.id))
    facture = lire_ou_404(session, facture_id)
    avant = FactureLue.model_validate(facture).model_dump(mode="json")
    confiance = dict(facture.confiance_ocr or {})
    for nom, valeur in champs.items():
        if getattr(facture, nom) != valeur:
            confiance.pop(nom, None)
        setattr(facture, nom, valeur)
    facture.confiance_ocr = confiance or None
    if facture.statut == "traitee":
        verifier_validation(facture, session)
    resultat = presenter(facture, session)
    apres = resultat.model_dump(mode="json")
    changements = {nom: {"avant": valeur, "apres": apres[nom]}
                   for nom, valeur in avant.items()
                   if nom not in {"anomalies", "confiance_ocr"} and apres[nom] != valeur}
    if changements:
        session.add(CorrectionFacture(facture_id=facture_id, changements=changements,
                                      horodatage=datetime.now(timezone.utc).isoformat()))
    session.commit()
    return resultat


@router.post("/{facture_id}/extraction", response_model=FactureLue)
def relancer_extraction(facture_id: int, session: SessionSQLite):
    facture = lire_ou_404(session, facture_id)
    chemin = chemin_original(facture.fichier_stocke)
    if chemin is None:
        raise HTTPException(status_code=409, detail="Aucun fichier original n’est associé à cette facture.")
    session.rollback()
    if not chemin.is_file():
        raise HTTPException(status_code=404, detail="Le fichier original est introuvable.")
    extraction = extraire_facture(chemin)
    session.execute(update(Facture).where(Facture.id == facture_id).values(id=Facture.id))
    facture = lire_ou_404(session, facture_id)
    if facture.fichier_stocke != chemin.name:
        raise HTTPException(status_code=404, detail="Facture introuvable.")
    if facture.statut != "traitee":
        confiance = dict(facture.confiance_ocr or {})
        for nom in (*CHAMPS, *CHAMPS_FISCAUX):
            if getattr(facture, nom) is None and extraction.champs[nom] is not None:
                setattr(facture, nom, extraction.champs[nom])
            if getattr(facture, nom) is not None and getattr(facture, nom) == extraction.champs[nom]:
                if nom in extraction.confiance_ocr:
                    confiance[nom] = extraction.confiance_ocr[nom]
        facture.confiance_ocr = confiance or None
        facture.statut = statut_apres_extraction(extraction.erreur)
        facture.message_extraction = extraction.erreur
    resultat = presenter(facture, session)
    session.commit()
    return resultat
