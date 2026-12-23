
import os
import json
import subprocess
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

api_key = os.getenv("DATA_GOV_API_KEY")
resource_id = os.getenv(
    "DATA_GOV_RESOURCE_ID",
    "9ef84268-d588-465a-a308-a864a43d0070"
)

if not api_key:
    raise SystemExit("API key missing from .env")

url = (
    f"https://api.data.gov.in/resource/{resource_id}"
    f"?api-key={api_key}&format=json&limit=5"
)

print("Testing curl through Python...")

try:
    result = subprocess.run(
        [
            "curl.exe",
            "-sS",
            "--max-time", "45",
            "-w", "\nHTTP_STATUS:%{http_code}",
            url
        ],
        capture_output=True,
        text=True,
        timeout=50
    )

    output = result.stdout
    body, _, status = output.partition("HTTP_STATUS:")

    print("HTTP Status:", status.strip())

    if status.strip() == "200":
        data = json.loads(body)
        print("API Status:", data.get("status"))
        print("Total records:", data.get("total"))
        print("Records received:", len(data.get("records", [])))
        print("Connection successful!")
    else:
        print("Response:", body[:500])

except subprocess.TimeoutExpired:
    print("Curl timed out.")

except Exception as error:
    print("Error:", type(error).__name__)

