# Contracts

**Use case:** Sales representatives in diagnostics write free text notes after visits. This project turns each note into a structured note in HubSpot and marks any note that mentions a product problem, so a person can review it.

**Source system:** a CSV file of made-up visit notes (`data/visit_notes.csv`).
**Destination system:** HubSpot, through its API, using a free account.
**Language model step:** one transformation per note, with no agents, no MCP and no retrieval.

## System flow and trust boundaries

```mermaid
flowchart TD
    A[CSV file of visit notes] -->|trust boundary 1: file we do not control| B[Check input against Contract 1]
    B -->|invalid| R1[Reject row and log reason]
    B -->|duplicate| R4[Skip row and log reason]
    B -->|valid| C[Select only role and note text]
    C --> D[Language model: one transformation]
    D -->|trust boundary 2: model reply can be wrong| E[Check output against Contract 2]
    E -->|invalid| R2[Retry once, then mark row failed]
    E -->|valid| F[Build HubSpot note, Contract 3]
    F -->|trust boundary 3: external service| G[HubSpot API]
    G -->|timeout: note may exist| L[Look up the visit id first]
    L -->|found| H
    L -->|not found| G
    G -->|temporary failure| R3[Retry twice, then save to failed.json]
    G -->|201 created| H[Save evidence and processed id]
```

Three trust boundaries: the CSV file, the language model reply and the HubSpot response. Nothing crosses a boundary without a check, and an invalid result never reaches HubSpot.

## Who does what: code or language model

| Work | Done by | Why |
|---|---|---|
| Visit id, date, representative number | Code | Identifiers and dates must be exact |
| Checking roles, lengths and allowed values | Code | Rules, not language |
| Duplicate check, retries, routing of failures | Code | Deterministic |
| Building the HubSpot note and its timestamp | Code | Fixed format |
| Topic, sentiment, objection, next step | Language model | Understanding free text |
| Product problem flag | Language model | Needs reading the meaning of the note |
| Short summary | Language model | Writing |

## Contract 1: input (CSV row)

Source system: `data/visit_notes.csv`, read as comma separated values with a header row.

| Field | Type | Required | Rule |
|---|---|---|---|
| `visit_id` | string | yes | Unique across the file and across earlier runs. The letter V plus three digits. |
| `visit_date` | date | yes | Format YYYY-MM-DD. Must be a real date. |
| `rep_id` | integer | yes | Whole number, 100 or higher. |
| `hcp_role` | string | yes | One of: physician, nurse, lab manager, pharmacist. |
| `note_text` | string | yes | Between 20 and 1,500 characters after trimming spaces. |

Optional fields: none.

Valid example: `examples/input_valid.json`. Invalid example: `examples/input_invalid.json` (the empty note text breaks the "required" rule). A row that breaks a rule is rejected with a reason, logged, and skipped. The run continues.

## Contract 2: language model

**Task:** read one visit note and describe it in six fields.

**Context it receives:** only `hcp_role` and `note_text`. It does not receive the visit id, the date or the representative number.

**Required output:** one JSON object, with no text around it and no code fences.

| Field | Type | Required | Rule |
|---|---|---|---|
| `topic` | string | yes | 1 to 80 characters. A short label such as "price per test". |
| `sentiment` | string | yes | One of: positive, neutral, negative. |
| `objection` | string or null | yes | The main concern the person raised, or null if none. |
| `next_step` | string | yes | 1 to 200 characters. The agreed or suggested next action. |
| `complaint_flag` | boolean | yes | True only if the note mentions a problem with a product, its packaging or its delivery. |
| `summary` | string | yes | 30 words or fewer. |

**Allowed category values:** sentiment is positive, neutral or negative. Nothing else is accepted.

**Must not invent:** product names, numbers, prices, dates, names of people, or any fact that is not in the note. It must not change the visit id, date or representative number, because it never receives them.

**When the note lacks information:** the model uses these exact values and does not guess: `topic` = "not specified", `sentiment` = "neutral", `objection` = null, `next_step` = "No next step mentioned", `complaint_flag` = false. The summary then says only what the note contains.

Valid example: `examples/llm_response.json`.

Rejected example: the model returns `{"topic": "pricing", "sentiment": "angry", ...}`. The rule that rejects it is "sentiment must be positive, neutral or negative". The row is retried once with the problem named, then marked failed if it is still wrong.

Extra fields in the reply are ignored.

## Contract 3: destination (HubSpot note)

Destination system: HubSpot. One HTTP POST per visit to the notes endpoint, with the key from `.env` in the authorization header and this body:

| Field | Type | Required | Rule |
|---|---|---|---|
| `properties.hs_timestamp` | string | yes | The visit date as a date and time, for example `2026-11-02T09:00:00Z`. |
| `properties.hs_note_body` | string | yes | Built from the record, see below. At most 5,000 characters. |

Note body template:

```
Visit V001 | 2026-11-02 | physician | rep 101
Topic: <topic>
Sentiment: <sentiment>
Objection: <objection or "none">
Next step: <next_step>
Summary: <summary>
Complaint flag: <YES - needs human review | no>
```

Valid example: `examples/output_record.json`.

Rejected output: a note whose body is empty, or whose visit id is missing from the first line, is never sent. It fails before the request, because the visit id is the evidence that links the note to its source row.

Success means HTTP status 201. Any other status is a failure.

**Evidence and records:**
- For every row that reaches HubSpot, the integration saves `output/evidence/<visit_id>.json` with the source row, the model reply, the request body, the HubSpot result and the note id.
- Rows that fail at the model or HubSpot step also get an evidence file with the stage and the reason.
- Rejected or skipped input rows get `output/evidence/<visit_id>_line<line>.json`.
- `output/run_log.txt` has one line per row and a summary line per run. `output/failed.json` lists every row that did not reach HubSpot, with its stage and reason.
- Evidence files never contain keys or tokens.
- The visit id in the note body links the HubSpot record back to the source row.

## Failure behaviour

| Case | Detected by | Action |
|---|---|---|
| Missing field | Contract 1 | Reject row, log reason, continue |
| Invalid type or value | Contract 1 | Reject row, log reason, continue |
| Duplicate record | `visit_id` seen in this file or in `output/processed_ids.json` | Skip, log, continue |
| Model output is not valid JSON | Parsing fails | Retry once, then mark the row failed |
| Model output breaks Contract 2 | Field check fails | Retry once with the problem named in the prompt, then mark failed |
| HubSpot temporary failure | Status 429 or 5xx, or no connection (nothing was sent) | Retry twice with a 2 second pause, then write the payload to `output/failed.json` |
| HubSpot timeout or dropped connection | No clear answer, the note may exist | Look up the visit id in HubSpot first. Found: count as sent, do not send again. Not found: retry. Lookup fails: outcome unknown, no retry, listed in `output/failed.json`. |
| HubSpot rejects the request | Status 4xx other than 429 | No retry, log status and message, write to `output/failed.json` |

Every error message names the visit id and the rule that was broken. A complaint note that passes all checks is still sent, and the complaint flag appears in the note body.

Limit: HubSpot search can lag behind a just created note, so the lookup may miss a note that was created seconds ago.