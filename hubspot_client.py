import http.client
import json
import os
import time
import urllib.error
import urllib.request

from contracts import ContractError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
NOTES_URL = "https://api.hubapi.com/crm/v3/objects/notes"
SEARCH_URL = "https://api.hubapi.com/crm/v3/objects/notes/search"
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

def read_contact_id(env_path=None):
    """Reads the optional HUBSPOT_CONTACT_ID from the .env file."""
    env_path = env_path or os.path.join(BASE_DIR, ".env")
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("HUBSPOT_CONTACT_ID="):
                return line.split("=", 1)[1].strip() or None
    return None

def build_payload(row, ai, contact_id=None):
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
    if contact_id:
        payload["associations"] = [
            {
                "to": {"id": contact_id},
                "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 202}],
            }
        ]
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


def find_note(visit_id, token, url=SEARCH_URL, timeout=15):
    """Looks in HubSpot for a note that already carries this visit id.

    Returns the note id, or None if there is no such note.
    Raises RuntimeError if the search itself fails.
    """
    body = {"query": visit_id, "properties": ["hs_note_body"], "limit": 10}
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read())
    except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException,
            json.JSONDecodeError) as error:
        raise RuntimeError(f"search failed: {error}")

    for item in data.get("results", []):
        text = (item.get("properties") or {}).get("hs_note_body") or ""
        if f"Visit {visit_id} |" in text:
            return item.get("id")
    return None


def _failure(status, attempts, error):
    return {"ok": False, "status": status, "note_id": None, "attempts": attempts,
            "error": error, "recovered": False}


def send_note(payload, token, url=NOTES_URL, retries=2, pause=2, timeout=15,
              visit_id=None, lookup=None):
    """Posts one note and never raises on HTTP errors.

    Temporary errors (status 429 or 5xx, connection problems) are retried.
    If the request was sent but no clear answer came back (a timeout, a dropped
    connection), the note may exist already. In that case the visit id is looked up
    first, so a retry can never create a second note. Without a lookup there is no retry.

    Returns a dict: ok, status, note_id, attempts, error, recovered.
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
        unknown = False
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                status = response.status
                text = response.read().decode("utf-8")
            if status == 201:
                return {"ok": True, "status": status, "note_id": json.loads(text).get("id"),
                        "attempts": attempts, "error": None, "recovered": False}
            return _failure(status, attempts, f"expected status 201, got {status}")
        except urllib.error.HTTPError as error:
            status = error.code
            message = error.read().decode("utf-8", errors="replace")[:300]
            temporary = status == 429 or status >= 500
        except urllib.error.URLError as error:
            # The request never reached HubSpot (no connection, unknown host).
            status = None
            message = str(error)
            temporary = True
        except (TimeoutError, ConnectionError, http.client.HTTPException) as error:
            # The request was sent, but there was no clear answer. The note may exist.
            status = None
            message = str(error) or error.__class__.__name__
            temporary = True
            unknown = True

        if unknown:
            if lookup is None or visit_id is None:
                return _failure(None, attempts,
                                f"outcome unknown ({message}). Not retried, to avoid a "
                                f"duplicate note. Check HubSpot for the visit id.")
            try:
                found = lookup(visit_id)
            except RuntimeError as error:
                return _failure(None, attempts,
                                f"outcome unknown ({message}) and the check failed: {error}")
            if found:
                return {"ok": True, "status": None, "note_id": found, "attempts": attempts,
                        "error": None, "recovered": True}

        if temporary and attempts <= retries:
            time.sleep(pause)
            continue
        return _failure(status, attempts, message)