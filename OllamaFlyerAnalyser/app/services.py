import base64
import io
import json
import logging

import httpx
from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import ValidationError

from .config import Settings
from .prompts import EXTRACTION_INSTRUCTIONS, EVENT_INSTRUCTIONS
from .schemas import ANALYSIS_ADAPTER, ForwardResult
from .extraction import DEFAULT_TEMPLATE, JsonPayload, final_json, has_data, normalize_output, validate_template


MAX_IMAGE_PIXELS = 20_000_000
logger = logging.getLogger(__name__)


def prepare_image(data: bytes, max_edge: int = 1280) -> str:
    """Validate and normalize the image in memory before sending it to MLX."""
    try:
        with Image.open(io.BytesIO(data)) as source:
            if source.format not in {"JPEG", "PNG", "WEBP"}:
                raise HTTPException(415, "Bitte ein JPEG-, PNG- oder WebP-Bild hochladen.")
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise HTTPException(413, "Das Bild darf höchstens 20 Megapixel haben.")
            if getattr(source, "is_animated", False):
                raise HTTPException(415, "Bitte ein einzelnes, nicht animiertes Banner hochladen.")
            source.load()  # Reject broken files before making any model request.
            oriented = ImageOps.exif_transpose(source)
            oriented.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            rgba = oriented.convert("RGBA")
            normalized = Image.new("RGB", rgba.size, "white")
            normalized.paste(rgba, mask=rgba.getchannel("A"))
            output = io.BytesIO()
            normalized.save(output, format="JPEG", quality=90)
            return base64.b64encode(output.getvalue()).decode("ascii")
    except Image.DecompressionBombError as exc:
        raise HTTPException(413, "Das Bild darf höchstens 20 Megapixel haben.") from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise HTTPException(415, "Die Datei ist kein gültiges JPEG-, PNG- oder WebP-Bild.") from exc


def normalize_events(analysis):
    if not isinstance(analysis, dict):
        raise ValueError('Für die Event-Vorlage muss NuExtract ein Objekt mit events liefern.')
    result = normalize_output(DEFAULT_TEMPLATE, analysis, empty_values=True)
    validated = ANALYSIS_ADAPTER.validate_python(result)
    values = ANALYSIS_ADAPTER.dump_python(validated, mode='json')
    # An empty model placeholder must not become an invented stop or artist.
    for field in ('events', 'artists', 'extraInfo'):
        values[field] = [item for item in values[field] if has_data(item)]
    return values


async def analyze_image(image: str, client: httpx.AsyncClient, settings: Settings, template=None) -> JsonPayload:
    selected_template = DEFAULT_TEMPLATE if template is None else validate_template(template)
    is_event_template = selected_template == DEFAULT_TEMPLATE
    instructions = EVENT_INSTRUCTIONS if is_event_template else EXTRACTION_INSTRUCTIONS
    try:
        response = await client.post(
            f'{settings.mlx_base_url.rstrip("/")}/extract',
            json={
                'image': image,
                'template': selected_template,
                'instructions': instructions,
                'enable_thinking': settings.mlx_enable_thinking,
                'thinking_budget': settings.mlx_thinking_budget,
                'max_tokens': settings.mlx_max_tokens,
                'temperature': settings.mlx_temperature,
            },
            timeout=httpx.Timeout(settings.mlx_timeout_seconds, connect=10),
        )
    except httpx.TimeoutException as exc:
        raise HTTPException(504, 'Die MLX-Bildanalyse hat das Zeitlimit überschritten. MLX_TIMEOUT_SECONDS und MLX_MAX_TOKENS prüfen.') from exc
    except httpx.RequestError as exc:
        raise HTTPException(503, 'MLX ist nicht erreichbar. Auf dem Mac sh scripts/start-mlx.sh starten und MLX_BASE_URL prüfen.') from exc
    if not response.is_success:
        if response.status_code == 429:
            raise HTTPException(429, 'Eine MLX-Analyse läuft bereits. Bitte deren Abschluss abwarten.')
        if response.status_code == 504:
            raise HTTPException(504, 'MLX hat das Zeitlimit während der Analyse überschritten.')
        raise HTTPException(502, f'Die MLX-Analyse ist fehlgeschlagen (HTTP {response.status_code}). MLX-Prozess auf dem Mac prüfen.')
    try:
        body = response.json()
    except ValueError as exc:
        raise HTTPException(502, 'Der MLX-Service hat keine lesbare JSON-Antwort geliefert.') from exc
    if not isinstance(body, dict) or body.get('model') != settings.mlx_model:
        raise HTTPException(502, 'Der MLX-Service verwendet nicht das konfigurierte Modell. MLX_MODEL prüfen.')
    if body.get('reasoning_enabled') is not settings.mlx_enable_thinking:
        raise HTTPException(502, 'Der MLX-Service hat den angeforderten Reasoning-Modus nicht bestätigt.')
    if body.get('finish_reason') == 'length':
        raise HTTPException(502, 'Die Antwort wurde am Ausgabelimit abgeschnitten. MLX_MAX_TOKENS erhöhen; keine unvollständigen Tourdaten übernommen.')
    if body.get('finish_reason') != 'stop':
        raise HTTPException(502, 'MLX hat die Analyse nicht vollständig abgeschlossen.')
    text = body.get('text')
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(502, 'MLX hat keine finale Antwort geliefert.')
    try:
        result = final_json(text)
        if is_event_template:
            return normalize_events(result)
        result = normalize_output(selected_template, result)
        if not isinstance(result, (dict, list)):
            raise ValueError('Ein JSON-Objekt oder eine Liste wird erwartet.')
        return result
    except ValidationError as exc:
        errors = exc.errors(include_input=False, include_context=False, include_url=False)
        paths = [('.'.join(str(part) for part in error['loc']) or 'Ergebnis') for error in errors[:5]]
        logger.warning('NuExtract-Antwort verworfen: ungültige Felder %s', ', '.join(paths))
        raise HTTPException(502, 'Die Event-Antwort enthält ungültige oder widersprüchliche Werte: ' + ', '.join(paths)) from exc
    except (ValueError, RecursionError) as exc:
        # These errors describe structure only; no image or reasoning is exposed.
        detail = str(exc) if isinstance(exc, ValueError) else 'Die Antwort ist zu tief verschachtelt.'
        raise HTTPException(502, detail) from exc


async def forward_analysis(
    analysis: JsonPayload, client: httpx.AsyncClient, settings: Settings
) -> ForwardResult:
    if not settings.backend_url:
        raise HTTPException(503, "BACKEND_URL ist noch nicht konfiguriert.")
    if not has_data(analysis):
        raise HTTPException(422, "Es wurden keine Veranstaltungsdaten erkannt; keine Daten weitergegeben.")
    try:
        json.dumps(analysis, allow_nan=False)
    except (ValueError, RecursionError) as exc:
        raise HTTPException(422, "Kein gültiges JSON-Ergebnis.") from exc
    payload = analysis
    headers = {}
    if settings.backend_token:
        headers["Authorization"] = f"Bearer {settings.backend_token}"
    try:
        response = await client.post(
            settings.backend_url,
            json=payload,
            headers=headers,
            timeout=httpx.Timeout(settings.backend_timeout_seconds, connect=10),
        )
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "Backend-Zeitlimit überschritten. Empfang unklar; vor erneutem Senden im Backend prüfen.") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "Backend-Verbindung fehlgeschlagen. Empfang unklar; vor erneutem Senden im Backend prüfen.") from exc
    if not response.is_success:
        raise HTTPException(502, f"Das Backend hat die Daten nicht bestätigt (HTTP {response.status_code}).")
    return ForwardResult(backend_status=response.status_code)
