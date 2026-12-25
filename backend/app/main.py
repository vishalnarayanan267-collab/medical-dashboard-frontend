from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .config import get_settings
from .database import check_database

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    docs_url="/docs" if settings.app_env != "production" else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.app_env != "production" else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)


@app.get(f"{settings.api_prefix}/health", tags=["operations"])
def health():
    return {"status": "ok", "service": "lifecare-bi-api", "environment": settings.app_env}


@app.get(f"{settings.api_prefix}/ready", tags=["operations"])
def readiness():
    try:
        check_database()
    except Exception:
        raise HTTPException(status_code=503, detail="Database is not ready.")
    return {"status": "ready", "database": "reachable"}
