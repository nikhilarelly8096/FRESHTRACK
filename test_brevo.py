
import os
import requests
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

api_key = os.getenv("BREVO_API_KEY")
sender_email = os.getenv("BREVO_SENDER_EMAIL")
sender_name = os.getenv("BREVO_SENDER_NAME", "Traceroot")

if not api_key or not sender_email:
    print("ERROR: Brevo configuration is missing.")
    raise SystemExit(1)

payload = {
    "sender": {
        "name": sender_name,
        "email": sender_email
    },
    "to": [
        {"email": sender_email}
    ],
    "subject": "Traceroot OTP Email Test",
    "textContent": (
        "Traceroot email test successful. "
        "Your Brevo sender configuration is working."
    )
}

try:
    response = requests.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={
            "accept": "application/json",
            "api-key": api_key.strip(),
            "content-type": "application/json"
        },
        json=payload,
        timeout=20
    )

    if response.status_code in (200, 201, 202):
        print("SUCCESS: Brevo accepted the test email.")
        print("Response:", response.text)
        print("Check your inbox and spam folder.")
    else:
        print("FAILED: Brevo rejected the email.")
        print("Status:", response.status_code)
        print("Details:", response.text)

except requests.RequestException as error:
    print("Connection error:", error)
