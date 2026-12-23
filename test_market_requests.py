
import os
import requests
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
    print("API key missing from .env")
    raise SystemExit(1)

url = f"https://api.data.gov.in/resource/{resource_id}"

params = {
    "api-key": api_key,
    "format": "json",
    "limit": 1
}

session = requests.Session()
session.trust_env = True

try:
    print("Testing Python requests...")
    response = session.get(
        url,
        params=params,
        timeout=(15, 60)
    )

    print("HTTP Status:", response.status_code)

    if response.ok:
        data = response.json()
        print("API Status:", data.get("status"))
        print("Total records:", data.get("total"))
        print("Records received:", len(data.get("records", [])))

        if data.get("records"):
            print("Sample record:", data["records"][0])
    else:
        print("Server error response:", response.text[:500])

except requests.exceptions.Timeout:
    print("Python requests timed out.")

except requests.exceptions.RequestException as error:
    print("Request error:", type(error).__name__)

