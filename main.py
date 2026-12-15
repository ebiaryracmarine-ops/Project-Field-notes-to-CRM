"""Day 3: one end-to-end run.

CSV file -> check input -> model -> check reply -> HubSpot note.
"""
import json
import os

from contracts import ContractError
from hubspot_client import build_payload, find_note, read_token, send_note
from input_loader import PROCESSED_PATH, load_processed_ids, load_rows
from llm_step import LLMError, analyse_note

# How many notes to send to HubSpot in this run. Use None to send all valid rows.
LIMIT = 1


def save_processed_ids(ids):
    os.makedirs(os.path.dirname(PROCESSED_PATH), exist_ok=True)
    with open(PROCESSED_PATH, "w", encoding="utf-8") as f:
        json.dump(sorted(ids), f, indent=2)


def main():
    processed = load_processed_ids()
    valid, problems = load_rows(processed_ids=processed)

    for p in problems:
        print(f"{p['status'].upper():<9} {p['visit_id']}: {p['reason']}")

    token = read_token()
    sent = failed = 0

    for row in valid:
        if LIMIT is not None and sent >= LIMIT:
            break
        visit_id = row["visit_id"]

        try:
            ai, attempts = analyse_note(row)
            payload = build_payload(row, ai)
        except (LLMError, ContractError) as error:
            print(f"FAILED    {visit_id}: {error}")
            failed += 1
            continue

        result = send_note(payload, token, visit_id=visit_id,
                           lookup=lambda vid: find_note(vid, token))
        if result["ok"]:
            processed.add(visit_id)
            save_processed_ids(processed)
            sent += 1
            how = " (found after a timeout, not sent twice)" if result["recovered"] else ""
            print(f"SENT      {visit_id}: note id {result['note_id']}, "
                  f"complaint flag {ai['complaint_flag']}{how}")
        else:
            failed += 1
            print(f"FAILED    {visit_id}: HubSpot status {result['status']}: {result['error']}")

    print()
    print(f"Done. Sent {sent}, failed {failed}, "
          f"rejected or skipped at input {len(problems)}.")


if __name__ == "__main__":
    main()