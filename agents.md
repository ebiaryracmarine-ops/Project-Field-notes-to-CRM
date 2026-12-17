# agents.md

Instructions for any AI coding assistant working in this repository. Read this file and `contracts.md` before changing code.

## Project purpose

Turn free text visit notes written by diagnostics sales representatives into structured notes in HubSpot, and flag any note that mentions a product problem so a person can review it.

One input system (a CSV file), one output system (the HubSpot notes API), one language model step in between. Each step has a written contract in `contracts.md`.

## Active scope

- One language model call per note. One transformation only (Contract 2).
- Happy path from CSV to HubSpot, plus all six failure cases tested.
- Made-up data only.

## Out of scope

- No agents, no MCP servers, no retrieval in the product. Do not design an agent-based product.
- No second language model transformation without asking.
- No extra systems (no second destination, no database, no web page) before the required path works.
- No real people, real patients or internal company documents.

Possible later steps (not built): a routing agent after the checked step, a weekly pattern summary, and a research agent before the visit. The six field extraction would stay a fixed, checked step.

## System contracts

The three contracts live in `contracts.md`: input (CSV row), language model (task, context, allowed values, fields it must not invent) and output (HubSpot note, with evidence). Do not change a contract without updating `contracts.md`, the examples and the tests in the same change.

## Repository map

| Path | Job |
|---|---|
| `main.py` | Runs the pipeline row by row, writes the run log, the failed file and the evidence, prints the run summary. `LIMIT` sets how many notes one run sends (`None` sends all). |
| `input_loader.py` | Reads the CSV and checks every row against Contract 1 |
| `contracts.py` | Allowed values and the checks for Contracts 1 and 2 |
| `llm_step.py` | Builds the prompt, calls the model, parses and checks the JSON, retries once |
| `hubspot_client.py` | Builds the note, posts it, retries on temporary errors, looks up a visit id before any retry after a timeout |
| `records.py` | Writes the run log, `failed.json` and the evidence files |
| `check_real_connections.py` | Optional check with real keys that the model and HubSpot answer. Not part of the tests. |
| `data/visit_notes.csv` | Made-up input: 24 valid rows and 6 broken on purpose |
| `examples/` | One valid input, one invalid input, one model reply, one HubSpot note |
| `output/processed_ids.json` | Visit ids already sent, used for duplicate checks across runs. Local only, not committed. |
| `output/failed.json` | Every row that did not reach HubSpot (input, model or HubSpot stage) with the reason. Rewritten on each run. |
| `output/evidence/` | One file per row: sent rows (source row, model reply, request, result, note id), failed rows (stage and reason), and rejected or skipped input rows (named `<visit_id>_line<line>.json`) |
| `output/run_log.txt` | One line per row: sent, rejected, skipped or failed, with the reason, with a summary at the end of each run |
| `tests/test_pipeline.py` | 29 tests with fake replies, covering all six failure cases |
| `.env` | Secrets, never committed |
| `.env.example` | Names of the secrets with empty values |

## Commands

1. No packages to install. The code uses only the Python standard library.
2. Copy `.env.example` to `.env` and fill in `OPENAI_API_KEY` and `HUBSPOT_TOKEN`. `OPENAI_MODEL` is optional (default `gpt-4o-mini`).
3. Run `python input_loader.py` to check the input file. Expected on a fresh clone: 24 valid rows, 6 problems.
4. Run `python tests/test_pipeline.py`. Expected: all tests pass and the output ends with `OK`.
5. Run `python main.py` for the pipeline. It sends `LIMIT` notes (default 1). Set `LIMIT = None` to send all valid notes.
6. Run the tests before every commit.

## Rules for changing files

- Make small changes and explain each one in plain words.
- Do not delete or rename files without asking.
- Never edit `data/visit_notes.csv`, the broken rows are part of the tests.
- Never overwrite `.env`, never print its values, never add secrets to any other file.
- Keep each file to its one job in the repository map.
- Keep code readable for a beginner: short functions, clear names, comments where the reason is not obvious.

## Rules for handling secrets

- Secrets live in `.env` only (`OPENAI_API_KEY`, `HUBSPOT_TOKEN`). `.env` is in `.gitignore`.
- Never log or print a key or token. Evidence files must not contain keys or tokens.
- Use a throwaway HubSpot account, never a company system.
- Before every commit: check `git status`, run `git ls-files .env` (it must print nothing), and search the repository for `sk-` and for the HubSpot token.

## Rules for the language model step

- Temperature 0.
- The system prompt says: use only the note text, return one JSON object that matches Contract 2, no text around it.
- The prompt lists the allowed sentiment values, defines `complaint_flag` and gives the exact values to use when the note lacks information.
- Send only `hcp_role` and `note_text`. Never send the visit id, date or representative number.
- On a failed check, retry once and include the exact problem in the retry message. After the second failure, mark the row failed. Never repair the output by guessing.

## Rules for sending to HubSpot

- Retry only when it is safe. A refused or unreachable connection (nothing was sent) is retried twice with a 2 second pause. A status 429 or 5xx is retried the same way.
- If a request was sent but no clear answer came back (a timeout or a dropped connection), the note may already exist. Look up the visit id in HubSpot first (`find_note`). Found: count the note as sent and do not send again. Not found: retry. If the lookup itself fails, mark the outcome as unknown and do not retry.
- A status 4xx other than 429 is never retried.
- A row is only added to `processed_ids.json` after HubSpot confirmed it (status 201, or found by the lookup).

## Failure cases that must be tested

| Case | How to test it |
|---|---|
| Missing field | Row V025 (empty note text) |
| Invalid type or value | Rows V026 (bad date), V027 (representative number is a word), V030 (unknown role), V029 (note too short) |
| Duplicate record | Row V003 appears twice, and a second run of the whole file |
| Model output is not valid JSON | Fake model reply such as `Here is the result: {...}` |
| Model output missing a field | Fake model reply without `next_step` |
| HubSpot failure | Fake response with status 500, and a request that times out (with and without an existing note) |

The model and HubSpot failures are tested with fake replies in `tests/`, not with real calls.

## Success criteria and definition of done

- Every valid row ends up as a note in HubSpot, and the visit id is in the note body.
- Every invalid row appears in `output/run_log.txt` with a clear reason, and none of them reaches HubSpot.
- A second run of the same file sends nothing new.
- The notes that describe a product problem (V004, V009, V013, V017, V021) have the complaint flag set to true, and the other valid notes do not. In the full run, V004, V009, V013 and V017 were sent with the flag true. V021 is left unsent on purpose for the live demo.
- All six failure cases have a test that passes.
- Evidence is saved for every row, and failed rows are listed in `output/failed.json`.
- The README explains the use case, the workflow, the contracts, how to run, what was learned and what is not covered.