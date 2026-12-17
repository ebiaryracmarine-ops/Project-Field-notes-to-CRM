# Visit notes to HubSpot, with one checked AI step

This project turns free text sales visit notes into structured HubSpot notes and flags product complaints for a person to review. It is a course project (Ironhack, Project 1: System Contracts and AI Integration). All data is made up.

## Use case

Sales representatives in diagnostics write short notes after visits to physicians, nurses, lab managers and pharmacists. A product complaint can sit inside a long note and get read late or never. The system reads each note, describes it in six fixed fields, and writes a note into HubSpot with a clear complaint flag. A person reviews every flagged note.

## Quick start

1. Install Python 3. There are no packages to install.
2. Copy `.env.example` to `.env` and fill in `OPENAI_API_KEY` and `HUBSPOT_TOKEN` (a private app token from a free, throwaway HubSpot account). Never commit `.env`.
3. Check the input file: `python input_loader.py`. On a fresh clone you should see 24 valid rows and 6 problems.
4. Run the tests: `python tests/test_pipeline.py`. They use fake replies and send nothing anywhere. The output ends with `OK`.
5. Run the pipeline: `python main.py`. By default it sends one note. Set `LIMIT = None` in `main.py` to send all valid notes.
6. Look at the results in `output/`: `run_log.txt`, `failed.json` and `evidence/`.

## Workflow

CSV file, then checks on the row, then one language model step, then checks on its answer, then HubSpot.

- The model receives only the representative's role and the note text. It never sees the visit id, the date or the representative number.
- The model returns one JSON object with six fields.
- Code checks every answer before anything is sent. A bad answer is retried once with the problem named, and then marked failed.
- Code builds the HubSpot note, sends it, and saves evidence.

The full flow with the three trust boundaries is in `contracts.md`.

## The six fields the model returns

| Field | Meaning |
|---|---|
| `topic` | A short label, for example "price per test" |
| `sentiment` | positive, neutral or negative |
| `objection` | The main concern the person raised, or null |
| `next_step` | The agreed or suggested next action |
| `complaint_flag` | True only if the note mentions a problem with a product, its packaging or its delivery |
| `summary` | 30 words or fewer |

## Contracts

`contracts.md` has three written contracts: the input CSV row, the language model (task, context, allowed values, what it must not invent) and the HubSpot note (with evidence). `agents.md` has the rules for anyone, human or AI, who changes this repository.

## What happens when something goes wrong

| Case | What the system does |
|---|---|
| Missing field | Reject the row, log the reason, continue |
| Invalid type or value | Reject the row, log the reason, continue |
| Duplicate record | Skip the row, log it |
| Model reply is not valid JSON | Retry once, then mark the row failed |
| Model reply misses a field | Retry once with the problem named, then mark the row failed |
| HubSpot failure | Retry temporary errors twice, then save the note to `output/failed.json` |
| HubSpot timeout | Look up the visit id first. If the note exists it counts as sent, so a timeout cannot create a second note. |

All of these are covered by the tests with fake replies.

## Evidence of a run

Full run on 17 Dec 2026: 18 new notes were sent to HubSpot, 0 failed, and 8 input rows were rejected or skipped. The complaint flag was true for V004, V009, V013 and V017 and false for the other notes. V001 and V002 were sent in earlier test runs. V021 to V024 were left unsent on purpose for the live demo.

The proof is in `output/`:
- `run_log.txt`: one line per row.
- `failed.json`: rows that did not reach HubSpot, with stage and reason.
- `evidence/`: one file per row, with the source row, the model answer, the request and the HubSpot result. There are no keys or tokens in these files.

## What I learned

- Write the contracts first. They tell you what to check and what to test.
- Let code do the exact work (identifiers, dates, allowed values, retries) and let the model do only the language work.
- A timeout does not mean the request failed. Check before you retry, or you may create a duplicate.
- Checks, logs and evidence make an AI step something a person can trust.

## What is not covered

- The data is made up, and the system was not tested with real notes or real volumes.
- Only one model and one prompt were used, and only about 24 notes were checked.
- The model can still misjudge a note, so a person reviews every complaint flag. Possible adverse events would need a stricter, human led process.
- HubSpot search can lag, so the duplicate check after a timeout can miss a note created seconds earlier.
- There is no login, user interface, scheduling or reading from a real CRM. The input is a CSV file.
- No agents, retrieval or MCP, as the brief requires. Possible later steps are a routing agent after the checked step, a weekly summary of patterns, and a research agent before the visit.

## How AI was used

- Inside the product: one language model call per note, which only describes the note in six fields. Code does everything else.
- To build it: I used Claude as a coding assistant for the code, the tests and these documents. I ran the tests and the pipeline myself and checked the results.
- The rules for AI assistants in this repository are in `agents.md`.

## Files

See the repository map in `agents.md`.