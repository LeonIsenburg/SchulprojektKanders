from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .config import Settings
from .schemas import ForwardResult
from .extraction import DEFAULT_TEMPLATE, JsonPayload, LEAF_TYPES, MAX_TEMPLATE_CHARS, parse_json, validate_template
from .services import analyze_image, forward_analysis, prepare_image


STATIC_DIR = Path(__file__).parent / "static"


def create_app(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None):
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Starting the web app never loads the model or contacts MLX.
        async with httpx.AsyncClient(transport=transport, follow_redirects=False, trust_env=False) as client:
            app.state.http = client
            yield

    app = FastAPI(title="NuExtract Dokumentanalyse", version="5.0.0", lifespan=lifespan)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )

    @app.get("/", include_in_schema=False)
    async def index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health", tags=["Service"])
    async def health():
        """Nur Service-Status; löst keine Modellabfrage aus."""
        return {
            "status": "ok",
            "model": settings.mlx_model,
            "provider": "mlx",
            "reasoning_enabled": settings.mlx_enable_thinking,
            "backend_configured": bool(settings.backend_url),
            "max_upload_mb": settings.max_upload_mb,
        }

    @app.get('/api/template', tags=['Vorlagen'])
    async def default_template():
        return {'template': DEFAULT_TEMPLATE, 'types': sorted(LEAF_TYPES)}

    @app.post("/api/analyze", response_model=JsonPayload, tags=["Veranstaltungen"])
    async def analyze(request: Request, file: Annotated[UploadFile, File(description="Dokument als JPEG, PNG oder WebP")],
                      template: Annotated[str | None, Form(description="Optionale NuExtract-JSON-Vorlage")] = None):
        """Standard: ein Poster-Objekt mit allen Terminen in events. Eigene Vorlage: deren JSON-Struktur."""
        selected_template = None
        if template is not None:
            try:
                if len(template) > MAX_TEMPLATE_CHARS:
                    raise ValueError('Die Vorlage ist zu groß.')
                selected_template = validate_template(parse_json(template))
            except (ValueError, RecursionError) as exc:
                await file.close()
                raise HTTPException(422, 'Ungültige NuExtract-Vorlage. JSON-Struktur und Feldtypen prüfen.') from exc
        try:
            data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
        finally:
            await file.close()
        if not data:
            raise HTTPException(400, "Die hochgeladene Datei ist leer.")
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(413, f"Das Bild darf höchstens {settings.max_upload_mb} MiB groß sein.")
        encoded = await run_in_threadpool(prepare_image, data, settings.image_max_edge)
        return await analyze_image(encoded, request.app.state.http, settings, selected_template)

    @app.post("/api/forward", response_model=ForwardResult, tags=["Veranstaltungen"])
    async def forward(analysis: JsonPayload, request: Request):
        """Das gesamte Analyseergebnis unverändert per POST an BACKEND_URL senden."""
        return await forward_analysis(analysis, request.app.state.http, settings)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
