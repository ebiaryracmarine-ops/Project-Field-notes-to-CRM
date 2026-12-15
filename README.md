# Visit Notes to HubSpot

Turns free text sales visit notes into structured notes in HubSpot, and flags any note that mentions a product problem so a person can review it.

## The problem

Sales representatives in diagnostics write short free text notes after visiting doctors, nurses, laboratory managers and pharmacists. Free text is hard to search and count, and a complaint about a product can get lost in it. This project shows how such notes can be moved safely into a sales system, with a language model doing only the part that needs understanding language.

## How it works

```
CSV file of visit notes
   -> check each row            (bad rows are rejected, duplicates are skipped)
   -> language model            (gets only the role and the note text)
   -> check the model's answer  (one retry if it is wrong)
   -> HubSpot note              (the visit id is on the first line)
```

1. The program reads a CSV file of made-up visit notes.
2. Every row is checked. A row with a missing field, a wrong value or a visit id that was already used is rejected or skipped and never goes further.
3. Only the role and the note text are sent to the language model. It returns six fields: topic, sentiment, objection, next step, a complaint flag and a short summary.
4. The answer is checked against a written contract. A wrong answer gets one retry that names the problem. After a second failure the row is marked failed.
5. The result becomes a note in HubSpot. If the connection fails, the program retries. If a request times out, it first looks in HubSpot for the visit id, so a retry cannot create a second note.

Code handles identifiers, dates, checks and retries, because they must be exact. The model only handles language. The full flow diagram, the three contracts and the failure behaviour are in [contracts.md](contracts.md).

## Example

One row of the input file:

```
V009, 2026-11-06, rep 101, nurse, "Two boxes of cartridges arrived with a damaged outer package
and one had a broken seal. Nurse did not use them. She needs a replacement before Friday."
```

The note that appears in HubSpot:

```
Visit V009 | 2026-11-06 | nurse | rep 101
Topic: damaged cartridge packaging
Sentiment: negative
Objection: none
Next step: Send replacement cartridges before Friday
Summary: Two boxes arrived with damaged packaging and one had a broken seal. The nurse did not use them and needs replacements before Friday.
Complaint flag: YES - needs human review
```

## Setup

1. Install Python 3.10 or newer. No packages need to be installed (see `requirements.txt`).
2. Create a free HubSpot account (use a throwaway one, not a company system) and create a service key with scopes for contacts and notes.
3. Get an OpenAI API key.
4. Copy `.env.example` to `.env` and fill in `HUBSPOT_TOKEN`, `OPENAI_API_KEY` and, if you like, `OPENAI_MODEL`. Never commit `.env`.

## Run

| Command | What it does |
|---|---|
| `python3 input_loader.py` | Checks the input file. Expected: 24 valid rows and 6 problems. |
| `python3 test_model.py` | Tries the prompt on all valid rows. Sends nothing to HubSpot. |
| `python3 main.py` | The full run. Sends as many notes as `LIMIT` at the top of the file allows. |
| `python3 tests/test_pipeline.py` | Tests with fake replies. No keys or internet needed. Ends with OK. |
| `python3 check_real_connections.py` | Manual check against the real HubSpot. Creates a real note each run. |
| `python3 check_note_search.py` | Manual check that the visit id lookup works on the real HubSpot. |

## Files

| File | Job |
|---|---|
| `contracts.md` | The three contracts, the flow and the failure behaviour |
| `agents.md` | Instructions for an AI coding assistant working in this repository |
| `contracts.py` | The checks for the input and for the model's answer |
| `input_loader.py` | Reads and checks the CSV file |
| `llm_step.py` | Prompt, model call, check of the answer, one retry |
| `hubspot_client.py` | Builds the note, sends it, handles failures and timeouts |
| `main.py` | Runs everything |
| `data/visit_notes.csv` | 30 made-up notes: 24 valid and 6 broken on purpose |
| `examples/` | One valid input, one invalid input, one model answer, one HubSpot note |
| `tests/` | Tests with fake replies |

## Safety

- All data is made up. There are no real people, patients or company documents.
- Keys live in `.env`, which is not on GitHub.

## What is not covered yet

- Saving evidence for every sent note, a failed-notes file and a run log are planned.
- After a timeout the program looks up the visit id in HubSpot before retrying. HubSpot's search can lag behind new notes, so a duplicate is unlikely but not impossible.
- The model step has been tried on 24 short notes, not on large volumes.

## How AI was used
AI was used in preparing the codes, validating the thought process, and advising on best practice.