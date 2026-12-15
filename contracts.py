"""The checks for Contract 1 (the input row) and Contract 2 (the model's answer).

The allowed values live here, in one place. The wording matches contracts.md.
"""
import re
from datetime import date

# Allowed values
ALLOWED_ROLES = ["physician", "nurse", "lab manager", "pharmacist"]
ALLOWED_SENTIMENTS = ["positive", "neutral", "negative"]

# The fields each contract asks for
INPUT_FIELDS = ["visit_id", "visit_date", "rep_id", "hcp_role", "note_text"]
OUTPUT_FIELDS = ["topic", "sentiment", "objection", "next_step", "complaint_flag", "summary"]


class ContractError(Exception):
    """A record broke a contract. The message says which rule and why."""


def check_input_row(row):
    """Contract 1. Returns a cleaned row, or raises ContractError."""
    clean = {}

    # 1. Every field must be there and not empty
    for field in INPUT_FIELDS:
        value = row.get(field)
        if value is None or str(value).strip() == "":
            raise ContractError(f"missing field: {field}")
        clean[field] = str(value).strip()

    # 2. visit_id: the letter V and three digits
    if not re.fullmatch(r"V\d{3}", clean["visit_id"]):
        raise ContractError("visit_id must be the letter V and three digits")

    # 3. visit_date: a real date written YYYY-MM-DD
    try:
        date.fromisoformat(clean["visit_date"])
    except ValueError:
        raise ContractError("visit_date is not a real date in the format YYYY-MM-DD")

    # 4. rep_id: a whole number of 100 or higher (stored as a number from here on)
    if not clean["rep_id"].isdigit() or int(clean["rep_id"]) < 100:
        raise ContractError("rep_id must be a whole number of 100 or higher")
    clean["rep_id"] = int(clean["rep_id"])

    # 5. hcp_role: one of the allowed roles
    if clean["hcp_role"] not in ALLOWED_ROLES:
        raise ContractError(f"hcp_role must be one of: {', '.join(ALLOWED_ROLES)}")

    # 6. note_text: 20 to 1500 characters
    if not 20 <= len(clean["note_text"]) <= 1500:
        raise ContractError("note_text must be between 20 and 1500 characters")

    return clean


def check_llm_output(data):
    """Contract 2. Returns the six known fields, or raises ContractError."""
    # It must be one JSON object
    if not isinstance(data, dict):
        raise ContractError("output must be one JSON object")

    # All six fields must be there
    for field in OUTPUT_FIELDS:
        if field not in data:
            raise ContractError(f"missing field: {field}")

    # topic: text of 1 to 80 characters
    if not isinstance(data["topic"], str) or not 1 <= len(data["topic"].strip()) <= 80:
        raise ContractError("topic must be text of 1 to 80 characters")

    # sentiment: only the allowed values
    if data["sentiment"] not in ALLOWED_SENTIMENTS:
        raise ContractError(f"sentiment must be one of: {', '.join(ALLOWED_SENTIMENTS)}")

    # objection: text, or null when there is none
    if data["objection"] is not None and not isinstance(data["objection"], str):
        raise ContractError("objection must be text or null")

    # next_step: text of 1 to 200 characters
    if not isinstance(data["next_step"], str) or not 1 <= len(data["next_step"].strip()) <= 200:
        raise ContractError("next_step must be text of 1 to 200 characters")

    # complaint_flag: true or false (not the words "true" or "false" as text)
    if not isinstance(data["complaint_flag"], bool):
        raise ContractError("complaint_flag must be true or false")

    # summary: text of 30 words or fewer
    if not isinstance(data["summary"], str) or not data["summary"].strip():
        raise ContractError("summary must be text")
    if len(data["summary"].split()) > 30:
        raise ContractError("summary must be 30 words or fewer")

    # Keep only the six known fields. Any extra field is dropped.
    return {field: data[field] for field in OUTPUT_FIELDS}