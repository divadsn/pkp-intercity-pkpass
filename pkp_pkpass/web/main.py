"""FastAPI web application."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from pkp_pkpass.config import get_settings
from pkp_pkpass.extract import NoBarcodeError
from pkp_pkpass.pkpass import SigningConfigError, SigningNotConfiguredError
from pkp_pkpass.service import convert_pdf_to_pkpass

BASE_DIR = Path(__file__).resolve().parent  # pkp_pkpass/web/
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

PKPASS_MEDIA_TYPE = "application/vnd.apple.pkpass"


class HealthCheckFilter(logging.Filter):
    """Drop access log entries for successful health checks; failing ones are still logged."""

    def filter(self, record: logging.LogRecord) -> bool:
        # uvicorn.access args: (client_addr, method, path, http_version, status_code)
        match record.args:
            case (_, _, "/health", _, 200):
                return False
        return True


def create_app() -> FastAPI:
    app = FastAPI(title="pkp-pkpass", docs_url=None, redoc_url=None)
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        settings = get_settings()
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "signing_configured": settings.signing_configured,
                "allow_unsigned": settings.allow_unsigned,
            },
        )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> FileResponse:
        return FileResponse(STATIC_DIR / "favicon.ico", media_type="image/x-icon")

    @app.post("/api/convert")
    async def convert(file: Annotated[UploadFile, File()]) -> Response:
        settings = get_settings()
        data = await file.read()

        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(status_code=413, detail="file_too_large")
        if not data.startswith(b"%PDF"):
            raise HTTPException(status_code=400, detail="not_a_pdf")

        try:
            result = convert_pdf_to_pkpass(data, settings)
        except NoBarcodeError:
            raise HTTPException(
                status_code=400,
                detail="no_barcode",
            ) from None
        except SigningNotConfiguredError:
            raise HTTPException(status_code=503, detail="signing_not_configured") from None
        except SigningConfigError as exc:
            raise HTTPException(status_code=500, detail=f"signing_invalid: {exc}") from None

        # The API dictates the (unique) download filename; the frontend reads
        # it back from this header instead of inventing its own.
        return Response(
            content=result.pkpass_bytes,
            media_type=PKPASS_MEDIA_TYPE,
            headers={"Content-Disposition": f'attachment; filename="{result.filename}"'},
        )

    return app


logging.getLogger("uvicorn.access").addFilter(HealthCheckFilter())

app = create_app()
