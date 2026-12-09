from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, JSON
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Facture(Base):
    __tablename__ = "factures"
    __table_args__ = (
        CheckConstraint("statut IN ('en_attente', 'traitee', 'erreur')"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str | None]
    fournisseur: Mapped[str | None]
    date: Mapped[date | None]
    montant_centimes: Mapped[int | None]
    statut: Mapped[str]
    nom_fichier: Mapped[str]
    fichier_stocke: Mapped[str | None] = mapped_column(unique=True)
    message_extraction: Mapped[str | None]
    ice: Mapped[str | None]
    ht_centimes: Mapped[int | None]
    tva_centimes: Mapped[int | None]
    confiance_ocr: Mapped[dict | None] = mapped_column(JSON)

    @property
    def montant_ht(self) -> Decimal | None:
        return None if self.ht_centimes is None else Decimal(self.ht_centimes).scaleb(-2)

    @property
    def montant_tva(self) -> Decimal | None:
        return None if self.tva_centimes is None else Decimal(self.tva_centimes).scaleb(-2)

    @property
    def fichier_importe(self) -> bool:
        return self.fichier_stocke is not None

    @property
    def montant(self) -> Decimal | None:
        if self.montant_centimes is None:
            return None
        return Decimal(self.montant_centimes).scaleb(-2)


class CorrectionFacture(Base):
    __tablename__ = "corrections_factures"

    id: Mapped[int] = mapped_column(primary_key=True)
    facture_id: Mapped[int] = mapped_column(index=True)
    horodatage: Mapped[str]
    changements: Mapped[dict] = mapped_column(JSON)
