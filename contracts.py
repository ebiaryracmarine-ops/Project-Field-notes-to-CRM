import re
from datetime import date

ALLOWED_ROLES = ["physician", "nurse", "lab manager", "pharmacist"]
ALLOWED_SENTIMENTS = ["positive", "neutral", "negative"]

INPUT_FIELDS = ["visit_id", "visit_date", "rep_id", "hcp_role", "note_text"]
OUTPUT_FIELDS = ["topic", "sentiment", "objection", "next_step", "complaint_flag", "summary"]


class ContractError(Exception):
    """A record broke a contract. The message says why."""


def check_input_row(row):
    """Contract 1. Returns a cleaned row or raises ContractError."""
    clean = {}
    for field in INPUT_FIELDS:
        value = row.get(field)
        if value is None or str(value).strip() == "":
            raise ContractError(f"missing field: {field}")
        clean[field] = str(value).strip()

    if not re.fullmatch(r"V\d{3}", clean["visit_id"]):
        raise ContractError("visit_id must be the letter V and three digits")

    try:
        date.fromisoformat(clean["visit_date"])
    except ValueError:
        raise ContractError("visit_date is not a real date in the format YYYY-MM-DD")

    if not clean["rep_id"].isdigit() or int(clean["rep_id"]) < 100:
        raise ContractError("rep_id must be a whole number of 100 or higher")
    clean["rep_id"] = int(clean["rep_id"])

    if clean["hcp_role"] not in ALLOWED_ROLES:
        raise ContractError(f"hcp_role must be one of: {', '.join(ALLOWED_ROLES)}")

    if not 20 <= len(clean["note_text"]) <= 1500:
        raise ContractError("note_text must be between 20 and 1500 characters")

    return clean


def check_llm_output(data):
    """Contract 2. Returns the six known fields or raises ContractError."""
    if not isinstance(data, dict):
        raise ContractError("output must be one JSON object")

    for field in OUTPUT_FIELDS:
        if field not in data:
            raise ContractError(f"missing field: {field}")

    if not isinstance(data["topic"], str) or not 1 <= len(data["topic"].strip()) <= 80:
        raise ContractError("topic must be text of 1 to 80 characters")

    if data["sentiment"] not in ALLOWED_SENTIMENTS:
        raise ContractError(f"sentiment must be one of: {', '.join(ALLOWED_SENTIMENTS)}")

    if data["objection"] is not None and not isinstance(data["objection"], str):
        raise ContractError("objection must be text or null")

    if not isinstance(data["next_step"], str) or not 1 <= len(data["next_step"].strip()) <= 200:
        raise ContractError("next_step must be text of 1 to 200 characters")

    if not isinstance(data["complaint_flag"], bool):
        raise ContractError("complaint_flag must be true or false")

    if not isinstance(data["summary"], str) or not data["summary"].strip():
        raise ContractError("summary must be text")
    if len(data["summary"].split()) > 30:
        raise ContractError("summary must be 30 words or fewer")

    return {field: data[field] for field in OUTPUT_FIELDS}