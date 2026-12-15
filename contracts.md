# Contracts

## The use case in short

Sales representatives in diagnostics write free text notes after visiting doctors, nurses, laboratory managers and pharmacists. This project turns each note into a structured note in HubSpot. If a note mentions a product problem, it is marked, so a person can look at it.

- **Source system:** a CSV file of made-up visit notes (`data/visit_notes.csv`)
- **Destination system:** HubSpot, through its API
- **Language model step:** one call per note. No agents, no MCP, no retrieval.

## The flow and the three trust boundaries

A trust boundary is a place where data comes from something we do not control. There are three here: the CSV file, the language model's answer, and HubSpot's reply.

```mermaid
flowchart TD
    A[CSV file of visit notes] -->|boundary 1 the file| B[Check the row: Contract 1]
    B -->|invalid| R1[Reject the row and write down why]
    B -->|duplicate| R2[Skip the row and write down why]
    B -->|valid| C[Pick only the role and the note text]
    C --> D[Language model]
    D -->|boundary 2 the answer| E[Check the answer: Contract 2]
    E -->|wrong| R3[Retry once, then mark the row failed]
    E -->|valid| F[Build the HubSpot note: Contract 3]
    F -->|boundary 3 HubSpot| G[HubSpot API]
    G -->|temporary problem| R4[Retry, or look up the visit id first after a timeout]
    G -->|201 created| H[Remember the visit id as sent]
```

Rule: nothing invalid ever reaches HubSpot.

## Who does what

| Work | Who | Why |
|---|---|---|
| Visit id, date and representative number | Code | They must be exact |
| Checks on roles, lengths and allowed values | Code | They are rules, not language |
| Duplicates, retries and failures | Code | They must behave the same every time |
| Building the HubSpot note | Code | Fixed format |
| Topic, sentiment, objection and next step | Language model | Needs understanding of free text |
| Product problem flag | Language model | Needs the meaning of the note |
| Short summary | Language model | Writing |

---

## Contract 1: input (one row of the CSV file)

| Field | Type | Required | Rule |
|---|---|---|---|
| `visit_id` | text | yes | The letter V and three digits. Must be new: not used before in the file or in earlier runs. |
| `visit_date` | date | yes | Written YYYY-MM-DD. Must be a real date. |
| `rep_id` | whole number | yes | 100 or higher. |
| `hcp_role` | text | yes | One of: physician, nurse, lab manager, pharmacist. |
| `note_text` | text | yes | 20 to 1,500 characters. |

There are no optional fields.

**Valid example** (`examples/input_valid.json`):

```json
{
  "visit_id": "V009",
  "visit_date": "2026-11-06",
  "rep_id": "101",
  "hcp_role": "nurse",
  "note_text": "Two boxes of cartridges arrived with a damaged outer package and one had a broken seal. Nurse did not use them. She needs a replacement before Friday."
}
```

**Invalid example** (`examples/input_invalid.json`). The note text is empty, so the row is rejected with "missing field: note_text":

```json
{
  "visit_id": "V025",
  "visit_date": "2026-11-18",
  "rep_id": "101",
  "hcp_role": "nurse",
  "note_text": ""
}
```

A row that breaks a rule is rejected, the reason is written down, and the run goes on with the next row.

---

## Contract 2: the language model

**The task:** read one visit note and describe it in six fields.

**What the model receives:** only `hcp_role` and `note_text`. It never sees the visit id, the date or the representative number.

**What it must return:** one JSON object, with no text before or after it.

| Field | Type | Rule |
|---|---|---|
| `topic` | text | 1 to 80 characters, a short label |
| `sentiment` | text | only `positive`, `neutral` or `negative` |
| `objection` | text or null | the main concern, or null if there is none |
| `next_step` | text | 1 to 200 characters |
| `complaint_flag` | true or false | true only if the note mentions a problem with a product, its packaging or its delivery |
| `summary` | text | 30 words or fewer |

**What it must not invent:** product names, numbers, prices, dates or names of people that are not in the note.

**If the note has no information:** the model uses exactly these values and does not guess: topic "not specified", sentiment "neutral", objection null, next step "No next step mentioned", complaint flag false.

Extra fields in the answer are ignored.

**Valid example** (`examples/llm_response.json`):

```json
{
  "topic": "damaged cartridge packaging",
  "sentiment": "negative",
  "objection": null,
  "next_step": "Send replacement cartridges before Friday",
  "complaint_flag": true,
  "summary": "Two boxes arrived with damaged packaging and one had a broken seal. The nurse did not use them and needs replacements before Friday."
}
```

**Rejected example:** the model answers with `"sentiment": "angry"`. The rule "only positive, neutral or negative" rejects it. The program retries once and names the problem. If the second answer is still wrong, the row is marked failed.

---

## Contract 3: the destination (a note in HubSpot)

One request per visit goes to the HubSpot notes endpoint. The key comes from `.env`.

| Field | Type | Rule |
|---|---|---|
| `properties.hs_timestamp` | text | the visit date as date and time, for example `2026-11-06T09:00:00Z` |
| `properties.hs_note_body` | text | built as shown below, at most 5,000 characters |

**The note text:**

```
Visit V009 | 2026-11-06 | nurse | rep 101
Topic: damaged cartridge packaging
Sentiment: negative
Objection: none
Next step: Send replacement cartridges before Friday
Summary: Two boxes arrived with damaged packaging and one had a broken seal. The nurse did not use them and needs replacements before Friday.
Complaint flag: YES - needs human review
```

**Valid example:** `examples/output_record.json`.

**Rejected output:** a note with an empty text, or without the visit id on the first line, is never sent. The visit id is what links the HubSpot note back to its source row.

**Success** means HubSpot answers with status 201.

**Evidence (planned, Day 4):** for each sent note, one file in `output/evidence/` with the source row, the model's answer, the request, the status and the note id.

---

## What happens when something goes wrong

| What goes wrong | How it is noticed | What the program does |
|---|---|---|
| A required field is missing | Contract 1 | Reject the row, write down why, go on |
| A value has the wrong type or is not allowed | Contract 1 | Reject the row, write down why, go on |
| The visit id was already used | Duplicate check, in the file and in `output/processed_ids.json` | Skip the row, write down why, go on |
| The model's answer is not valid JSON | Reading the answer fails | Retry once, then mark the row failed |
| The model's answer breaks Contract 2 | The field check fails | Retry once and name the problem, then mark the row failed |
| HubSpot has a temporary problem | Status 429 or 5xx, or no connection | Retry twice with a 2 second pause, then report the failure (a failed-notes file is planned for Day 4) |
| HubSpot does not answer after the request was sent | Timeout or dropped connection | The note may exist already. Look up the visit id first. If the note exists, count it as sent. If not, retry. If the lookup fails, report "outcome unknown" and do not retry. |
| HubSpot refuses the request | Status 4xx other than 429, for example 401 | Do not retry, report the status and message (a failed-notes file is planned for Day 4) |

Every error message names the visit id and the rule that was broken. A complaint note that passes every check is still sent, with the complaint flag in the note, so a person can review it.