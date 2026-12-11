"""Exercise the host bridge without importing Metal or downloading a model."""
import base64
import io
import json
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.mlx_server import ExtractionRequest, MLXEngine, create_mlx_app


def request_body(**changes):
    image = io.BytesIO()
    Image.new('RGB', (16, 16), 'white').save(image, format='PNG')
    return {'image': base64.b64encode(image.getvalue()).decode(),
            'template': {'title': 'verbatim-string'}, 'instructions': 'Only visible facts.', **changes}


class NativeBridgeTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = Mock(return_value='/cached/model')
        self.model = SimpleNamespace(config={'model_type': 'qwen3_5'})
        self.processor = object()
        self.load = Mock(return_value=(self.model, self.processor))
        self.chat_template = Mock(return_value='native prompt with image and template')
        self.generate = Mock(side_effect=lambda *args, **kwargs: iter([
            SimpleNamespace(text='reasoning</think>', finish_reason=None, generation_tokens=10),
            SimpleNamespace(text='{"title":null}', finish_reason='stop', generation_tokens=20),
        ]))
        self.enterContext(patch.dict(sys.modules, {
            'huggingface_hub': SimpleNamespace(snapshot_download=self.snapshot),
            'mlx_vlm': SimpleNamespace(load=self.load, stream_generate=self.generate),
            'mlx_vlm.prompt_utils': SimpleNamespace(apply_chat_template=self.chat_template),
        }))
        self.engine = MLXEngine(Settings().mlx_model)

    def test_native_template_image_and_reasoning_reach_model_and_model_is_reused(self):
        request = ExtractionRequest(**request_body())
        first = self.engine.extract(request)
        self.engine.extract(request)
        self.assertEqual(self.load.call_count, 1)
        self.assertEqual(self.snapshot.call_count, 1)
        self.assertTrue(self.snapshot.call_args.kwargs['local_files_only'])
        self.assertIn('*.safetensors', self.snapshot.call_args.kwargs['allow_patterns'])
        template_kwargs = self.chat_template.call_args.kwargs
        self.assertEqual(template_kwargs['mode'], 'structured')
        self.assertEqual(json.loads(template_kwargs['template']), request.template)
        self.assertEqual(template_kwargs['instructions'], request.instructions)
        self.assertTrue(template_kwargs['enable_thinking'])
        self.assertEqual(template_kwargs['num_images'], 1)
        generation_kwargs = self.generate.call_args.kwargs
        self.assertTrue(generation_kwargs['enable_thinking'])
        self.assertEqual(generation_kwargs['thinking_budget'], 2048)
        self.assertEqual(generation_kwargs['max_tokens'], 16384)
        self.assertEqual(generation_kwargs['image'][0].size, (16, 16))
        self.assertEqual(first['finish_reason'], 'stop')
        self.assertEqual(first['text'], 'reasoning</think>{"title":null}')
        self.assertTrue(first['reasoning_enabled'])

    def test_disabled_reasoning_reaches_both_native_calls(self):
        result = self.engine.extract(ExtractionRequest(**request_body(enable_thinking=False)))
        self.assertFalse(self.chat_template.call_args.kwargs['enable_thinking'])
        self.assertFalse(self.generate.call_args.kwargs['enable_thinking'])
        self.assertIsNone(self.generate.call_args.kwargs['thinking_budget'])
        self.assertFalse(result['reasoning_enabled'])

    def test_invalid_image_never_reaches_inference(self):
        with self.assertRaises(HTTPException) as error:
            self.engine.extract(ExtractionRequest(**request_body(image='not an image')))
        self.assertEqual(error.exception.status_code, 422)
        self.generate.assert_not_called()

    def test_generation_deadline_rejects_partial_output(self):
        with patch('app.mlx_server.monotonic', side_effect=[0, 601]), self.assertRaises(HTTPException) as error:
            self.engine.extract(ExtractionRequest(**request_body()))
        self.assertEqual(error.exception.status_code, 504)

    def test_bridge_validates_request_before_inference(self):
        engine = Mock()
        with TestClient(create_mlx_app(engine=engine)) as client:
            self.assertEqual(client.get('/health').json()['provider'], 'mlx')
            for changes in ({'template': {}}, {'template': {'x': 'not-a-type'}},
                            {'max_tokens': 100, 'thinking_budget': 100}, {'unexpected': True}):
                self.assertEqual(client.post('/extract', json=request_body(**changes)).status_code, 422)
        engine.extract.assert_not_called()

    def test_model_errors_do_not_disclose_document_content(self):
        engine = Mock()
        engine.extract.side_effect = RuntimeError('Private document contents')
        with TestClient(create_mlx_app(engine=engine)) as client:
            response = client.post('/extract', json=request_body())
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('Private document', response.text)
