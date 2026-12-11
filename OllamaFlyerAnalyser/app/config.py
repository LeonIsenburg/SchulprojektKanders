import math
import os
from dataclasses import dataclass
from urllib.parse import urlsplit


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name, str(default)).strip().lower()
    if value not in {'true', 'false', '1', '0'}:
        raise ValueError(f'{name} muss true oder false sein.')
    return value in {'true', '1'}


@dataclass(frozen=True)
class Settings:
    mlx_base_url: str = 'http://localhost:8081'
    mlx_model: str = 'numind/NuExtract3-mlx-4bits'
    mlx_timeout_seconds: float = 600
    mlx_max_tokens: int = 16384
    mlx_enable_thinking: bool = True
    mlx_thinking_budget: int = 2048
    mlx_temperature: float = 0.2
    image_max_edge: int = 1280
    backend_url: str = ''
    backend_token: str = ''
    backend_timeout_seconds: float = 30
    max_upload_mb: int = 10
    cors_origins: tuple[str, ...] = ()

    def __post_init__(self):
        for name, value in (('MLX_BASE_URL', self.mlx_base_url), ('BACKEND_URL', self.backend_url)):
            if name == 'BACKEND_URL' and not value:
                continue
            url = urlsplit(value)
            if url.scheme not in {'http', 'https'} or not url.hostname:
                raise ValueError(f'{name} muss eine vollständige HTTP(S)-URL sein.')
        if not self.mlx_model.strip():
            raise ValueError('MLX_MODEL darf nicht leer sein.')
        for value in (self.mlx_timeout_seconds, self.backend_timeout_seconds, self.max_upload_mb):
            if not math.isfinite(value) or value <= 0:
                raise ValueError('Timeouts und MAX_UPLOAD_MB müssen größer als 0 sein.')
        if not 0 < self.mlx_thinking_budget <= 32768 or not self.mlx_thinking_budget < self.mlx_max_tokens <= 65536:
            raise ValueError('MLX_MAX_TOKENS muss größer als MLX_THINKING_BUDGET > 0 und höchstens 65536 sein.')
        if not math.isfinite(self.mlx_temperature) or not 0 <= self.mlx_temperature <= 2:
            raise ValueError('MLX_TEMPERATURE muss zwischen 0 und 2 liegen.')
        if self.image_max_edge < 224:
            raise ValueError('IMAGE_MAX_EDGE muss mindestens 224 sein.')

    @classmethod
    def from_env(cls):
        return cls(
            mlx_base_url=os.getenv('MLX_BASE_URL', 'http://localhost:8081').rstrip('/'),
            mlx_model=os.getenv('MLX_MODEL', 'numind/NuExtract3-mlx-4bits'),
            mlx_timeout_seconds=float(os.getenv('MLX_TIMEOUT_SECONDS', '600')),
            mlx_max_tokens=int(os.getenv('MLX_MAX_TOKENS', '16384')),
            mlx_enable_thinking=env_bool('MLX_ENABLE_THINKING', True),
            mlx_thinking_budget=int(os.getenv('MLX_THINKING_BUDGET', '2048')),
            mlx_temperature=float(os.getenv('MLX_TEMPERATURE', '0.2')),
            image_max_edge=int(os.getenv('IMAGE_MAX_EDGE', '1280')),
            backend_url=os.getenv('BACKEND_URL', '').strip(),
            backend_token=os.getenv('BACKEND_TOKEN', ''),
            backend_timeout_seconds=float(os.getenv('BACKEND_TIMEOUT_SECONDS', '30')),
            max_upload_mb=int(os.getenv('MAX_UPLOAD_MB', '10')),
            cors_origins=tuple(value.strip() for value in os.getenv('CORS_ORIGINS', '').split(',') if value.strip()),
        )
