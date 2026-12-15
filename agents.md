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

## System contracts

The three contracts live in `contracts.md`: input (CSV row), language model (task, context, allowed values, fields it must not invent) and output (HubSpot note, with evidence). Do not change a contract without updating `contracts.md`, the examples and the tests in the same change.

## Repository map

| Path | Job |
|---|---|
| `main.py` | Runs the pipeline row by row and prints the run summary |
| `input_loader.py` | Reads the CSV and checks every row against Contract 1 |
| `contracts.py` | Allowed values and the checks for Contracts 1 and 2 |
| `llm_step.py` | Builds the prompt, calls the model, parses and checks the JSON, retries once |
| `hubspot_client.py` | Builds the note, posts it, retries on temporary errors |
| `data/visit_notes.csv` | Made-up input: 24 valid rows and 6 broken on purpose |
| `examples/` | One valid input, one invalid input, one model reply, one HubSpot note |
| `output/processed_ids.json` | Visit ids already sent, used for duplicate checks across runs |
| `output/failed.json` | Payloads that could not be delivered, with the reason |
| `output/evidence/` | One file per sent row: source row, model reply, request, status, note id |
| `output/run_log.txt` | One line per row: sent, rejected, skipped or failed, with the reason |
| `tests/` | One test for each failure case |
| `.env` | Secrets, never committed |
| `.env.example` | Names of the secrets with empty values |

## Commands

1. Install the packages in `requirements.txt`.
2. Copy `.env.example` to `.env` and fill in `OPENAI_API_KEY` and `HUBSPOT_TOKEN`.
3. Run `python input_loader.py` to check the input file. Expected: 24 valid rows, 6 problems.
4. Run `python main.py` for the whole pipeline.
5. Run the tests in `tests/` before every commit.

## Rules for changing files

- Make small changes and explain each one in plain words.
- Do not delete or rename files without asking.
- Never edit `data/visit_notes.csv`, the broken rows are part of the tests.
- Never overwrite `.env`, never print its values, never add secrets to any other file.
- Keep each file to its one job in the repository map.
- Keep code readable for a beginner: short functions, clear names, comments where the reason is not obvious.

## Rules for handling secrets

- Secrets live in `.env` only (`OPENAI_API_KEY`, `HUBSPOT_TOKEN`). `.env` is in `.gitignore`.
- Never log or print a key or token.
- Use a throwaway HubSpot account, never a company system.
- Before every commit: check `git status` and search the repository for `sk-` and for the HubSpot token.

## Rules for the language model step

- Temperature 0.
- The system prompt says: use only the note text, return one JSON object that matches Contract 2, no text around it.
- The prompt lists the allowed sentiment values, defines `complaint_flag` and gives the exact values to use when the note lacks information.
- Send only `hcp_role` and `note_text`. Never send the visit id, date or representative number.
- On a failed check, retry once and include the exact problem in the retry message. After the second failure, mark the row failed. Never repair the output by guessing.

## Failure cases that must be tested

| Case | How to test it |
|---|---|
| Missing field | Row V025 (empty note text) |
| Invalid type or value | Rows V026 (bad date), V027 (representative number is a word), V030 (unknown role), V029 (note too short) |
| Duplicate record | Row V003 appears twice, and a second run of the whole file |
| Model output is not valid JSON | Fake model reply such as `Here is the result: {...}` |
| Model output missing a field | Fake model reply without `next_step` |
| HubSpot failure | Fake response with status 500, and a request that times out |

The model and HubSpot failures are tested with fake replies in `tests/`, not with real calls.

## Success criteria and definition of done

- Every valid row ends up as a note in HubSpot, and the visit id is in the note body.
- Every invalid row appears in `output/run_log.txt` with a clear reason, and none of them reaches HubSpot.
- A second run of the same file sends nothing new.
- The five notes that describe a product problem (V004, V009, V013, V017, V021) have the complaint flag set to true, and the other valid notes do not.
- All six failure cases have a test that passes.
- Evidence is saved for every sent row.
- The README explains the use case, the workflow, the contracts, how to run, what was learned and what is not covered.