import json
import urllib.request
import urllib.error
from datetime import datetime, timezone

def read_env(path=".env"):
    values = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    return values

token = read_env().get("HUBSPOT_TOKEN", "")
if not token:
    raise SystemExit("HUBSPOT_TOKEN is missing in .env")

body = {
    "properties": {
        "hs_timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hs_note_body": "Test note from my visit notes project. Made up, please ignore.",
    }
}

request = urllib.request.Request(
    "https://api.hubapi.com/crm/v3/objects/notes",
    data=json.dumps(body).encode("utf-8"),
    headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    },
    method="POST",
)

try:
    with urllib.request.urlopen(request, timeout=15) as response:
        print("Status:", response.status)
        print("Note id:", json.loads(response.read())["id"])
except urllib.error.HTTPError as error:
    print("HubSpot refused the request. Status:", error.code)
    print(error.read().decode("utf-8")[:500])