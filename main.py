"""One end-to-end run.

CSV file -> check input -> model -> check reply -> HubSpot note.
Every step is written to the run log. Problems go to output/failed.json.
Every note leaves a small evidence file in output/evidence/.
"""
import json
import os

from contracts import ContractError
from hubspot_client import build_payload, find_note, read_token, send_note
from input_loader import PROCESSED_PATH, load_processed_ids, load_rows
from llm_step import LLMError, analyse_note
from records import log, save_evidence, save_failed

# How many notes to send to HubSpot in this run. Use None to send all valid rows.
LIMIT = 1


def save_processed_ids(ids):
    os.makedirs(os.path.dirname(PROCESSED_PATH), exist_ok=True)
    with open(PROCESSED_PATH, "w", encoding="utf-8") as f:
        json.dump(sorted(ids), f, indent=2)


def main():
    log("=== Run started ===")
    processed = load_processed_ids()
    valid, problems = load_rows(processed_ids=processed)
    failed_list = []

    for p in problems:
        log(f"{p['status'].upper():<9} {p['visit_id']}: {p['reason']}")
        failed_list.append({"visit_id": p["visit_id"], "stage": "input",
                            "status": p["status"], "reason": p["reason"]})
        save_evidence(f"{p['visit_id']}_line{p['line']}", {"outcome": p["status"], "stage": "input",
                                      "csv_line": p["line"], "reason": p["reason"]})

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
            log(f"FAILED    {visit_id}: {error}")
            failed += 1
            failed_list.append({"visit_id": visit_id, "stage": "model", "reason": str(error)})
            save_evidence(visit_id, {"outcome": "failed", "stage": "model",
                                     "reason": str(error), "input": row})
            continue

        result = send_note(payload, token, visit_id=visit_id,
                           lookup=lambda vid: find_note(vid, token))
        evidence = {"input": row, "model_answer": ai, "model_attempts": attempts,
                    "hubspot_payload": payload, "hubspot_result": result}

        if result["ok"]:
            processed.add(visit_id)
            save_processed_ids(processed)
            sent += 1
            how = " (found after a timeout, not sent twice)" if result["recovered"] else ""
            log(f"SENT      {visit_id}: note id {result['note_id']}, "
                f"complaint flag {ai['complaint_flag']}{how}")
            save_evidence(visit_id, dict(evidence, outcome="sent"))
        else:
            failed += 1
            log(f"FAILED    {visit_id}: HubSpot status {result['status']}: {result['error']}")
            failed_list.append({"visit_id": visit_id, "stage": "hubspot",
                                "status": result["status"], "reason": result["error"],
                                "payload": payload})
            save_evidence(visit_id, dict(evidence, outcome="failed", stage="hubspot"))

    save_failed(failed_list)
    log(f"Done. Sent {sent}, failed {failed}, "
        f"rejected or skipped at input {len(problems)}.")
    log("=== Run finished ===")


if __name__ == "__main__":
    main()