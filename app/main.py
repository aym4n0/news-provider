from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path

from app.config import config
from app.db import init_db
from app.api.routes import router
from app.ingestion.pipeline import run_ingestion

_FRONTEND_DIR = Path(__file__).parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()

    scheduler = BackgroundScheduler()
    refresh_cfg = config["scheduler"]
    scheduler.add_job(
        run_ingestion,
        trigger="cron",
        day_of_week=refresh_cfg["refresh_day"][:3],  # "monday" → "mon"
        hour=refresh_cfg["refresh_hour"],
        minute=0,
    )
    scheduler.start()

    yield

    scheduler.shutdown()


app = FastAPI(title="News Provider", lifespan=lifespan)
app.include_router(router)

# serve frontend
app.mount("/static", StaticFiles(directory=_FRONTEND_DIR / "static", html=False), name="static")

from fastapi import Request
from fastapi.responses import HTMLResponse

templates = Jinja2Templates(directory=str(_FRONTEND_DIR / "templates"))


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})
