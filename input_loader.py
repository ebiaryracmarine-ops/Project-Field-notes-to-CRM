import csv
import json
import os

from contracts import check_input_row, ContractError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(BASE_DIR, "data", "visit_notes.csv")
PROCESSED_PATH = os.path.join(BASE_DIR, "output", "processed_ids.json")


def load_processed_ids(path=PROCESSED_PATH):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return set(json.load(f))


def load_rows(csv_path=CSV_PATH, processed_ids=None):
    """Returns (valid_rows, problems). Bad rows are listed with a reason, never fatal."""
    processed_ids = processed_ids or set()
    seen = set()
    valid, problems = [], []

    with open(csv_path, newline="", encoding="utf-8") as f:
        for line_number, row in enumerate(csv.DictReader(f), start=2):
            label = row.get("visit_id") or f"line {line_number}"
            try:
                clean = check_input_row(row)
            except ContractError as error:
                problems.append({"visit_id": label, "line": line_number,
                                 "status": "rejected", "reason": str(error)})
                continue

            if clean["visit_id"] in seen or clean["visit_id"] in processed_ids:
                problems.append({"visit_id": label, "line": line_number,
                                 "status": "skipped", "reason": "duplicate visit_id"})
                continue

            seen.add(clean["visit_id"])
            valid.append(clean)

    return valid, problems


if __name__ == "__main__":
    valid, problems = load_rows(processed_ids=load_processed_ids())
    print(f"Valid rows: {len(valid)}")
    print(f"Problems: {len(problems)}")
    for p in problems:
        print(f"  {p['visit_id']} (line {p['line']}) {p['status']}: {p['reason']}")