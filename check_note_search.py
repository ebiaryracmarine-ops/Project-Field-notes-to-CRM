import json
import urllib.error
import urllib.request

from hubspot_client import SEARCH_URL, read_token

token = read_token()


def search(body):
    request = urllib.request.Request(
        SEARCH_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            data = json.loads(response.read())
            print("  status", response.status, "| results:", len(data.get("results", [])),
                  "| total:", data.get("total"))
            for item in data.get("results", [])[:2]:
                text = (item.get("properties") or {}).get("hs_note_body") or ""
                print("  starts with:", text[:60].replace("\n", " "))
    except urllib.error.HTTPError as error:
        print("  status", error.code, error.read().decode("utf-8", errors="replace")[:300])


print("1. Plain text search for V009")
search({"query": "V009", "properties": ["hs_note_body"], "limit": 5})

print("2. Filter on the note text for V009")
search({"filterGroups": [{"filters": [{"propertyName": "hs_note_body",
                                       "operator": "CONTAINS_TOKEN", "value": "V009"}]}],
        "properties": ["hs_note_body"], "limit": 5})

print("3. The newest notes, no filter")
search({"sorts": [{"propertyName": "hs_createdate", "direction": "DESCENDING"}],
        "properties": ["hs_note_body"], "limit": 3})