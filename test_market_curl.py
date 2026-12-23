
import os
import subprocess
from pathlib import Path
from urllib.parse import urlencode

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

api_key = os.getenv("DATA_GOV_API_KEY")
resource_id = os.getenv(
    "DATA_GOV_RESOURCE_ID",
    "9ef84268-d588-465a-a308-a864a43d0070"
)

if not api_key:
    print("ERROR: API key not loaded.")
    raise SystemExit(1)

url = (
    f"https://api.data.gov.in/resource/{resource_id}?"
    + urlencode({
        "api-key": api_key,
        "format": "json",
        "limit": 1
    })
)

print("Testing Data.gov.in with authentication...")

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

    print("Server response:")
    print(result.stdout)
    if result.returncode != 0:
        print("Curl error:", result.stderr)
except subprocess.TimeoutExpired:
    print("ERROR: Request timed out.")

