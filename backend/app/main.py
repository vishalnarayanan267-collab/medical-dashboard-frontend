from uuid import uuid4
import hmac
import logging
import re
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from .config import get_settings
from .database import check_database
from .routers.auth import router as auth_router
from .routers.office import router as office_router
from .routers.imports import router as imports_router
from .routers.customers import router as customers_router
from .routers.reports import router as reports_router

logger = logging.getLogger('lifecare.api')
settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.2.0",
              docs_url="/docs" if settings.app_env != "production" else None,
              redoc_url=None,
              openapi_url="/openapi.json" if settings.app_env != "production" else None)

app.add_middleware(CORSMiddleware, allow_origins=settings.cors_allowed_origins,
                   allow_credentials=True, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-CSRF-Token", "X-LifeCare-Bootstrap-Token"],
                   expose_headers=["X-Request-ID"])


@app.middleware("http")
async def csrf_protection(request: Request, call_next):
    mutating = request.method in {"POST", "PUT", "PATCH", "DELETE"}
    login_path = f"{settings.api_prefix}/auth/login"
    has_auth_cookie = bool(request.cookies.get("lifecare_access") or request.cookies.get("lifecare_refresh"))
    if mutating and request.url.path.startswith(settings.api_prefix) and request.url.path != login_path and has_auth_cookie:
        cookie_token = request.cookies.get("lifecare_csrf")
        header_token = request.headers.get("X-CSRF-Token")
        if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
            return JSONResponse(status_code=403, content={"detail": "CSRF validation failed."})
    return await call_next(request)


@app.middleware("http")
async def security_response_headers(request, call_next):
    request_id = str(uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cache-Control"] = "no-store"
    if settings.app_env.lower() == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(office_router, prefix=settings.api_prefix)
app.include_router(imports_router, prefix=settings.api_prefix)
app.include_router(customers_router, prefix=settings.api_prefix)
app.include_router(reports_router, prefix=settings.api_prefix)


@app.get(f"{settings.api_prefix}/health", tags=["operations"])
def health():
    return {"status": "ok"}


@app.get(f"{settings.api_prefix}/ready", tags=["operations"])
def readiness():
    try:
        check_database()
    except Exception:
        # Keep diagnostics server-side; redact any URL passwords before logging.
        detail = re.sub(r"(://[^:/\s]+:)[^@\s]+@", r"\1[REDACTED]@", str(__import__("sys").exc_info()[1]))
        logger.error("Database readiness failed (%s): %s", type(__import__("sys").exc_info()[1]).__name__, detail[:500])
        raise HTTPException(status_code=503, detail="Database is not ready.")
    return {"status": "ready", "database": "reachable"}
