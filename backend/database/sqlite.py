from collections.abc import Iterator
from os import environ
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from sqlalchemy import URL, create_engine, inspect
from sqlalchemy.orm import Session

from backend.models.facture import Base

project_dir = Path(__file__).resolve().parents[2]
database_path = Path(
    environ.get("FACTUSCAN_DB_PATH", project_dir / "data" / "factuscan.sqlite3")
)
engine = create_engine(
    URL.create("sqlite", database=str(database_path.resolve())),
    connect_args={"autocommit": False},
)


def initialiser_base() -> None:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with engine.begin() as connexion:
        definition = connexion.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'factures'"
        ).scalar()
        if definition is None:
            Base.metadata.create_all(connexion)
            return
        colonnes = {colonne["name"] for colonne in inspect(connexion).get_columns("factures")}
        if "AUTOINCREMENT" in definition.upper() and {"fichier_stocke", "message_extraction"} <= colonnes:
            for nom, type_sql in (("ice", "VARCHAR"), ("ht_centimes", "INTEGER"), ("tva_centimes", "INTEGER"),
                                  ("confiance_ocr", "JSON")):
                if nom not in colonnes:
                    connexion.exec_driver_sql(f"ALTER TABLE factures ADD COLUMN {nom} {type_sql}")
            Base.metadata.create_all(connexion)
            return
        # Préserve les anciens enregistrements et empêche de réutiliser les identifiants supprimés.
        noms = ", ".join(colonne.name for colonne in Base.metadata.tables["factures"].columns
                         if colonne.name in colonnes)
        connexion.exec_driver_sql("ALTER TABLE factures RENAME TO factures_avant_migration")
        Base.metadata.create_all(connexion)
        connexion.exec_driver_sql(f"INSERT INTO factures ({noms}) SELECT {noms} FROM factures_avant_migration")
        connexion.exec_driver_sql("DROP TABLE factures_avant_migration")


def ouvrir_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


SessionSQLite = Annotated[Session, Depends(ouvrir_session)]
