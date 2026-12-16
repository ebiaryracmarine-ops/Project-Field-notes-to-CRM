"""Tests with fake replies. Nothing here calls the model or HubSpot, and nothing is sent anywhere.

Run this file with the play button in VS Code. Success ends with the word OK.
"""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_DIR)

import hubspot_client  # noqa: E402
import main  # noqa: E402
import records  # noqa: E402
from contracts import ContractError, check_input_row  # noqa: E402
from hubspot_client import build_payload, find_note, send_note  # noqa: E402
from input_loader import load_rows  # noqa: E402
from llm_step import LLMError, analyse_note, build_messages  # noqa: E402

# Keep test runs away from the real output folder.
records.OUTPUT_DIR = tempfile.mkdtemp()

def read_json(name):
    with open(os.path.join(PROJECT_DIR, "examples", name), encoding="utf-8") as f:
        return json.load(f)


GOOD_REPLY = json.dumps(read_json("llm_response.json"))
GOOD_ROW = {"visit_id": "V009", "visit_date": "2026-11-06", "rep_id": 101,
            "hcp_role": "nurse",
            "note_text": "Two boxes arrived damaged and one had a broken seal. She needs a replacement."}


class FakeResponse:
    """Stands in for what HubSpot sends back."""

    def __init__(self, status=201, body=None):
        self.status = status
        self._body = json.dumps(body if body is not None else {"id": "555"}).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def http_error(code):
    return urllib.error.HTTPError("https://fake", code, "error", {}, io.BytesIO(b'{"message": "x"}'))


def fake_model(*replies):
    """A fake model that gives the listed replies one after the other."""
    remaining = iter(replies)
    calls = []

    def ask(messages):
        calls.append(messages)
        return next(remaining)

    ask.calls = calls
    return ask


class TestInput(unittest.TestCase):
    """Contract 1: missing field, invalid type, duplicate record."""

    def test_the_csv_gives_24_valid_rows_and_6_problems(self):
        valid, problems = load_rows(processed_ids=set())
        self.assertEqual(len(valid), 24)
        self.assertEqual(len(problems), 6)

    def test_missing_field(self):
        row = read_json("input_invalid.json")
        with self.assertRaisesRegex(ContractError, "missing field: note_text"):
            check_input_row(row)

    def test_invalid_values(self):
        base = read_json("input_valid.json")
        cases = {"visit_date": "14/12/2026", "rep_id": "seven", "hcp_role": "janitor",
                 "note_text": "ok", "visit_id": "9"}
        for field, bad_value in cases.items():
            with self.subTest(field=field):
                with self.assertRaises(ContractError):
                    check_input_row({**base, field: bad_value})

    def test_duplicate_in_the_file_is_skipped(self):
        _, problems = load_rows(processed_ids=set())
        skipped = [p for p in problems if p["status"] == "skipped"]
        self.assertEqual([p["visit_id"] for p in skipped], ["V003"])

    def test_visit_already_sent_in_an_earlier_run_is_skipped(self):
        valid, problems = load_rows(processed_ids={"V001", "V002"})
        self.assertEqual(len(valid), 22)
        self.assertNotIn("V001", [r["visit_id"] for r in valid])


class TestModelReply(unittest.TestCase):
    """Contract 2: not valid JSON, missing field, wrong value, one retry."""

    def test_only_the_role_and_the_note_text_are_sent_to_the_model(self):
        user_message = build_messages(GOOD_ROW)[1]["content"]
        self.assertIn("nurse", user_message)
        self.assertNotIn("V009", user_message)
        self.assertNotIn("2026", user_message)
        self.assertNotIn("101", user_message)

    def test_good_reply_needs_one_attempt(self):
        result, attempts = analyse_note(GOOD_ROW, ask=fake_model(GOOD_REPLY))
        self.assertEqual(attempts, 1)
        self.assertTrue(result["complaint_flag"])

    def test_reply_that_is_not_valid_json_is_retried_once(self):
        ask = fake_model("Here is the result: " + GOOD_REPLY, GOOD_REPLY)
        _, attempts = analyse_note(GOOD_ROW, ask=ask)
        self.assertEqual(attempts, 2)
        retry_message = ask.calls[1][-1]["content"]
        self.assertIn("not valid JSON", retry_message)

    def test_reply_with_a_missing_field_is_retried_once(self):
        broken = json.loads(GOOD_REPLY)
        del broken["next_step"]
        ask = fake_model(json.dumps(broken), GOOD_REPLY)
        _, attempts = analyse_note(GOOD_ROW, ask=ask)
        self.assertEqual(attempts, 2)
        self.assertIn("next_step", ask.calls[1][-1]["content"])

    def test_reply_with_a_wrong_value_is_retried_once(self):
        broken = json.loads(GOOD_REPLY)
        broken["sentiment"] = "angry"
        _, attempts = analyse_note(GOOD_ROW, ask=fake_model(json.dumps(broken), GOOD_REPLY))
        self.assertEqual(attempts, 2)

    def test_two_bad_replies_mark_the_row_failed(self):
        broken = json.loads(GOOD_REPLY)
        del broken["summary"]
        ask = fake_model(json.dumps(broken), json.dumps(broken))
        with self.assertRaises(LLMError):
            analyse_note(GOOD_ROW, ask=ask)
        self.assertEqual(len(ask.calls), 2)

    def test_extra_fields_are_ignored(self):
        extra = json.loads(GOOD_REPLY)
        extra["confidence"] = 0.9
        result, _ = analyse_note(GOOD_ROW, ask=fake_model(json.dumps(extra)))
        self.assertNotIn("confidence", result)


class TestHubSpotNote(unittest.TestCase):
    """Contract 3: the note that is built, and the notes that are never sent."""

    def test_the_note_matches_the_example(self):
        payload = build_payload(GOOD_ROW, json.loads(GOOD_REPLY))
        self.assertEqual(payload, read_json("output_record.json"))

    def test_a_note_without_the_visit_id_is_never_sent(self):
        payload = {"properties": {"hs_timestamp": "x", "hs_note_body": "no id here"}}
        with self.assertRaises(ContractError):
            hubspot_client.check_payload(payload, "V009")

    def test_an_empty_note_is_never_sent(self):
        payload = {"properties": {"hs_timestamp": "x", "hs_note_body": "   "}}
        with self.assertRaises(ContractError):
            hubspot_client.check_payload(payload, "V009")


class TestHubSpotSending(unittest.TestCase):
    """Destination failures. The fake replaces the real internet call."""

    PAYLOAD = {"properties": {"hs_timestamp": "2026-11-06T09:00:00Z",
                              "hs_note_body": "Visit V009 | x"}}

    def send(self, outcomes, **options):
        with mock.patch("urllib.request.urlopen", side_effect=outcomes) as fake:
            result = send_note(self.PAYLOAD, "token", pause=0, **options)
        return result, fake.call_count

    def test_success(self):
        result, calls = self.send([FakeResponse(201, {"id": "777"})])
        self.assertTrue(result["ok"])
        self.assertEqual((result["note_id"], calls), ("777", 1))

    def test_server_error_is_retried_twice_then_reported(self):
        result, calls = self.send([http_error(500)] * 3)
        self.assertFalse(result["ok"])
        self.assertEqual((result["status"], calls), (500, 3))

    def test_server_error_then_success(self):
        result, calls = self.send([http_error(503), FakeResponse(201)])
        self.assertTrue(result["ok"])
        self.assertEqual(calls, 2)

    def test_rate_limit_is_retried(self):
        _, calls = self.send([http_error(429)] * 3)
        self.assertEqual(calls, 3)

    def test_wrong_token_is_not_retried(self):
        result, calls = self.send([http_error(401)])
        self.assertEqual((result["status"], calls), (401, 1))

    def test_no_connection_is_retried_because_nothing_was_sent(self):
        result, calls = self.send([urllib.error.URLError("no connection")] * 3)
        self.assertFalse(result["ok"])
        self.assertEqual(calls, 3)

    def test_timeout_without_a_lookup_is_not_retried(self):
        result, calls = self.send([TimeoutError("timed out")])
        self.assertFalse(result["ok"])
        self.assertEqual(calls, 1)
        self.assertIn("outcome unknown", result["error"])

    def test_timeout_where_the_note_was_created_is_not_sent_twice(self):
        result, calls = self.send([TimeoutError("timed out")], visit_id="V009",
                                  lookup=lambda visit_id: "4242")
        self.assertTrue(result["ok"])
        self.assertTrue(result["recovered"])
        self.assertEqual((result["note_id"], calls), ("4242", 1))

    def test_timeout_where_no_note_exists_is_retried(self):
        result, calls = self.send([TimeoutError("timed out"), FakeResponse(201, {"id": "9"})],
                                  visit_id="V009", lookup=lambda visit_id: None)
        self.assertTrue(result["ok"])
        self.assertFalse(result["recovered"])
        self.assertEqual(calls, 2)

    def test_timeout_when_the_check_fails_too_is_not_retried(self):
        def broken_lookup(visit_id):
            raise RuntimeError("search failed")

        result, calls = self.send([TimeoutError("timed out")], visit_id="V009",
                                  lookup=broken_lookup)
        self.assertFalse(result["ok"])
        self.assertEqual(calls, 1)
        self.assertIn("check failed", result["error"])

    def test_find_note_recognises_the_visit_id(self):
        found = {"results": [{"id": "31", "properties": {"hs_note_body": "<p>Visit V009 | 2026-11-06 | nurse</p>"}},
                             {"id": "32", "properties": {"hs_note_body": "Visit V0099 | x"}}]}
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(200, found)):
            self.assertEqual(find_note("V009", "token"), "31")
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(200, {"results": []})):
            self.assertIsNone(find_note("V009", "token"))

    def test_find_note_reports_a_failed_search(self):
        with mock.patch("urllib.request.urlopen", side_effect=http_error(403)):
            with self.assertRaises(RuntimeError):
                find_note("V009", "token")


class TestWholeRun(unittest.TestCase):
    """The main program, with a fake model and a fake HubSpot."""

    def test_invalid_rows_never_reach_hubspot(self):
        sent = []

        def fake_send(payload, token, **options):
            sent.append(payload["properties"]["hs_note_body"])
            return {"ok": True, "status": 201, "note_id": str(len(sent)), "attempts": 1,
                    "error": None, "recovered": False}

        ai = json.loads(GOOD_REPLY)
        with mock.patch.object(main, "LIMIT", None), \
                mock.patch.object(main, "load_processed_ids", return_value=set()), \
                mock.patch.object(main, "save_processed_ids"), \
                mock.patch.object(main, "read_token", return_value="token"), \
                mock.patch.object(main, "analyse_note", return_value=(ai, 1)), \
                mock.patch.object(main, "send_note", side_effect=fake_send), \
                mock.patch("builtins.print"):
            main.main()

        self.assertEqual(len(sent), 24)
        joined = "\n".join(sent)
        for bad_id in ["V025", "V026", "V027", "V029", "V030"]:
            self.assertNotIn(f"Visit {bad_id} ", joined)
        self.assertEqual(joined.count("Visit V003 "), 1)

    def test_a_failed_hubspot_call_is_not_marked_as_sent(self):
        saved = []
        failure = {"ok": False, "status": 500, "note_id": None, "attempts": 3,
                   "error": "x", "recovered": False}
        ai = json.loads(GOOD_REPLY)
        with mock.patch.object(main, "LIMIT", 1), \
                mock.patch.object(main, "load_processed_ids", return_value=set()), \
                mock.patch.object(main, "save_processed_ids", side_effect=saved.append), \
                mock.patch.object(main, "read_token", return_value="token"), \
                mock.patch.object(main, "analyse_note", return_value=(ai, 1)), \
                mock.patch.object(main, "send_note", return_value=failure), \
                mock.patch("builtins.print"):
            main.main()
        self.assertEqual(saved, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)