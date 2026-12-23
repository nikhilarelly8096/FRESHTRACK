
import os
import smtplib
from dotenv import load_dotenv
from email.message import EmailMessage

load_dotenv()

msg = EmailMessage()
msg["Subject"] = "FreshTrack Email Test"
msg["From"] = os.getenv("MAIL_USERNAME")
msg["To"] = os.getenv("MAIL_USERNAME")
msg.set_content(
    "Congratulations! FreshTrack email notifications are working."
)

try:
    with smtplib.SMTP(
        os.getenv("MAIL_SERVER", "smtp.gmail.com"),
        int(os.getenv("MAIL_PORT", "587")),
        timeout=20
    ) as smtp:
        smtp.starttls()
        smtp.login(
            os.getenv("MAIL_USERNAME"),
            os.getenv("MAIL_PASSWORD")
        )
        smtp.send_message(msg)

    print("SUCCESS: Test email sent!")

except Exception as error:
    print("FAILED:", repr(error))
