"""Docker alternative to the MLX bridge: forwards /extract to llama-server running the NuExtract3 GGUF."""

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException

from .config import Settings
from .mlx_server import ExtractionRequest

logger = logging.getLogger(__name__)


async def run_extraction(request: ExtractionRequest, client: httpx.AsyncClient, settings: Settings, llama_url: str):
    # NuExtract's chat template switches to structured mode as soon as a template is passed.
    payload = {
        'messages': [{'role': 'user', 'content': [
            {'type': 'image_url', 'image_url': {'url': f'data:image/jpeg;base64,{request.image}'}},
        ]}],
        'chat_template_kwargs': {
            'template': json.dumps(request.template, ensure_ascii=False, separators=(',', ':')),
            'instructions': request.instructions,
            'enable_thinking': request.enable_thinking,
        },
        # Raw text keeps the closing </think>, which final_json in the web app expects.
        'reasoning_format': 'none',
        'max_tokens': request.max_tokens,
        'temperature': request.temperature,
        'stream': False,
    }
    try:
        response = await client.post(
            f'{llama_url}/v1/chat/completions', json=payload,
            timeout=httpx.Timeout(settings.mlx_timeout_seconds, connect=10),
        )
    except httpx.TimeoutException as exc:
        raise HTTPException(504, 'llama-server hat das Zeitlimit während der Generierung überschritten.') from exc
    except httpx.RequestError as exc:
        raise HTTPException(503, 'llama-server ist nicht erreichbar. Container "llama" prüfen.') from exc
    if response.status_code == 503:
        raise HTTPException(503, 'llama-server lädt das Modell noch. Bitte kurz warten.')
    if not response.is_success:
        logger.error('llama-server antwortete mit HTTP %s.', response.status_code)
        raise HTTPException(502, f'llama-server hat die Analyse abgelehnt (HTTP {response.status_code}).')
    try:
        body = response.json()
        choice = body['choices'][0]
        text = choice['message']['content']
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(502, 'llama-server hat keine lesbare Antwort geliefert.') from exc
    return {
        'model': settings.mlx_model,
        'text': text or '',
        'finish_reason': choice.get('finish_reason'),
        'reasoning_enabled': request.enable_thinking,
        'generation_tokens': (body.get('usage') or {}).get('completion_tokens'),
    }


def create_llama_app(settings=None, llama_url=None, transport=None):
    settings = settings or Settings.from_env()
    llama_url = (llama_url or os.getenv('LLAMA_BASE_URL', 'http://llama:8080')).rstrip('/')

    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(transport=transport, trust_env=False) as client:
            app.state.http = client
            app.state.lock = asyncio.Lock()
            yield

    app = FastAPI(title='NuExtract llama.cpp', lifespan=lifespan)

    @app.get('/health')
    async def health():
        return {'status': 'ok', 'model': settings.mlx_model, 'provider': 'llama.cpp'}

    @app.post('/extract')
    async def extract(request: ExtractionRequest):
        if app.state.lock.locked():
            raise HTTPException(429, 'Eine Analyse läuft bereits. Bitte deren Abschluss abwarten.')
        async with app.state.lock:
            return await run_extraction(request, app.state.http, settings, llama_url)

    return app


app = create_llama_app()
