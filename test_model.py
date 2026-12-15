"""Day 3: test the prompt on all 24 valid rows. Nothing is sent to HubSpot.

The five notes that describe a product problem must get complaint_flag true,
and the other nineteen must get false.
"""
import json
import os

from input_loader import BASE_DIR, load_rows
from llm_step import LLMError, analyse_note

COMPLAINT_IDS = {"V004", "V009", "V013", "V017", "V021"}

valid, problems = load_rows()
results, wrong = [], []

for row in valid:
    visit_id = row["visit_id"]
    try:
        ai, attempts = analyse_note(row)
    except LLMError as error:
        print(f"FAIL   {visit_id}  {error}")
        wrong.append(visit_id)
        continue

    expected = visit_id in COMPLAINT_IDS
    right = ai["complaint_flag"] == expected
    if not right:
        wrong.append(visit_id)
    retry = "  (needed a retry)" if attempts == 2 else ""
    print(f"{'ok   ' if right else 'WRONG'}  {visit_id}  {row['hcp_role']:<12} "
          f"{ai['sentiment']:<9} complaint={str(ai['complaint_flag']):<5} | {ai['topic']}{retry}")
    results.append({"visit_id": visit_id, "attempts": attempts, "result": ai})

os.makedirs(os.path.join(BASE_DIR, "output"), exist_ok=True)
with open(os.path.join(BASE_DIR, "output", "model_results.json"), "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

print()
print(f"{len(results)} of {len(valid)} replies passed the contract.")
print("Complaint flags all correct." if not wrong else f"Check these rows: {wrong}")