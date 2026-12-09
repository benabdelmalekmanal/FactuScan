from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from backend.api.dashboard import router as dashboard_router
from backend.api.factures import router as factures_router
from backend.database.sqlite import SessionSQLite, initialiser_base

frontend = Path(__file__).resolve().parents[1] / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialiser_base()
    yield


app = FastAPI(title="FactuScan", lifespan=lifespan)
app.include_router(dashboard_router)
app.include_router(factures_router)
app.mount("/static", StaticFiles(directory=frontend / "css"), name="static")
app.mount("/js", StaticFiles(directory=frontend / "js"), name="js")


@app.get("/api/sante", tags=["Services"])
def verifier_sante(session: SessionSQLite):
    session.execute(text("SELECT 1"))
    return {"application": "FactuScan", "statut": "ok"}


@app.get("/", response_class=FileResponse, include_in_schema=False)
def accueil():
    return FileResponse(frontend / "index.html", media_type="text/html")


@app.get("/factures/{facture_id}", response_class=FileResponse, include_in_schema=False)
def details_facture(facture_id: int):
    return FileResponse(frontend / "pages" / "facture.html", media_type="text/html")
