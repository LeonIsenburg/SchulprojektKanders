"""Run on macOS: the model stays resident and receives NuExtract's native template."""

import asyncio
import base64
import io
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from time import monotonic
from typing import Annotated

from fastapi import FastAPI, HTTPException
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from .config import Settings
from .extraction import validate_template

logger = logging.getLogger(__name__)


class ExtractionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    image: str = Field(max_length=30_000_000)
    template: dict[str, JsonValue] | list[JsonValue]
    instructions: str = Field(max_length=20000)
    enable_thinking: bool = True
    thinking_budget: int = Field(default=2048, gt=0, le=32768)
    max_tokens: int = Field(default=16384, gt=0, le=65536)
    temperature: float = Field(default=0.2, ge=0, le=2, allow_inf_nan=False)

    @model_validator(mode='after')
    def validate_parameters(self):
        validate_template(self.template)
        if self.thinking_budget >= self.max_tokens:
            raise ValueError('Für die finale Antwort muss nach dem Reasoning ein Tokenbudget übrig bleiben.')
        return self


class MLXEngine:
    def __init__(self, model_name, timeout_seconds=600):
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds
        self.model = self.processor = None

    def extract(self, request: ExtractionRequest):
        # Import and run Metal on the same worker thread; Docker never imports MLX.
        from huggingface_hub import snapshot_download
        from mlx_vlm import load, stream_generate
        from mlx_vlm.prompt_utils import apply_chat_template

        if self.model is None:
            model_path = snapshot_download(
                self.model_name, local_files_only=True,
                allow_patterns=['*.json', '*.jinja', '*.safetensors', '*.model', '*.txt', '*.tiktoken'],
            )
            self.model, self.processor = load(model_path)
        try:
            raw = base64.b64decode(request.image, validate=True)
            with Image.open(io.BytesIO(raw)) as source:
                if source.width * source.height > 20_000_000:
                    raise ValueError('Bild zu groß.')
                source.load()
                image = source.convert('RGB')
        except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
            raise HTTPException(422, 'Ungültiges Bild für die MLX-Analyse.') from exc

        prompt = apply_chat_template(
            self.processor, self.model.config,
            '', num_images=1,
            mode='structured',
            template=json.dumps(request.template, ensure_ascii=False, separators=(',', ':')),
            instructions=request.instructions,
            enable_thinking=request.enable_thinking,
        )
        pieces = []
        last = None
        started = monotonic()
        for chunk in stream_generate(
            self.model, self.processor, prompt, image=[image],
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            enable_thinking=request.enable_thinking,
            thinking_budget=request.thinking_budget if request.enable_thinking else None,
        ):
            if monotonic() - started > self.timeout_seconds:
                raise HTTPException(504, 'MLX hat das Zeitlimit während der Generierung überschritten.')
            pieces.append(chunk.text)
            last = chunk
        if last is None:
            raise HTTPException(502, 'MLX hat keine Antwort erzeugt.')
        return {
            'model': self.model_name,
            'text': ''.join(pieces),
            'finish_reason': last.finish_reason,
            'reasoning_enabled': request.enable_thinking,
            'generation_tokens': last.generation_tokens,
        }


def create_mlx_app(settings=None, engine=None):
    settings = settings or Settings.from_env()
    engine = engine or MLXEngine(settings.mlx_model, settings.mlx_timeout_seconds)

    @asynccontextmanager
    async def lifespan(app):
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix='mlx-inference') as worker:
            app.state.worker = worker
            app.state.lock = asyncio.Lock()
            yield

    app = FastAPI(title='NuExtract MLX', lifespan=lifespan)

    @app.get('/health')
    async def health():
        return {'status': 'ok', 'model': settings.mlx_model, 'provider': 'mlx'}

    @app.post('/extract')
    async def extract(request: ExtractionRequest):
        if app.state.lock.locked():
            raise HTTPException(429, 'Eine MLX-Analyse läuft bereits. Bitte deren Abschluss abwarten.')
        async with app.state.lock:
            try:
                return await asyncio.get_running_loop().run_in_executor(app.state.worker, engine.extract, request)
            except HTTPException:
                raise
            except Exception as exc:
                # No prompts, images or reasoning in logs or errors.
                logger.error('MLX-Inferenz fehlgeschlagen (%s).', type(exc).__name__)
                raise HTTPException(503, 'MLX-Modell konnte nicht geladen oder ausgeführt werden. Installation und lokalen Modellcache prüfen.') from exc

    return app


app = create_mlx_app()
