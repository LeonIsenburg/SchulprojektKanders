import json
import unittest

from app.extraction import final_json, normalize_output, parse_json, validate_template


class ExtractionTests(unittest.TestCase):
    def test_nested_arrays_enums_and_missing_fields(self):
        template = {'title': 'verbatim-string', 'tags': [['A', 'B']],
                    'rows': [{'amount': 'number', 'available': 'boolean'}], 'date': 'date'}
        validate_template(template)
        self.assertEqual(normalize_output(template, {'tags': ['A'], 'rows': [{'amount': 0, 'available': False}]}),
                         {'title': None, 'tags': ['A'], 'rows': [{'amount': 0, 'available': False}], 'date': None})
        self.assertEqual(normalize_output(template, {}), {'title': None, 'tags': [], 'rows': [], 'date': None})

    def test_types_are_not_guessed_or_coerced(self):
        for template, value in (({'price': 'number'}, {'price': '12'}),
                                ({'price': 'number'}, {'price': True}),
                                ({'kind': ['A', 'B']}, {'kind': 'C'}),
                                ({'name': 'string'}, {'name': 'X', 'extra': 'Y'})):
            with self.subTest(template=template, value=value), self.assertRaises(ValueError):
                normalize_output(template, value)

    def test_duplicate_keys_and_non_json_numbers_rejected(self):
        for value in ('{"name": "A", "name": "B"}', '{"price": NaN}', '{"price": Infinity}'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_json(value)

    def test_reasoning_delimiter_inside_extracted_text_is_preserved(self):
        value = {'quote': 'A literal </think> marker'}
        for text in (json.dumps(value), '```json\n' + json.dumps(value) + '\n```',
                     '<think>Internal text</think>\n' + json.dumps(value)):
            self.assertEqual(final_json(text), value)

    def test_templates_reject_bad_shapes_and_excessive_depth(self):
        deep = 'string'
        for _ in range(22):
            deep = {'nested': deep}
        for value in ({'': 'string'}, {'field': []}, {'field': ['A', 'A']}, {'field': 1}, deep):
            with self.subTest(value=str(value)[:50]), self.assertRaises(ValueError):
                validate_template(value)
