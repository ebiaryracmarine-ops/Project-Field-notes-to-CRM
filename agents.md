# agents.md

Instructions for any AI coding assistant working in this repository. Read this file and `contracts.md` before you change any code.

## Purpose

Turn free text visit notes from diagnostics sales representatives into structured notes in HubSpot, and mark any note that mentions a product problem so a person can review it.

The project has one input (a CSV file), one output (the HubSpot notes API) and one language model step in between. `contracts.md` describes what each step sends and expects.

## Scope

**In scope**
- One language model call per note, one task only
- The full path from the CSV file to HubSpot, plus tests for every failure case
- Made-up data only

**Out of scope**
- No agents, no MCP servers and no retrieval. Do not design an agent-based product.
- No second language model task without asking first
- No extra systems (no second destination, no database, no web page) before the required path works
- No real people, patients or company documents

## Contracts

The three contracts are in `contracts.md`: the input row, the language model's task and answer, and the HubSpot note. If you change a contract, change `contracts.md`, the files in `examples/` and the tests in the same step.

## Files

| Path | What it does |
|---|---|
| `main.py` | Runs everything, row by row, and prints a summary |
| `input_loader.py` | Reads the CSV file and checks every row (Contract 1) |
| `contracts.py` | The allowed values and the checks for Contracts 1 and 2 |
| `llm_step.py` | The prompt, the model call, the check of the answer, one retry |
| `hubspot_client.py` | Builds the note, sends it, handles failures and timeouts |
| `data/visit_notes.csv` | 30 made-up notes: 24 valid, 6 broken on purpose |
| `examples/` | One valid input, one invalid input, one model answer, one HubSpot note |
| `tests/test_pipeline.py` | Tests with fake replies. No keys or internet needed |
| `test_model.py` | Tries the prompt on all valid rows. Sends nothing to HubSpot |
| `check_real_connections.py` | Manual check against the real HubSpot. Creates a real note each run |
| `check_note_search.py` | Manual check that the visit id lookup works on the real HubSpot |
| `output/processed_ids.json` | Visit ids already sent. Not committed to GitHub |
| `output/model_results.json` | Model answers from `test_model.py` |
| `output/failed.json` | Notes that could not be delivered (planned, Day 4) |
| `output/evidence/` | One file per sent note (planned, Day 4) |
| `output/run_log.txt` | One line per row with the result (planned, Day 4) |
| `.env` | Secrets. Never committed |
| `.env.example` | The names of the secrets, with empty values |

## Commands

1. No packages need to be installed (`requirements.txt` explains why).
2. Copy `.env.example` to `.env` and fill in `HUBSPOT_TOKEN`, `OPENAI_API_KEY` and, if you like, `OPENAI_MODEL`.
3. `python3 input_loader.py` checks the input file. Expected: 24 valid rows and 6 problems.
4. `python3 main.py` runs the full pipeline. `LIMIT` at the top of the file sets how many notes are sent.
5. `python3 tests/test_pipeline.py` runs the tests. It must end with OK before every commit.

## Rules for changing files

- Make small changes and explain each one in plain words.
- Do not delete or rename files without asking.
- Never edit `data/visit_notes.csv`. Its broken rows are part of the tests.
- Keep each file to its one job in the table above.
- Write code a beginner can read: short functions, clear names, and a comment where the reason is not obvious.

## Rules for secrets

- Secrets live in `.env` only (`OPENAI_API_KEY`, `HUBSPOT_TOKEN`, and optionally `OPENAI_MODEL`). `.env` is listed in `.gitignore`.
- Never print or log a key or token, and never put one in any other file.
- Use a throwaway HubSpot account, never a company system.
- Before every commit, check that `.env` is not in the list of changes.

## Rules for the language model step

- Temperature 0.
- The prompt says: use only the note, return one JSON object that fits Contract 2, and nothing else.
- The prompt lists the allowed sentiment values, defines the complaint flag and gives the exact values to use when the note has no information.
- Send only `hcp_role` and `note_text`. Never send the visit id, the date or the representative number.
- If the answer is wrong, retry once and name the exact problem. After a second failure, mark the row failed. Never repair an answer by guessing.

## Failure cases and how they are tested

All of these are tested with fake replies in `tests/test_pipeline.py`.

| Case | How it is tested |
|---|---|
| A required field is missing | Row V025 (empty note text) |
| A value is invalid | Rows V026 (bad date), V027 (representative number is a word), V029 (note too short), V030 (unknown role) |
| A record is a duplicate | Row V003 appears twice, and visit ids from an earlier run are skipped |
| The model's answer is not valid JSON | A fake answer that has text before the JSON |
| The model's answer is missing a field | A fake answer without `next_step` |
| HubSpot has a server error | A fake status 500 |
| HubSpot refuses the key | A fake status 401, which must not be retried |
| HubSpot does not answer after the request was sent | A fake timeout, once with a lookup that finds the note (no second note) and once with a lookup that finds none (retry) |

## Definition of done

- Every valid row ends up as a note in HubSpot, with the visit id on the first line.
- Every invalid row is rejected or skipped with a clear reason, and none of them reaches HubSpot.
- A second run of the same file sends nothing new.
- The five notes that describe a product problem (V004, V009, V013, V017, V021) have the complaint flag set to true, and the other valid notes do not. `test_model.py` checks this.
- All tests in `tests/test_pipeline.py` pass.
- Evidence is saved for every sent note (planned, Day 4).
- The README explains the use case, the workflow, how to run it and what is not covered yet.