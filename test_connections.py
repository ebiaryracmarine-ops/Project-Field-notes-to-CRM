"""Day 2: test both connections WITHOUT the language model.

A pretend model reply from examples/llm_response.json stands in for the model.
Test 2 creates one real note in your HubSpot account each time you run it.
"""
import json
import os

from contracts import check_llm_output
from hubspot_client import build_payload, read_token, send_note
from input_loader import load_rows

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def report(name, passed, detail=""):
    print(f"{'PASS' if passed else 'FAIL'}  {name}  {detail}")


# Test 1: the source system
valid, problems = load_rows()
report("1 source loading", len(valid) == 24 and len(problems) == 6,
       f"(valid {len(valid)}, problems {len(problems)}, expected 24 and 6)")

# The pretend model reply, checked against Contract 2
with open(os.path.join(BASE_DIR, "examples", "llm_response.json"), encoding="utf-8") as f:
    ai = check_llm_output(json.load(f))
row = next(r for r in valid if r["visit_id"] == "V009")
payload = build_payload(row, ai)
token = read_token()

# Test 2: the destination works
result = send_note(payload, token)
report("2 HubSpot accepts a note", result["ok"] and result["attempts"] == 1,
       f"(status {result['status']}, note id {result['note_id']})")
print("   error:", result["error"])

# Test 3: a server error is retried, then reported
result = send_note(payload, token, url="https://httpbin.org/status/500", pause=1)
report("3 server error is retried twice", not result["ok"] and result["attempts"] == 3,
       f"(status {result['status']}, attempts {result['attempts']})")
print("   error:", result["error"])

# Test 4: a wrong token is refused and not retried
result = send_note(payload, "wrong-token")
report("4 wrong token is refused, no retry", result["status"] == 401 and result["attempts"] == 1,
       f"(status {result['status']}, attempts {result['attempts']})")
print("   error:", result["error"])