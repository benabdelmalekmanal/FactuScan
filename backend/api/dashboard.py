from fastapi import APIRouter
from sqlalchemy import func, select

from backend.database.sqlite import SessionSQLite
from backend.models.facture import Facture

router = APIRouter(prefix="/api", tags=["Tableau de bord"])

@router.get("/dashboard")
def tableau_de_bord(session: SessionSQLite):
    compteurs = dict(
        session.execute(
            select(Facture.statut, func.count()).group_by(Facture.statut)
        ).all()
    )
    recentes = session.scalars(select(Facture).order_by(Facture.id.desc()).limit(4))
    return {
        "demonstration": False,
        "statistiques": {
            "total": sum(compteurs.values()),
            "traitee": compteurs.get("traitee", 0),
            "en_attente": compteurs.get("en_attente", 0),
            "erreur": compteurs.get("erreur", 0),
        },
        "factures": [
            {
                "id": facture.id,
                "reference": facture.numero,
                "fournisseur": facture.fournisseur,
                "date": facture.date,
                "montant": str(facture.montant) if facture.montant is not None else None,
                "statut": facture.statut,
                "nom_fichier": facture.nom_fichier,
                "fichier_importe": facture.fichier_importe,
            }
            for facture in recentes
        ],
    }
