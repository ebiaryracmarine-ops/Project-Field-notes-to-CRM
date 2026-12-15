import json
import os
import time
import urllib.error
import urllib.request

from contracts import ContractError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
NOTES_URL = "https://api.hubapi.com/crm/v3/objects/notes"
MAX_BODY_CHARS = 5000


def read_token(env_path=None):
    """Reads HUBSPOT_TOKEN from the .env file. The token is never printed."""
    env_path = env_path or os.path.join(BASE_DIR, ".env")
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("HUBSPOT_TOKEN="):
                token = line.split("=", 1)[1].strip()
                if token:
                    return token
    raise RuntimeError("HUBSPOT_TOKEN is missing or empty in .env")


def build_payload(row, ai):
    """Contract 3. Builds the HubSpot note from a checked row and a checked model reply."""
    objection = ai["objection"] or "none"
    flag = "YES - needs human review" if ai["complaint_flag"] else "no"
    body = (
        f"Visit {row['visit_id']} | {row['visit_date']} | {row['hcp_role']} | rep {row['rep_id']}\n"
        f"Topic: {ai['topic']}\n"
        f"Sentiment: {ai['sentiment']}\n"
        f"Objection: {objection}\n"
        f"Next step: {ai['next_step']}\n"
        f"Summary: {ai['summary']}\n"
        f"Complaint flag: {flag}"
    )
    payload = {
        "properties": {
            "hs_timestamp": f"{row['visit_date']}T09:00:00Z",
            "hs_note_body": body,
        }
    }
    check_payload(payload, row["visit_id"])
    return payload


def check_payload(payload, visit_id):
    """A note that breaks Contract 3 is never sent."""
    body = payload["properties"]["hs_note_body"]
    if not body.strip():
        raise ContractError(f"{visit_id}: note body is empty")
    if visit_id not in body.splitlines()[0]:
        raise ContractError(f"{visit_id}: visit id is missing from the first line of the note")
    if len(body) > MAX_BODY_CHARS:
        raise ContractError(f"{visit_id}: note body is longer than {MAX_BODY_CHARS} characters")


def send_note(payload, token, url=NOTES_URL, retries=2, pause=2, timeout=15):
    """Posts one note. Retries temporary errors (timeout, 429, 5xx). Never raises on HTTP errors.

    Returns a dict: ok, status, note_id, attempts, error.
    """
    attempts = 0
    while True:
        attempts += 1
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                status = response.status
                text = response.read().decode("utf-8")
            if status == 201:
                return {"ok": True, "status": status, "note_id": json.loads(text).get("id"),
                        "attempts": attempts, "error": None}
            return {"ok": False, "status": status, "note_id": None, "attempts": attempts,
                    "error": f"expected status 201, got {status}"}
        except urllib.error.HTTPError as error:
            status = error.code
            message = error.read().decode("utf-8", errors="replace")[:300]
            temporary = status == 429 or status >= 500
        except (urllib.error.URLError, TimeoutError) as error:
            status = None
            message = str(error)
            temporary = True

        if temporary and attempts <= retries:
            time.sleep(pause)
            continue
        return {"ok": False, "status": status, "note_id": None, "attempts": attempts,
                "error": message}