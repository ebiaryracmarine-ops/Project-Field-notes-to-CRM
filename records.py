"""Writes the run log, the failed notes file and one evidence file per note.

Everything goes into the output folder:
  output/run_log.txt          every line the program prints, with the time
  output/failed.json          rows that were rejected, skipped or not delivered in the last run
  output/evidence/V009.json   what happened to one note (input, model answer, HubSpot answer)

No keys or tokens are ever written here.
"""
import json
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(message):
    """Show a line on the screen and add it to the run log."""
    print(message)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(os.path.join(OUTPUT_DIR, "run_log.txt"), "a", encoding="utf-8") as f:
        f.write(f"{now()}  {message}\n")


def save_failed(entries):
    """Replace output/failed.json with the problems of this run."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(os.path.join(OUTPUT_DIR, "failed.json"), "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=2, ensure_ascii=False)


def save_evidence(visit_id, record):
    """Save what happened to one note as output/evidence/<visit id>.json."""
    folder = os.path.join(OUTPUT_DIR, "evidence")
    os.makedirs(folder, exist_ok=True)
    safe = "".join(c for c in str(visit_id) if c.isalnum() or c in "-_") or "unknown"
    record = dict(record, visit_id=visit_id, time=now())
    with open(os.path.join(folder, f"{safe}.json"), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2, ensure_ascii=False)