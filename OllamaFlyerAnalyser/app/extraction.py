"""NuExtract templates and strict parsing of final JSON, separate from reasoning."""

import json
import math
from pathlib import Path

from pydantic import JsonValue


JsonPayload = dict[str, JsonValue] | list[JsonValue]
TEXT_TYPES = {
    'string', 'verbatim-string', 'date', 'time', 'date-time', 'duration', 'country',
    'currency', 'language', 'language-tag', 'script', 'url', 'email-address',
    'phone-number', 'iban', 'bic', 'unit-code',
}
LEAF_TYPES = TEXT_TYPES | {'integer', 'number', 'boolean'}
MAX_TEMPLATE_CHARS = 50000


def parse_json(text: str):
    def reject_constant(_):
        raise ValueError('Nicht endliche Zahlen sind kein gültiges JSON.')

    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Doppelte JSON-Schlüssel sind nicht erlaubt.')
            result[key] = value
        return result

    return json.loads(text, parse_constant=reject_constant, object_pairs_hook=unique_keys)


def validate_template(template):
    if not isinstance(template, (dict, list)) or not template:
        raise ValueError('Die Vorlage muss ein nicht leeres JSON-Objekt oder eine Liste sein.')
    if len(json.dumps(template, ensure_ascii=False)) > MAX_TEMPLATE_CHARS:
        raise ValueError('Die Vorlage ist zu groß.')

    def visit(node, depth):
        if depth > 20:
            raise ValueError('Die Vorlage ist zu tief verschachtelt.')
        if isinstance(node, dict) and node:
            for key, value in node.items():
                if not isinstance(key, str) or not key.strip():
                    raise ValueError('Vorlagenfelder brauchen einen Namen.')
                visit(value, depth + 1)
        elif isinstance(node, list) and len(node) == 1:
            visit(node[0], depth + 1)
        elif isinstance(node, list) and len(node) > 1 and all(isinstance(value, str) for value in node):
            if len(set(node)) != len(node):
                raise ValueError('Enum-Werte müssen eindeutig sein.')
        elif isinstance(node, str) and (node in LEAF_TYPES or node.startswith('region:')):
            pass
        else:
            raise ValueError('Ungültiger NuExtract-Typ. Beispiel: {"name":"verbatim-string","items":["number"]}.')

    visit(template, 0)
    return template


DEFAULT_TEMPLATE = validate_template(parse_json((Path(__file__).with_name('event-template.json')).read_text()))


def normalize_output(template, value, path='Ergebnis', *, empty_values=False):
    """Fill absent values; the event contract uses empty strings/false instead of null."""
    if value is None:
        if isinstance(template, list) and len(template) == 1:
            return []
        if not empty_values:
            return None
        if isinstance(template, dict):
            value = {}
        elif isinstance(template, list):
            return 'OTHER'
        else:
            return False if template == 'boolean' else ''
    if isinstance(template, dict):
        if not isinstance(value, dict) or set(value) - set(template):
            raise ValueError(f'{path}: Objekt mit den Feldern der Vorlage erwartet.')
        return {key: normalize_output(child, value.get(key), f'{path}.{key}', empty_values=empty_values)
                for key, child in template.items()}
    if isinstance(template, list):
        if len(template) > 1:
            if empty_values and value == '':
                return 'OTHER'
            if not isinstance(value, str) or value not in template:
                raise ValueError(f'{path}: Wert passt nicht zur Auswahl in der Vorlage.')
            return value
        if not isinstance(value, list):
            raise ValueError(f'{path}: Liste erwartet.')
        if empty_values and any(child is None for child in value):
            raise ValueError(f'{path}: Leere Listenelemente sind keine erkannten Angaben.')
        return [normalize_output(template[0], child, f'{path}.{index}', empty_values=empty_values)
                for index, child in enumerate(value)]
    if template == 'boolean':
        valid = type(value) is bool
    elif template == 'integer':
        valid = type(value) is int
    elif template == 'number':
        valid = type(value) in (float, int) and math.isfinite(value)
    else:
        valid = isinstance(value, str)
    if not valid:
        raise ValueError(f'{path}: Wert passt nicht zum Vorlagentyp {template}.')
    return value


def final_json(text: str):
    """Ignore a completed reasoning block; never use reasoning as extracted data."""
    answer = text.strip()
    if not answer.startswith(('{', '[', '```json\n')) and '</think>' in answer:
        answer = answer.split('</think>', 1)[1].strip()
    elif answer.startswith('<think>'):
        raise ValueError('Reasoning wurde nicht abgeschlossen; keine finale JSON-Antwort.')
    if answer.startswith('```json\n') and answer.endswith('```'):
        answer = answer[8:-3].strip()
    if not answer.startswith(('{', '[')):
        raise ValueError('Keine finale JSON-Antwort nach dem Reasoning.')
    try:
        result = parse_json(answer)
    except (ValueError, RecursionError) as exc:
        raise ValueError('Die finale Modellantwort ist kein vollständiges, gültiges JSON.') from exc
    if not isinstance(result, (dict, list)):
        raise ValueError('Ein JSON-Objekt oder eine Liste wird erwartet.')
    return result


def has_data(value, *, empty_values=False):
    if isinstance(value, dict):
        if set(value) == set(DEFAULT_TEMPLATE):
            return any(has_data(child, empty_values=True) for key, child in value.items()
                       if key != 'type' or child != 'OTHER')
        return any(has_data(child, empty_values=empty_values) for child in value.values())
    if isinstance(value, list):
        return any(has_data(child, empty_values=empty_values) for child in value)
    return value is not None and value != '' and not (empty_values and value is False)
