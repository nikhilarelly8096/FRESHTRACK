
import os
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

key = os.getenv("DATA_GOV_API_KEY")
resource = os.getenv(
    "DATA_GOV_RESOURCE_ID",
    "9ef84268-d588-465a-a308-a864a43d0070"
)

if not key:
    print("API key missing")
    raise SystemExit(1)

url = f"https://api.data.gov.in/resource/{resource}"

params = {
    "api-key": key,
    "format": "json",
    "limit": 1
}

session = requests.Session()
session.trust_env = False

try:
    print("Testing direct Python connection...")

    response = session.get(
        url,
        params=params,
        timeout=(10, 30)
    )

    print("HTTP:", response.status_code)
    print("Response:", response.text[:1000])

except requests.exceptions.RequestException as error:
    print("ERROR:", type(error).__name__)
    print("DETAIL:", str(error)[:500])
