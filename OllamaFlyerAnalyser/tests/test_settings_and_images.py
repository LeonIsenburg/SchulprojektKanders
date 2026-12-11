import base64
import io
import os
import unittest
from unittest.mock import patch

from PIL import Image

from app.config import Settings
from app.services import prepare_image


class SettingsAndImageTests(unittest.TestCase):
    def test_environment_controls_mlx_and_reasoning(self):
        with patch.dict(os.environ, {"MLX_MODEL": "numind/NuExtract3-mlx-4bits", "MLX_MAX_TOKENS": "8192",
                        "MLX_ENABLE_THINKING": "true", "MLX_THINKING_BUDGET": "1024", "IMAGE_MAX_EDGE": "1920"}, clear=True):
            settings = Settings.from_env()
        self.assertEqual(settings.mlx_model, "numind/NuExtract3-mlx-4bits")
        self.assertEqual(settings.mlx_max_tokens, 8192)
        self.assertTrue(settings.mlx_enable_thinking)
        self.assertEqual(settings.mlx_thinking_budget, 1024)
        self.assertEqual(settings.image_max_edge, 1920)

    def test_invalid_generation_limits_rejected(self):
        for values in ({"mlx_max_tokens": 0}, {"mlx_thinking_budget": 0}, {"mlx_thinking_budget": 16384},
                       {"image_max_edge": 0}, {"mlx_temperature": float("nan")}, {"mlx_timeout_seconds": float("inf")}):
            with self.subTest(values=values):
                with self.assertRaises(ValueError):
                    Settings(**values)
        with patch.dict(os.environ, {"MLX_ENABLE_THINKING": "maybe"}):
            with self.assertRaises(ValueError):
                Settings.from_env()

    def test_resize_preserves_aspect_ratio_without_upscaling(self):
        for size, expected in (((2400, 1200), (1280, 640)), ((1200, 2400), (640, 1280)), ((320, 160), (320, 160))):
            with self.subTest(size=size):
                source = io.BytesIO()
                Image.new("RGB", size, "white").save(source, format="PNG")
                with Image.open(io.BytesIO(base64.b64decode(prepare_image(source.getvalue())))) as result:
                    self.assertEqual(result.size, expected)
                    self.assertEqual(result.format, "JPEG")

    def test_custom_size_and_transparency(self):
        source = io.BytesIO()
        Image.new("RGBA", (1000, 500), (0, 0, 0, 0)).save(source, format="PNG")
        with Image.open(io.BytesIO(base64.b64decode(prepare_image(source.getvalue(), 500)))) as result:
            self.assertEqual(result.size, (500, 250))
            self.assertEqual(result.getpixel((0, 0)), (255, 255, 255))
