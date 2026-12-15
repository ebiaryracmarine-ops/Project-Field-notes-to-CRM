import json
import os
import urllib.error
import urllib.request

from contracts import ContractError, OUTPUT_FIELDS, check_llm_output

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
DEFAULT_MODEL = "gpt-4o-mini"

SYSTEM_PROMPT = """You read one visit note written by a sales representative at a diagnostics company, and you describe it in six fields.

Rules:
- Use only what is written in the note. Never add product names, numbers, prices, dates or names of people that are not in the note.
- Reply with one JSON object and nothing else. No text before or after it, and no code fences.
- The object has exactly these fields:
  topic: a short label, 1 to 80 characters
  sentiment: the overall mood of the person visited, one of "positive", "neutral", "negative"
  objection: the main concern the person raised, as short text, or null if there is none
  next_step: the agreed or suggested next action, 1 to 200 characters
  complaint_flag: true only if the note mentions a problem with a product, its packaging or its delivery, otherwise false
  summary: a summary of 30 words or fewer
- A question about price, storage or compatibility, or a request for information, is not a complaint.
- If the note gives no information for a field, use these exact values: topic "not specified", sentiment "neutral", objection null, next_step "No next step mentioned", complaint_flag false."""


class LLMError(Exception):
    """The model could not be reached, or it broke the contract twice."""


def read_env_value(name, default=None):
    """Reads one value from the .env file. Values are never printed."""
    path = os.path.join(BASE_DIR, ".env")
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith(name + "="):
                value = line.split("=", 1)[1].strip()
                if value:
                    return value
    if default is not None:
        return default
    raise RuntimeError(f"{name} is missing or empty in .env")


def build_messages(row):
    """Only two of the five fields leave the program: the role and the note text."""
    user_text = f"Role of the person visited: {row['hcp_role']}\nVisit note: {row['note_text']}"
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_text},
    ]


def call_model(messages, timeout=60):
    """One call to the model. Returns the reply text."""
    api_key = read_env_value("OPENAI_API_KEY")
    model = read_env_value("OPENAI_MODEL", DEFAULT_MODEL)
    body = {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    request = urllib.request.Request(
        OPENAI_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:300]
        raise LLMError(f"model request failed with status {error.code}: {detail}")
    except (urllib.error.URLError, TimeoutError) as error:
        raise LLMError(f"model request failed: {error}")
    return data["choices"][0]["message"]["content"]


def parse_reply(text):
    """Contract 2. Raises ContractError if the reply is not exactly what the contract allows."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise ContractError("reply is not valid JSON")
    if isinstance(data, dict):
        extras = sorted(set(data) - set(OUTPUT_FIELDS))
        if extras:
            print(f"   note: ignoring extra fields {extras}")
    return check_llm_output(data)


def analyse_note(row, ask=None):
    """Sends one note to the model and checks the reply.

    Retries once, naming the problem. Returns (result, attempts) or raises LLMError.
    """
    ask = ask or call_model
    messages = build_messages(row)
    problem = ""
    for attempt in (1, 2):
        reply = ask(messages)
        try:
            return parse_reply(reply), attempt
        except ContractError as error:
            problem = str(error)
        if attempt == 1:
            messages = messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": f"Your reply broke a rule: {problem}. "
                                            "Reply again with only the corrected JSON object."},
            ]
    raise LLMError(f"{row['visit_id']}: reply still broke the contract after one retry: {problem}")