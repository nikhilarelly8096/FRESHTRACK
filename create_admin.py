
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash
from database import get_db
import os

load_dotenv()

email = os.getenv("ADMIN_EMAIL", "").strip().lower()
password = os.getenv("ADMIN_PASSWORD", "")

if not email or not password:
    raise ValueError("ADMIN_EMAIL or ADMIN_PASSWORD missing in .env")

if len(password) < 12:
    raise ValueError("Admin password must be at least 12 characters.")

with get_db() as conn:
    existing = conn.execute(
        "SELECT id, role FROM users WHERE lower(email) = ?",
        (email,)
    ).fetchone()

    if existing:
        if existing["role"] == "admin":
            print("Admin account already exists!")
        else:
            print("This email already belongs to a customer account.")
            print("Use a different email for the admin account.")
    else:
        conn.execute(
            """
            INSERT INTO users
            (full_name, email, password_hash, role)
            VALUES (?, ?, ?, ?)
            """,
            (
                "FreshTrack Admin",
                email,
                generate_password_hash(password),
                "admin"
            )
        )
        print("ADMIN ACCOUNT CREATED SUCCESSFULLY!")
