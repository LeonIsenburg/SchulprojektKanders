"""API tests intercept all MLX/backend traffic; no model or Metal required."""
import base64
import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.extraction import DEFAULT_TEMPLATE
from app.main import create_app

FIXTURES = Path(__file__).parent / 'fixtures'
EXAMPLE = json.loads((FIXTURES / 'festival.json').read_text())
TOUR = json.loads((FIXTURES / 'tour.json').read_text())
EMPTY = json.loads((FIXTURES / 'empty.json').read_text())


def image_bytes(format='PNG', size=(32, 32)):
    output = io.BytesIO()
    Image.new('RGB', size, 'white').save(output, format=format)
    return output.getvalue()


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        def unexpected(request):
            raise AssertionError(f'Unexpected HTTP request: {request.url}')
        self.reply = unexpected
        def handle(request):
            self.calls.append(request)
            return self.reply(request)
        self.transport = httpx.MockTransport(handle)
        self.settings = Settings(mlx_base_url='http://mlx.test:8081', backend_url='http://backend.test/import',
                                 backend_token='test-only-token', max_upload_mb=1)
        self.client = self.enterContext(TestClient(create_app(self.settings, self.transport)))

    def upload(self, data=None, template=None):
        form = {} if template is None else {'template': json.dumps(template) if not isinstance(template, str) else template}
        return self.client.post('/api/analyze', files={'file': ('banner.png', image_bytes() if data is None else data, 'image/png')}, data=form)

    def envelope(self, value):
        return {'model': self.settings.mlx_model, 'text': json.dumps(value), 'finish_reason': 'stop',
                'reasoning_enabled': True, 'generation_tokens': 100}

    def model_reply(self, value=None, **changes):
        body = self.envelope(EXAMPLE if value is None else value)
        body.update(changes)
        self.reply = lambda request: httpx.Response(200, json=body)

    def test_startup_and_configuration_never_contact_model(self):
        config = self.client.get('/health').json()
        self.assertEqual(config['model'], 'numind/NuExtract3-mlx-4bits')
        self.assertEqual(config['provider'], 'mlx')
        self.assertTrue(config['reasoning_enabled'])
        self.assertIn('Eigene JSON-Vorlage', self.client.get('/').text)
        self.assertEqual(self.client.get('/api/template').json()['template'], DEFAULT_TEMPLATE)
        for asset in ('app.js', 'style.css'):
            self.assertEqual(self.client.get('/static/' + asset).status_code, 200)
        self.assertEqual(self.calls, [])

    def test_openapi_documents_custom_template(self):
        spec = self.client.get('/openapi.json').json()
        self.assertEqual(spec['info']['version'], '5.0.0')
        self.assertIn('/api/template', spec['paths'])
        body = spec['paths']['/api/analyze']['post']['requestBody']['content']['multipart/form-data']['schema']
        fields = spec['components']['schemas'][body['$ref'].rsplit('/', 1)[-1]]['properties']
        self.assertIn('template', fields)

    def test_image_template_and_reasoning_reach_mlx_once(self):
        self.model_reply()
        response = self.upload()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), EXAMPLE)
        self.assertEqual(len(self.calls), 1)
        request = self.calls[0]
        self.assertEqual(str(request.url), 'http://mlx.test:8081/extract')
        self.assertNotIn('authorization', request.headers)
        payload = json.loads(request.content)
        self.assertEqual(payload['template'], DEFAULT_TEMPLATE)
        self.assertTrue(payload['enable_thinking'])
        self.assertEqual(payload['thinking_budget'], 2048)
        self.assertEqual(payload['max_tokens'], 16384)
        self.assertIn('ALLE erkannten Termine', payload['instructions'])
        with Image.open(io.BytesIO(base64.b64decode(payload['image']))) as image:
            self.assertEqual(image.format, 'JPEG')
            self.assertEqual(image.size, (32, 32))

    def test_reasoning_is_removed_before_json_validation(self):
        self.model_reply(text='<think>Internal reasoning, not data</think>\n' + json.dumps(EXAMPLE))
        response = self.upload()
        self.assertEqual(response.json(), EXAMPLE)
        self.assertNotIn('Internal reasoning', response.text)

    def test_reasoning_without_opening_tag_can_end_with_final_answer(self):
        self.model_reply(text='Prefilled thinking block\n</think>\n' + json.dumps(EXAMPLE))
        self.assertEqual(self.upload().json(), EXAMPLE)

    def test_unfinished_reasoning_or_json_fragments_are_not_answers(self):
        for text in ('<think>' + json.dumps(EXAMPLE), 'Some thoughts ' + json.dumps(EXAMPLE), '[',
                     json.dumps(EXAMPLE) + ' trailing explanation'):
            with self.subTest(text=text[:15]):
                self.model_reply(text=text)
                self.assertEqual(self.upload().status_code, 502)

    def test_tour_preserves_every_stop_and_empty_value(self):
        self.model_reply(TOUR)
        self.assertEqual(self.upload().json(), TOUR)
        self.assertEqual(len(self.calls), 1)

    def test_no_event_keeps_exact_empty_object_without_placeholder(self):
        for value in ({}, EMPTY):
            self.model_reply(value)
            response = self.upload()
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), EMPTY)
        self.calls.clear()
        self.assertEqual(self.client.post('/api/forward', json=EMPTY).status_code, 422)
        self.assertEqual(self.calls, [])

    def test_missing_or_null_fields_receive_only_empty_defaults(self):
        self.model_reply({'name': 'Poster', 'type': None, 'events': [
            {'date': {'start': '2027-04-12'}, 'location': None},
            {'date': None, 'location': {'city': 'Hamburg'}},
        ], 'artists': [{'name': 'Example Band', 'genre': None}],
            'tickets': None, 'organizer': None, 'socials': None})
        response = self.upload()
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertNotIn('null', response.text)
        self.assertEqual(data['type'], 'OTHER')
        self.assertEqual(data['tickets'], EMPTY['tickets'])
        self.assertEqual(data['organizer'], EMPTY['organizer'])
        self.assertEqual(data['socials'], EMPTY['socials'])
        self.assertEqual(data['artists'], [{'name': 'Example Band', 'genre': ''}])
        self.assertEqual(data['events'], [
            {'date': {'start': '2027-04-12', 'end': '', 'doorsOpen': ''},
             'location': {'venue': '', 'city': '', 'country': ''}},
            {'date': {'start': '', 'end': '', 'doorsOpen': ''},
             'location': {'venue': '', 'city': 'Hamburg', 'country': ''}},
        ])

    def test_empty_array_placeholders_are_removed(self):
        self.model_reply({'events': [{}], 'artists': [{}], 'extraInfo': ['']})
        self.assertEqual(self.upload().json(), EMPTY)

    def test_invalid_event_shapes_types_and_extra_fields_are_rejected(self):
        for value in ([], [EXAMPLE], {'type': 'Party'}, {'invented': 'data'},
                      {'events': [None]}, {'events': [{'date': []}]},
                      {'tickets': {'price': 12}}, {'tickets': {'presale': 'false'}},
                      {'artists': [{'name': 'Test', 'invented': 'genre'}]}):
            with self.subTest(value=value):
                self.model_reply(value)
                self.assertEqual(self.upload().status_code, 502)

    def test_explicit_default_template_still_gets_event_rules(self):
        self.model_reply(EXAMPLE)
        response = self.upload(template=DEFAULT_TEMPLATE)
        self.assertEqual(response.json(), EXAMPLE)
        instructions = json.loads(self.calls[0].content)['instructions']
        self.assertIn('Gib niemals null aus', instructions)
        self.assertNotIn('must be null', instructions)

    def test_custom_nested_template_and_optional_fields(self):
        template = {'title': 'verbatim-string', 'tickets': [{'amount': 'number', 'label': 'verbatim-string'}], 'contact': 'email-address'}
        value = {'title': 'Example', 'tickets': [{'amount': 12, 'label': 'VVK'}]}
        self.model_reply(value)
        response = self.upload(template=template)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {**value, 'contact': None})
        payload = json.loads(self.calls[0].content)
        self.assertEqual(payload['template'], template)
        self.assertNotIn('ALLE erkannten Termine', payload['instructions'])
        self.assertIn('Missing, illegible', payload['instructions'])

    def test_custom_array_template_preserves_its_shape(self):
        template = [{'name': 'verbatim-string'}]
        value = [{'name': 'Test'}]
        self.model_reply(value)
        self.assertEqual(self.upload(template=template).json(), value)

    def test_custom_template_rejects_unrequested_fields_and_wrong_types(self):
        for data in ({'name': 123}, {'name': 'Test', 'invented': 'extra'}):
            self.model_reply(data)
            self.assertEqual(self.upload(template={'name': 'verbatim-string'}).status_code, 502)

    def test_invalid_template_rejected_before_model_request(self):
        for template in ('not JSON', {}, [], {'name': 'unsupported-type'}, {'name': None}, 'x' * 50001):
            with self.subTest(template=str(template)[:30]):
                self.assertEqual(self.upload(template=template).status_code, 422)
        self.assertEqual(self.calls, [])

    def test_empty_missing_oversized_and_fake_images_do_not_call_model(self):
        for data, status in ((b'', 400), (b'x' * (1024 * 1024 + 1), 413), (b'fake', 415),
                             (image_bytes('GIF'), 415), (image_bytes()[:30], 415)):
            self.assertEqual(self.upload(data).status_code, status)
        self.assertEqual(self.client.post('/api/analyze').status_code, 422)
        self.assertEqual(self.calls, [])

    def test_valid_image_formats_and_pixel_limit(self):
        self.model_reply()
        for format in ('JPEG', 'PNG', 'WEBP'):
            self.assertEqual(self.upload(image_bytes(format)).status_code, 200)
        self.calls.clear()
        with patch('app.services.MAX_IMAGE_PIXELS', 100):
            self.assertEqual(self.upload().status_code, 413)
        self.assertEqual(self.calls, [])

    def test_animated_upload_rejected(self):
        output = io.BytesIO()
        Image.new('RGB', (32, 32), 'red').save(output, format='WEBP', save_all=True,
            append_images=[Image.new('RGB', (32, 32), 'blue')], duration=100, loop=0)
        self.assertEqual(self.upload(output.getvalue()).status_code, 415)
        self.assertEqual(self.calls, [])

    def test_invalid_event_rejects_entire_tour(self):
        invalid = copy.deepcopy(TOUR)
        invalid['events'][1]['date']['start'] = '2027-02-30'
        self.model_reply(invalid)
        response = self.upload()
        self.assertEqual(response.status_code, 502)
        self.assertIn('events.1.date.start', response.json()['detail'])

    def test_malformed_envelopes_and_model_mismatch_rejected(self):
        for changes in ({'model': 'other-model'}, {'reasoning_enabled': False}, {'reasoning_enabled': None},
                        {'finish_reason': None}, {'text': None}, {'text': ''}):
            self.model_reply(**changes)
            self.assertEqual(self.upload().status_code, 502)
        for body in ([], 'not JSON'):
            self.reply = lambda request: httpx.Response(200, json=body)
            self.assertEqual(self.upload().status_code, 502)
        self.reply = lambda request: httpx.Response(200, text='not JSON')
        self.assertEqual(self.upload().status_code, 502)

    def test_truncated_answer_is_never_returned_as_complete(self):
        self.model_reply(TOUR, finish_reason='length')
        response = self.upload()
        self.assertEqual(response.status_code, 502)
        self.assertIn('Ausgabelimit', response.json()['detail'])
        self.assertEqual(len(self.calls), 1)

    def test_mlx_connection_timeout_and_busy_errors(self):
        for upstream, expected in ((429, 429), (504, 504), (500, 502), (404, 502)):
            self.reply = lambda request: httpx.Response(upstream, text='private model details')
            response = self.upload()
            self.assertEqual(response.status_code, expected)
            self.assertNotIn('private model details', response.text)
        for error_type, expected in ((httpx.ConnectError, 503), (httpx.ReadTimeout, 504)):
            def fail(request):
                raise error_type('failure', request=request)
            self.reply = fail
            self.assertEqual(self.upload().status_code, expected)

    def test_forward_single_tour_and_custom_results_unchanged(self):
        for payload in (EXAMPLE, TOUR, {'title': 'Test', 'custom': [None, {'price': 0}]}, {'available': False}):
            self.calls.clear()
            self.reply = lambda request: httpx.Response(201)
            response = self.client.post('/api/forward', json=payload)
            self.assertEqual(response.json(), {'status': 'forwarded', 'backend_status': 201})
            self.assertEqual(len(self.calls), 1)
            self.assertEqual(str(self.calls[0].url), self.settings.backend_url)
            self.assertEqual(json.loads(self.calls[0].content), payload)
            self.assertEqual(self.calls[0].headers['authorization'], 'Bearer test-only-token')

    def test_caller_fields_never_override_configured_backend_destination(self):
        self.reply = lambda request: httpx.Response(204)
        self.client.post('/api/forward', json={'backend_url': 'http://untrusted.test'})
        self.assertEqual(str(self.calls[0].url), self.settings.backend_url)

    def test_empty_results_and_missing_backend_do_not_forward(self):
        for payload in ({}, [], EMPTY, {'anything': None}):
            self.assertEqual(self.client.post('/api/forward', json=payload).status_code, 422)
        with TestClient(create_app(Settings(), self.transport)) as client:
            self.assertEqual(client.post('/api/forward', json=EXAMPLE).status_code, 503)
        self.assertEqual(self.calls, [])

    def test_backend_redirect_and_failure_not_retried(self):
        for code in (302, 400, 401, 500):
            self.calls.clear()
            self.reply = lambda request: httpx.Response(code, headers={'Location': 'http://other.test'}, text='private')
            response = self.client.post('/api/forward', json=EXAMPLE)
            self.assertEqual(response.status_code, 502)
            self.assertNotIn('private', response.text)
            self.assertEqual(len(self.calls), 1)
        for error_type, expected in ((httpx.ConnectError, 502), (httpx.ReadTimeout, 504)):
            self.calls.clear()
            def fail(request):
                raise error_type('failure', request=request)
            self.reply = fail
            self.assertEqual(self.client.post('/api/forward', json=EXAMPLE).status_code, expected)
            self.assertEqual(len(self.calls), 1)

    def test_configured_cors_origin(self):
        with TestClient(create_app(Settings(cors_origins=('http://localhost:5173',)), self.transport)) as client:
            response = client.options('/api/analyze', headers={'Origin': 'http://localhost:5173', 'Access-Control-Request-Method': 'POST'})
            self.assertEqual(response.headers['access-control-allow-origin'], 'http://localhost:5173')
