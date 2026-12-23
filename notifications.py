

import os
import smtplib
import logging

from dotenv import load_dotenv
from email.message import EmailMessage

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def send_email(to_email, subject, message):
    """Send a plain-text email using Gmail SMTP."""

    mail_server = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    mail_port = int(os.getenv("MAIL_PORT", "587"))
    username = os.getenv("MAIL_USERNAME")
    password = os.getenv("MAIL_PASSWORD")
    sender = os.getenv("MAIL_DEFAULT_SENDER", username)

    if not username or not password:
        logger.error("Gmail configuration is missing.")
        return False

    if not to_email:
        logger.error("Recipient email is missing.")
        return False

    email = EmailMessage()
    email["Subject"] = subject
    email["From"] = f'{os.getenv("MAIL_SENDER_NAME", "FreshTrack")} <{sender}>'
    email["To"] = to_email
    email.set_content(message)

    try:
        with smtplib.SMTP(
            mail_server,
            mail_port,
            timeout=30
        ) as smtp:

            smtp.ehlo()

            if os.getenv("MAIL_USE_TLS", "True").lower() == "true":
                smtp.starttls()
                smtp.ehlo()

            smtp.login(username, password)
            smtp.send_message(email)

        logger.info("Email sent successfully to %s", to_email)
        return True

    except Exception:
        logger.exception("Email sending failed.")
        return False


def send_welcome_email(name, email):
    subject = "Welcome to FreshTrack"

    message = f"""
Hello {name},

Welcome to FreshTrack!

Your account has been successfully registered.

Thank you for joining FreshTrack.

Regards,
FreshTrack Team
"""

    return send_email(email, subject, message)


def send_order_email(name, email, order_id, total_amount):
    subject = f"FreshTrack Order Confirmation #{order_id}"

    message = f"""
Hello {name},

Your FreshTrack order has been placed successfully.

Order ID: {order_id}
Total Amount: Rs. {total_amount}

Thank you for shopping with FreshTrack.

Regards,
FreshTrack Team
"""

    return send_email(email, subject, message)


def send_password_reset_email(email, reset_link):
    subject = "FreshTrack Password Reset"

    message = f"""
Hello,

You requested a password reset.

Use the following link to reset your password:

{reset_link}

If you did not request this, please ignore this email.

Regards,
FreshTrack Team
"""

    return send_email(email, subject, message)


if __name__ == "__main__":
    recipient = os.getenv("MAIL_USERNAME")

    if send_email(
        recipient,
        "FreshTrack SMTP Test",
        "Your FreshTrack email notifications are working!"
    ):
        print("SUCCESS: Email sent.")
    else:
        print("FAILED: Email was not sent.")
