"""Exercise the llama.cpp bridge without a running llama-server."""
import base64
import io
import json
import unittest

import httpx
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.llama_server import create_llama_app


def request_body(**changes):
    image = io.BytesIO()
    Image.new('RGB', (16, 16), 'white').save(image, format='JPEG')
    return {'image': base64.b64encode(image.getvalue()).decode(),
            'template': {'title': 'verbatim-string'}, 'instructions': 'Only visible facts.', **changes}


def completion(content='reasoning\n</think>\n\n{"title":null}', finish_reason='stop'):
    return {'choices': [{'message': {'content': content}, 'finish_reason': finish_reason}],
            'usage': {'completion_tokens': 42}}


class LlamaBridgeTests(unittest.TestCase):
    def client(self, handler):
        self.requests = []

        def record(request):
            self.requests.append(request)
            return handler(request)

        app = create_llama_app(Settings(mlx_model='numind/NuExtract3-GGUF:Q4_K_M'), 'http://llama:8080',
                               httpx.MockTransport(record))
        return self.enterContext(TestClient(app))

    def test_template_instructions_and_image_reach_llama_server(self):
        client = self.client(lambda request: httpx.Response(200, json=completion()))
        response = client.post('/extract', json=request_body(enable_thinking=False, max_tokens=4096))
        self.assertEqual(response.status_code, 200)
        sent = json.loads(self.requests[0].content)
        self.assertEqual(str(self.requests[0].url), 'http://llama:8080/v1/chat/completions')
        self.assertEqual(sent['chat_template_kwargs'], {
            'template': '{"title":"verbatim-string"}', 'instructions': 'Only visible facts.', 'enable_thinking': False})
        self.assertEqual(sent['reasoning_format'], 'none')
        self.assertEqual(sent['max_tokens'], 4096)
        self.assertTrue(sent['messages'][0]['content'][0]['image_url']['url'].startswith('data:image/jpeg;base64,'))

    def test_response_matches_mlx_contract(self):
        client = self.client(lambda request: httpx.Response(200, json=completion(finish_reason='length')))
        body = client.post('/extract', json=request_body()).json()
        self.assertEqual(body, {
            'model': 'numind/NuExtract3-GGUF:Q4_K_M', 'text': 'reasoning\n</think>\n\n{"title":null}',
            'finish_reason': 'length', 'reasoning_enabled': True, 'generation_tokens': 42})

    def test_llama_errors_become_gateway_errors(self):
        for status, expected in ((503, 503), (500, 502)):
            with self.subTest(status=status):
                client = self.client(lambda request: httpx.Response(status, json={}))
                self.assertEqual(client.post('/extract', json=request_body()).status_code, expected)

    def test_unreachable_llama_server(self):
        def fail(request):
            raise httpx.ConnectError('down', request=request)

        client = self.client(fail)
        self.assertEqual(client.post('/extract', json=request_body()).status_code, 503)

    def test_invalid_template_is_rejected_before_llama_server(self):
        client = self.client(lambda request: httpx.Response(200, json=completion()))
        self.assertEqual(client.post('/extract', json=request_body(template={'x': 'nope'})).status_code, 422)
        self.assertEqual(self.requests, [])


if __name__ == '__main__':
    unittest.main()
