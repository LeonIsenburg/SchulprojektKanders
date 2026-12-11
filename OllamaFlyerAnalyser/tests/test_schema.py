"""Event poster contract checks; no model calls."""

import copy
import json
from pathlib import Path
import unittest

from pydantic import ValidationError

from app.extraction import has_data
from app.schemas import ANALYSIS_ADAPTER, EventAnalysis


FIXTURES = Path(__file__).parent / "fixtures"


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((FIXTURES / "festival.json").read_text())

    def test_examples_roundtrip_without_enrichment(self):
        for path in [*FIXTURES.glob("*.json"), FIXTURES.parent.parent / "example-analysis.json"]:
            with self.subTest(path=path.name):
                data = json.loads(path.read_text())
                self.assertEqual(ANALYSIS_ADAPTER.dump_python(ANALYSIS_ADAPTER.validate_python(data), mode="json"), data)

    def test_published_schema_matches_api(self):
        published = json.loads((FIXTURES.parent.parent / "analysis.schema.json").read_text())
        self.assertEqual(published, ANALYSIS_ADAPTER.json_schema())

    def test_tour_keeps_unmatched_dates_locations_and_repeated_venues(self):
        tour = json.loads((FIXTURES / "tour.json").read_text())
        result = EventAnalysis.model_validate(tour)
        self.assertEqual(result.type, "TOUR")
        self.assertEqual(len(result.events), 5)
        self.assertEqual(result.events[2].date.start, "")
        self.assertEqual(result.events[2].location.city, "Hamburg")
        self.assertEqual(result.events[3].date.start, "2027-04-12")
        self.assertEqual(result.events[3].location.city, "")
        self.assertEqual(result.events[0].location, result.events[4].location)
        self.assertNotEqual(result.events[0].date.start, result.events[4].date.start)
        self.assertTrue(all(event.date.doorsOpen == "" for event in result.events))
        self.assertTrue(all(event.location.country == "" for event in result.events))
        self.assertEqual(result.tickets.price, "")
        self.assertFalse(result.tickets.presale)

    def test_missing_and_additional_fields_are_rejected_at_every_level(self):
        paths = [(), ("events", 0), ("events", 0, "date"), ("events", 0, "location"),
                 ("artists", 0), ("tickets",), ("organizer",), ("socials",)]
        for path in paths:
            for operation in ("missing", "additional"):
                with self.subTest(path=path, operation=operation):
                    data = copy.deepcopy(self.data)
                    target = data
                    for key in path:
                        target = target[key]
                    if operation == "missing":
                        del target[next(iter(target))]
                    else:
                        target["unexpected"] = "value"
                    with self.assertRaises(ValidationError):
                        EventAnalysis.model_validate(data)

    def test_only_requested_event_types_are_allowed(self):
        for value in ("FESTIVAL", "CONCERT", "TOUR", "OTHER"):
            self.assertEqual(EventAnalysis.model_validate({**self.data, "type": value}).type, value)
        for value in (None, "", "festival", "Party", "Konzert"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                EventAnalysis.model_validate({**self.data, "type": value})

    def test_invalid_dates_and_times_are_rejected(self):
        for field, values in {"start": ("2026-02-29", "2026-13-01", "0000-07-10", 20260710),
                              "doorsOpen": ("24:00", "16:60", "16:00:00", "4 PM", None)}.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    data = copy.deepcopy(self.data)
                    data["events"][0]["date"][field] = value
                    with self.assertRaises(ValidationError):
                        EventAnalysis.model_validate(data)

    def test_end_before_start_is_rejected(self):
        self.data["events"][0]["date"]["end"] = "2026-07-09"
        with self.assertRaises(ValidationError):
            EventAnalysis.model_validate(self.data)

    def test_partial_dates_and_unknown_times_do_not_invent_a_year_or_midnight(self):
        self.data["events"][0]["date"] = {"start": "10.07.", "end": "", "doorsOpen": ""}
        result = EventAnalysis.model_validate(self.data)
        self.assertEqual(result.events[0].date.start, "10.07.")
        self.assertEqual(result.events[0].date.end, "")
        self.assertEqual(result.events[0].date.doorsOpen, "")

    def test_price_remains_text_and_presale_is_strictly_boolean(self):
        for value in ("", "0", "89,90", "20–30"):
            self.data["tickets"]["price"] = value
            self.assertEqual(EventAnalysis.model_validate(self.data).tickets.price, value)
        for key, values in {"price": (None, 0, 89.9, True), "presale": (None, "true", "false", 0, 1)}.items():
            for value in values:
                data = copy.deepcopy(self.data)
                data["tickets"][key] = value
                with self.subTest(key=key, value=value), self.assertRaises(ValidationError):
                    EventAnalysis.model_validate(data)

    def test_nulls_are_not_part_of_the_output_contract(self):
        for key in self.data:
            with self.subTest(key=key), self.assertRaises(ValidationError):
                EventAnalysis.model_validate({**self.data, key: None})

    def test_empty_fallback_does_not_count_as_data_but_zero_price_does(self):
        empty = json.loads((FIXTURES / "empty.json").read_text())
        self.assertFalse(has_data(empty))
        self.assertTrue(has_data({"available": False}))  # A custom template uses null for unknowns.
        self.assertTrue(has_data({"price": 0}))
        empty["tickets"]["price"] = "0"
        self.assertTrue(has_data(empty))


if __name__ == "__main__":
    unittest.main()
