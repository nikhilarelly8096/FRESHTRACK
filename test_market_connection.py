
import os
import time
import requests

from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

API_KEY = os.getenv("DATA_GOV_API_KEY")
RESOURCE_ID = os.getenv(
    "DATA_GOV_RESOURCE_ID",
    "9ef84268-d588-465a-a308-a864a43d0070"
)

if not API_KEY:
    print("ERROR: API key not loaded from .env")
    raise SystemExit(1)

url = f"https://api.data.gov.in/resource/{RESOURCE_ID}"

params = {
    "api-key": API_KEY,
    "format": "json",
    "limit": 1
}

print("Testing Data.gov.in resource...")
start = time.time()

try:
    response = requests.get(
        url,
        params=params,
        timeout=(10, 45)
    )

    print("HTTP Status:", response.status_code)
    print("Response time:", round(time.time() - start, 2), "seconds")

    try:
        data = response.json()
        print("Response keys:", list(data.keys()))
        print("Records received:", len(data.get("records", [])))

        if response.ok:
            print("API resource request completed.")
        else:
            print("API returned an error. Check resource access and API credentials.")

    except ValueError:
        print("Response is not valid JSON.")
        print("Response content type:",
              response.headers.get("Content-Type"))

except requests.exceptions.Timeout:
    print("ERROR: API request timed out.")

except requests.exceptions.ConnectionError:
    print("ERROR: Connection failed.")

except requests.exceptions.RequestException as error:
    print("REQUEST ERROR:", type(error).__name__)
