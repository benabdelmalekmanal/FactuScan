import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

StatutFacture = Literal["en_attente", "traitee", "erreur"]


class DonneesFiscales(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    ice: str | None = Field(default=None, max_length=32)
    montant_ht: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    montant_tva: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)


class FactureSaisie(DonneesFiscales):
    numero: str = Field(min_length=1, max_length=100)
    fournisseur: str = Field(min_length=1, max_length=255)
    date: datetime.date
    montant: Decimal = Field(max_digits=12, decimal_places=2)
    nom_fichier: str = Field(min_length=1, max_length=255)
    statut: StatutFacture = "en_attente"


class FactureModification(FactureSaisie):
    statut: StatutFacture


class InformationsFacture(DonneesFiscales):
    numero: str | None = Field(min_length=1, max_length=100)
    fournisseur: str | None = Field(min_length=1, max_length=255)
    date: datetime.date | None
    montant: Decimal | None = Field(max_digits=12, decimal_places=2)


class FactureLue(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    numero: str | None
    fournisseur: str | None
    date: datetime.date | None
    montant: Decimal | None
    nom_fichier: str
    statut: StatutFacture
    message_extraction: str | None
    fichier_importe: bool
    ice: str | None
    montant_ht: Decimal | None
    montant_tva: Decimal | None
    confiance_ocr: dict[str, int] | None
    anomalies: list[str] = Field(default_factory=list)


class CorrectionLue(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    horodatage: str
    changements: dict


class InformationsValidation(InformationsFacture):
    numero: str = Field(min_length=1, max_length=100)
    fournisseur: str = Field(min_length=1, max_length=255)
    date: datetime.date
    montant: Decimal = Field(max_digits=12, decimal_places=2)
