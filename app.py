import os
import sqlite3
import logging
import secrets
import smtplib
import random
import time
from pathlib import Path
from datetime import datetime, timedelta
from functools import wraps
from email.message import EmailMessage

from dotenv import load_dotenv
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, jsonify
)
from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)
from werkzeug.utils import secure_filename
from twilio.rest import Client

# ==================================================
# CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATABASE_PATH = Path(
    os.getenv("DATABASE_PATH", "freshtrack.db")
)

if not DATABASE_PATH.is_absolute():
    DATABASE_PATH = BASE_DIR / DATABASE_PATH

DATABASE_PATH = DATABASE_PATH.resolve()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("FreshTrack")

SECRET_KEY = os.getenv("SECRET_KEY") or os.getenv("FLASK_SECRET_KEY")

if not SECRET_KEY:
    SECRET_KEY = secrets.token_hex(32)
    logger.warning("Temporary SECRET_KEY generated.")

app = Flask(__name__)
app.secret_key = SECRET_KEY

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.getenv("COOKIE_SECURE", "false").lower() == "true"
)

UPLOAD_FOLDER = BASE_DIR / "static" / "uploads" / "products"
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)

ALLOWED_IMAGE_EXTENSIONS = {
    "png", "jpg", "jpeg", "webp"
}

# ==================================================
# TWILIO SMS / OTP CONFIG
# ==================================================

ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_PHONE = os.getenv("TWILIO_PHONE_NUMBER")
OTP_TTL_SECONDS = 300


def get_twilio_client():
    if ACCOUNT_SID and AUTH_TOKEN:
        return Client(ACCOUNT_SID, AUTH_TOKEN)
    return None

# ==================================================
# OPTIONAL SOCKET.IO
# ==================================================

try:
    from flask_socketio import SocketIO
    socketio = SocketIO(app, cors_allowed_origins="*")
except ImportError:
    socketio = None
    logger.warning("Flask-SocketIO is not installed.")

# ==================================================
# DATABASE HELPERS
# ==================================================

def get_db():
    connection = sqlite3.connect(
        str(DATABASE_PATH),
        timeout=30
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def check_database():
    """
    Validate the existing SQLite database before any schema migration.

    This function deliberately does NOT create, reset, delete, or repair a
    database. A damaged database must be recovered to a separate file first.
    All rows returned by PRAGMA integrity_check are inspected.
    """
    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DATABASE_PATH}. "
            "FreshTrack will not create an empty database automatically. "
            "Restore or explicitly create the database first."
        )

    if DATABASE_PATH.stat().st_size == 0:
        raise sqlite3.DatabaseError(
            f"Database file is empty (0 bytes): {DATABASE_PATH}. "
            "Startup stopped to protect your data."
        )

    connection = None
    try:
        connection = sqlite3.connect(
            str(DATABASE_PATH),
            timeout=30
        )
        connection.execute("PRAGMA busy_timeout = 30000")
        results = connection.execute(
            "PRAGMA integrity_check"
        ).fetchall()

        messages = [str(row[0]) for row in results]

        if messages != ["ok"]:
            details = "; ".join(messages[:20]) or "No integrity result returned"
            raise sqlite3.DatabaseError(
                f"SQLite integrity check failed for {DATABASE_PATH}: {details}. "
                "Do not run initialize_database() on this file. "
                "Recover readable records into a separate database first."
            )

        logger.info("Database integrity check passed: %s", DATABASE_PATH)
        return True

    except sqlite3.DatabaseError as exc:
        logger.exception("SQLite database integrity check failed: %s", DATABASE_PATH)
        raise sqlite3.DatabaseError(
            f"FreshTrack cannot safely use database '{DATABASE_PATH}'. "
            f"SQLite reported: {exc}"
        ) from exc

    finally:
        if connection is not None:
            connection.close()


def table_exists(connection, table_name):
    result = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type='table' AND name=?
        """,
        (table_name,)
    ).fetchone()
    return result is not None


def get_columns(connection, table_name):
    if not table_exists(connection, table_name):
        return []

    return [
        row["name"]
        for row in connection.execute(
            f'PRAGMA table_info("{table_name}")'
        ).fetchall()
    ]


def ensure_column(connection, table_name, column_name, definition):
    if column_name not in get_columns(connection, table_name):
        connection.execute(
            f'ALTER TABLE "{table_name}" '
            f'ADD COLUMN "{column_name}" {definition}'
        )


def query_one(sql, params=()):
    with get_db() as connection:
        row = connection.execute(sql, params).fetchone()
        return dict(row) if row else None


def query_all(sql, params=()):
    with get_db() as connection:
        return [
            dict(row)
            for row in connection.execute(sql, params).fetchall()
        ]


def execute_sql(sql, params=()):
    with get_db() as connection:
        cursor = connection.execute(sql, params)
        connection.commit()
        return cursor.lastrowid


# ==================================================
# DATABASE INITIALIZATION
# ==================================================

def initialize_database(run_integrity_check=True):
    """
    Add missing tables and columns without deleting existing data.
    Only run after the existing database passes integrity_check.
    """
    if run_integrity_check:
        check_database()

    with get_db() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT,
                password TEXT NOT NULL,
                role TEXT DEFAULT 'customer',
                user_code TEXT,
                region TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT,
                unit TEXT DEFAULT 'kg',
                price REAL DEFAULT 0,
                image TEXT,
                description TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS warehouses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                location TEXT,
                latitude REAL,
                longitude REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                warehouse_id INTEGER,
                product_id INTEGER,
                quantity REAL DEFAULT 0,
                reserved_quantity REAL DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT,
                region TEXT,
                product_id INTEGER,
                term TEXT,
                action TEXT,
                quantity REAL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                product_id INTEGER,
                quantity REAL,
                total_amount REAL,
                status TEXT DEFAULT 'Pending',
                region TEXT,
                delivery_location TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS shipments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER,
                warehouse_id INTEGER,
                destination TEXT,
                status TEXT DEFAULT 'Pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS market_prices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER,
                region TEXT,
                price REAL,
                recorded_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS market_rate_details (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER,
                commodity TEXT,
                state TEXT,
                district TEXT,
                market TEXT,
                min_price REAL,
                max_price REAL,
                modal_price REAL,
                price_per_kg REAL,
                arrival_date TEXT,
                source TEXT,
                fetched_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS market_rate_sync (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT,
                status TEXT,
                records_received INTEGER DEFAULT 0,
                records_fetched INTEGER DEFAULT 0,
                records_saved INTEGER DEFAULT 0,
                message TEXT,
                started_at TEXT,
                completed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                token TEXT UNIQUE,
                expires_at TEXT,
                used INTEGER DEFAULT 0
            );
            """
        )

        migrations = {
            "users": {
                "phone": "TEXT",
                "role": "TEXT DEFAULT 'customer'",
                "user_code": "TEXT",
                "region": "TEXT",
                "created_at": "TEXT"
            },
            "products": {
                "category": "TEXT",
                "unit": "TEXT DEFAULT 'kg'",
                "price": "REAL DEFAULT 0",
                "image": "TEXT",
                "description": "TEXT",
                "created_at": "TEXT"
            },
            "warehouses": {
                "location": "TEXT",
                "latitude": "REAL",
                "longitude": "REAL",
                "created_at": "TEXT"
            },
            "inventory": {
                "warehouse_id": "INTEGER",
                "product_id": "INTEGER",
                "quantity": "REAL DEFAULT 0",
                "reserved_quantity": "REAL DEFAULT 0",
                "updated_at": "TEXT"
            },
            "events": {
                "event_type": "TEXT",
                "region": "TEXT",
                "product_id": "INTEGER",
                "term": "TEXT",
                "action": "TEXT",
                "quantity": "REAL DEFAULT 0",
                "created_at": "TEXT"
            },
            "orders": {
                "user_id": "INTEGER",
                "product_id": "INTEGER",
                "quantity": "REAL",
                "total_amount": "REAL",
                "status": "TEXT DEFAULT 'Pending'",
                "region": "TEXT",
                "delivery_location": "TEXT",
                "created_at": "TEXT"
            },
            "shipments": {
                "order_id": "INTEGER",
                "warehouse_id": "INTEGER",
                "destination": "TEXT",
                "status": "TEXT DEFAULT 'Pending'",
                "created_at": "TEXT"
            },
            "market_prices": {
                "product_id": "INTEGER",
                "region": "TEXT",
                "price": "REAL",
                "recorded_at": "TEXT"
            },
            "market_rate_details": {
                "product_id": "INTEGER",
                "commodity": "TEXT",
                "state": "TEXT",
                "district": "TEXT",
                "market": "TEXT",
                "min_price": "REAL",
                "max_price": "REAL",
                "modal_price": "REAL",
                "price_per_kg": "REAL",
                "arrival_date": "TEXT",
                "source": "TEXT",
                "fetched_at": "TEXT"
            },
            "market_rate_sync": {
                "source": "TEXT",
                "status": "TEXT",
                "records_received": "INTEGER DEFAULT 0",
                "records_fetched": "INTEGER DEFAULT 0",
                "records_saved": "INTEGER DEFAULT 0",
                "message": "TEXT",
                "started_at": "TEXT",
                "completed_at": "TEXT"
            }
        }

        for table, columns in migrations.items():
            for column, definition in columns.items():
                ensure_column(connection, table, column, definition)

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_inventory_product ON inventory(product_id)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_market_product ON market_rate_details(product_id)"
        )

        connection.commit()

    create_default_admin()
    logger.info("FreshTrack database initialized.")


def initialize_product_features(run_integrity_check=False):
    if run_integrity_check:
        check_database()

    with get_db() as connection:
        ensure_column(connection, "products", "farmer_id", "INTEGER")
        ensure_column(connection, "users", "state", "TEXT")
        ensure_column(connection, "users", "district", "TEXT")
        ensure_column(connection, "users", "mandal", "TEXT")
        ensure_column(connection, "users", "village", "TEXT")
        ensure_column(connection, "users", "pincode", "TEXT")

        connection.execute("""
            CREATE TABLE IF NOT EXISTS cart (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                buyer_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity REAL NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(buyer_id, product_id)
            )
        """)

        cart_columns = get_columns(connection, "cart")
        product_columns = get_columns(connection, "products")

        logger.info("Existing cart columns: %s", cart_columns)

        if "farmer_id" in product_columns:
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_products_farmer
                ON products(farmer_id)
            """)

        if "buyer_id" in cart_columns:
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_cart_buyer
                ON cart(buyer_id)
            """)

        connection.commit()

    logger.info("Product and cart database updates completed.")


# ==================================================
# DEFAULT ADMIN ACCOUNT
# ==================================================

def create_default_admin():
    admin_email = os.getenv(
        "ADMIN_EMAIL",
        "admin@freshtrack.com"
    ).strip().lower()

    admin_password = os.getenv("ADMIN_PASSWORD")

    if not admin_password:
        logger.warning(
            "ADMIN_PASSWORD is not configured. "
            "Create the admin account manually or configure .env."
        )
        return

    existing = query_one(
        "SELECT id FROM users WHERE email = ?",
        (admin_email,)
    )

    if existing:
        return

    execute_sql(
        """
        INSERT INTO users
        (name, email, password, role, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            "FreshTrack Administrator",
            admin_email,
            generate_password_hash(admin_password),
            "admin",
            datetime.now().isoformat()
        )
    )

    logger.info("Default admin account created.")


# ==================================================
# REQUEST & AUTH HELPERS
# ==================================================

def read_request_data():
    if request.is_json:
        return request.get_json(silent=True) or {}
    return request.form.to_dict()


def success_response(message, data=None, status=200):
    response = {
        "success": True,
        "message": message
    }
    if data is not None:
        response["data"] = data
    return jsonify(response), status


def error_response(message, status=400):
    return jsonify({
        "success": False,
        "message": message
    }), status


def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return query_one(
        """
        SELECT id, name, email, phone, role, region
        FROM users
        WHERE id = ?
        """,
        (user_id,)
    )


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            if request.path.startswith("/api/"):
                return error_response("Please log in.", 401)
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            if request.path.startswith("/api/"):
                return error_response("Please log in.", 401)
            return redirect(url_for("admin_login"))
        if user.get("role") != "admin":
            if request.path.startswith("/api/"):
                return error_response("Admin access required.", 403)
            flash("Admin access required.", "error")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


def farmer_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            if request.path.startswith("/api/"):
                return error_response("Please log in.", 401)
            return redirect(url_for("login"))
        if user.get("role") != "farmer":
            if request.path.startswith("/api/"):
                return error_response("Farmer access required.", 403)
            flash("Farmer access required.", "error")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


# ==================================================
# EMAIL SERVICE
# ==================================================

def send_email(to_email, subject, body):
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")

    if not smtp_user or not smtp_password:
        logger.warning("SMTP is not configured. Email was not sent.")
        return False

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = smtp_user
    message["To"] = to_email
    message.set_content(body)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(message)
        return True
    except Exception:
        logger.exception("Email sending failed.")
        return False


# ==================================================
# AUTH & DASHBOARD ROUTES
# ==================================================

@app.route("/", methods=["GET"])
def index():
    latest_rates = query_all(
        """
        SELECT product_id, commodity, market, modal_price, arrival_date
        FROM market_rate_details
        WHERE (product_id, id) IN (
            SELECT product_id, MAX(id)
            FROM market_rate_details
            GROUP BY product_id
        )
        """
    )
    rate_map = {item["product_id"]: item for item in latest_rates}
    return render_template("index.html", market_rates=rate_map)



@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    data = read_request_data()
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    phone = str(data.get("phone", "")).strip()
    password = str(data.get("password", ""))
    region = str(data.get("region", "")).strip()

    if session.get("phone_verified") != phone:
        if request.is_json:
            return error_response("Please verify your phone number via OTP first.", 400)
        flash("Please verify your phone number via OTP first.", "error")
        return redirect(url_for("register"))

    if not name or not email or not password:
        if request.is_json:
            return error_response("Please complete all required fields.")
        flash("Please complete all required fields.", "error")
        return redirect(url_for("register"))

    if len(password) < 8:
        if request.is_json:
            return error_response("Password must contain at least 8 characters.")
        flash("Password must contain at least 8 characters.", "error")
        return redirect(url_for("register"))

    if query_one("SELECT id FROM users WHERE email = ?", (email,)):
        if request.is_json:
            return error_response("An account with this email already exists.", 409)
        flash("An account with this email already exists.", "error")
        return redirect(url_for("register"))

    try:
        execute_sql(
            """
            INSERT INTO users
            (name, email, phone, password, role, region, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                email,
                phone,
                generate_password_hash(password),
                "customer",
                region,
                datetime.now().isoformat()
            )
        )
        session.pop("phone_verified", None)
        send_email(
            email,
            "Welcome to FreshTrack",
            f"Hello {name},\n\nYour FreshTrack account has been created."
        )
        if request.is_json:
            return success_response("Registration successful.", status=201)
        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))
    except sqlite3.IntegrityError:
        if request.is_json:
            return error_response("This email is already registered.", 409)
        flash("This email is already registered.", "error")
        return redirect(url_for("register"))
    except Exception:
        logger.exception("Customer registration failed.")
        if request.is_json:
            return error_response("Registration failed. Please try again.", 500)
        flash("Registration failed. Please try again.", "error")
        return redirect(url_for("register"))



@app.route("/farmer/register", methods=["GET", "POST"])
def farmer_register():
    if request.method == "GET":
        return render_template("farmer_register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    password = request.form.get("password", "")
    region = request.form.get("region", "").strip()

    if not name or not email or not password:
        flash("Please complete all required fields.", "error")
        return redirect(url_for("farmer_register"))

    if len(password) < 8:
        flash("Password must contain at least 8 characters.", "error")
        return redirect(url_for("farmer_register"))

    if query_one("SELECT id FROM users WHERE email = ?", (email,)):
        flash("This email is already registered.", "error")
        return redirect(url_for("farmer_register"))

    try:
        execute_sql(
            """
            INSERT INTO users
            (name, email, phone, password, role, region, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                email,
                phone,
                generate_password_hash(password),
                "farmer",
                region,
                datetime.now().isoformat()
            )
        )
        send_email(
            email,
            "FreshTrack Farmer Registration",
            f"Hello {name},\n\nYour farmer account has been created."
        )
        flash("Farmer registration successful. Please log in.", "success")
        return redirect(url_for("login"))
    except sqlite3.IntegrityError:
        flash("This email is already registered.", "error")
        return redirect(url_for("farmer_register"))
    except Exception:
        logger.exception("Farmer registration failed.")
        flash("Farmer registration failed.", "error")
        return redirect(url_for("farmer_register"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    data = read_request_data()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    user = query_one("SELECT * FROM users WHERE email = ?", (email,))
    if not user or not check_password_hash(user["password"], password):
        if request.is_json:
            return error_response("Invalid email or password.", 401)
        flash("Invalid email or password.", "error")
        return redirect(url_for("login"))

    session.clear()
    session["user_id"] = user["id"]
    session["role"] = user["role"]

    if request.is_json:
        return jsonify({
            "success": True,
            "message": "Login successful.",
            "user": {
                "id": user["id"],
                "name": user["name"],
                "email": user["email"],
                "role": user["role"]
            }
        })

    if user["role"] == "admin":
        return redirect(url_for("admin_dashboard"))
    if user["role"] == "farmer":
        return redirect(url_for("farmer_dashboard"))
    return redirect(url_for("customer_dashboard"))


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "GET":
        return render_template("admin_login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    user = query_one(
        "SELECT * FROM users WHERE email = ? AND role = 'admin'",
        (email,)
    )
    if not user or not check_password_hash(user["password"], password):
        flash("Invalid admin email or password.", "error")
        return redirect(url_for("admin_login"))

    session.clear()
    session["user_id"] = user["id"]
    session["role"] = "admin"
    return redirect(url_for("admin_dashboard"))


@app.route("/customer-login", methods=["GET", "POST"])
def customer_login():
    return login()


@app.route("/api/login", methods=["POST"])
def api_login():
    data = read_request_data()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    user = query_one("SELECT * FROM users WHERE email = ?", (email,))
    if not user or not check_password_hash(user["password"], password):
        return error_response("Invalid email or password.", 401)

    session.clear()
    session["user_id"] = user["id"]
    session["role"] = user["role"]

    return jsonify({
        "success": True,
        "message": "Login successful.",
        "user": {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "role": user["role"]
        }
    })


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    if request.method == "POST" or request.is_json:
        return success_response("Logged out successfully.")
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


@app.route("/api/me", methods=["GET"])
@login_required
def me():
    return jsonify({"success": True, "user": current_user()})


@app.route("/customer")
@app.route("/customer/dashboard")
@login_required
def customer_dashboard():
    user = current_user()
    if user["role"] == "admin":
        return redirect(url_for("admin_dashboard"))
    if user["role"] == "farmer":
        return redirect(url_for("farmer_dashboard"))
    return render_template("customer_dashboard.html", user=user)


@app.route("/farmer")
@app.route("/farmer/dashboard")
@farmer_required
def farmer_dashboard():
    return render_template("farmer_dashboard.html", user=current_user())


@app.route("/admin")
@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    return render_template("admin.html", user=current_user())


# ==================================================
# TWILIO OTP ROUTES
# ==================================================

@app.post("/send-otp")
def send_otp():
    data = request.get_json(silent=True) or {}
    phone = (data.get("phone") or "").strip()

    if not phone.startswith("+"):
        return jsonify({"error": "Use E.164 format, e.g. +919876543210"}), 400

    otp = f"{random.randint(100000, 999999)}"
    session["pending_otp"] = {
        "phone": phone,
        "code": otp,
        "expires_at": time.time() + OTP_TTL_SECONDS,
    }

    client = get_twilio_client()
    if client and TWILIO_PHONE:
        try:
            message = client.messages.create(
                body=f"Your FreshTrack verification code is {otp}",
                from_=TWILIO_PHONE,
                to=phone,
            )
            return jsonify({"status": "sent", "sid": message.sid})
        except Exception as exc:
            return jsonify({"error": f"Twilio send failed: {exc}"}), 502

    logger.info("[DEV OTP] %s -> %s", phone, otp)
    return jsonify({"status": "dev_console_otp", "message": "Check terminal for OTP"})


@app.post("/verify-otp")
def verify_otp():
    data = request.get_json(silent=True) or {}
    phone = (data.get("phone") or "").strip()
    code = (data.get("otp") or "").strip()

    record = session.get("pending_otp")
    if not record:
        return jsonify({"error": "No OTP requested"}), 400

    if time.time() > record["expires_at"]:
        session.pop("pending_otp", None)
        return jsonify({"error": "OTP expired"}), 400

    if record["phone"] != phone or record["code"] != code:
        return jsonify({"error": "Invalid OTP"}), 400

    session.pop("pending_otp", None)
    return jsonify({"status": "verified", "phone": phone})


# ==================================================
# IMAGE & PRODUCT HELPERS
# ==================================================

def allowed_image(filename):
    if not filename or "." not in filename:
        return False
    extension = filename.rsplit(".", 1)[1].lower()
    return extension in ALLOWED_IMAGE_EXTENSIONS


def save_product_image(file):
    if not file or not file.filename:
        return None
    if not allowed_image(file.filename):
        raise ValueError("Only PNG, JPG, JPEG and WEBP images are allowed.")

    original_name = secure_filename(file.filename)
    if not original_name:
        raise ValueError("Invalid image filename.")

    extension = original_name.rsplit(".", 1)[1].lower()
    filename = f"{secrets.token_hex(16)}.{extension}"
    file.save(UPLOAD_FOLDER / filename)
    return f"uploads/products/{filename}"


def build_product_response(product):
    if not product:
        return None
    row = dict(product) if not isinstance(product, dict) else product
    stock = row.get("available_stock")
    if stock is None:
        stock = row.get("stock", 0)
    return {
        "id": row.get("id"),
        "name": row.get("name"),
        "category": row.get("category"),
        "unit": row.get("unit"),
        "price": row.get("price"),
        "market_rate": row.get("market_rate"),
        "stock": stock,
        "available_stock": stock,
        "image": row.get("image"),
        "description": row.get("description"),
        "farmer_id": row.get("farmer_id"),
        "farmer_name": row.get("farmer_name"),
        "created_at": row.get("created_at")
    }


def fetch_product_by_id(product_id):
    return query_one(
        """
        SELECT p.*, u.name AS farmer_name
        FROM products p
        LEFT JOIN users u ON u.id = p.farmer_id
        WHERE p.id = ?
        """,
        (product_id,)
    )


# ==================================================
# PRODUCT APIs
# ==================================================

@app.route("/api/products", methods=["GET"])
def get_products():
    try:
        search = request.args.get("search", "").strip()
        category = request.args.get("category", "").strip()

        sql = """
            SELECT
                p.*,
                u.name AS farmer_name,
                COALESCE(
                    (
                        SELECT COALESCE(m.modal_price, m.price_per_kg * 100)
                        FROM market_rate_details m
                        WHERE m.product_id = p.id
                        ORDER BY m.id DESC
                        LIMIT 1
                    ),
                    (
                        SELECT COALESCE(m.modal_price, m.price_per_kg * 100)
                        FROM market_rate_details m
                        WHERE LOWER(TRIM(COALESCE(m.commodity, ''))) = LOWER(TRIM(p.name))
                        ORDER BY m.id DESC
                        LIMIT 1
                    )
                ) AS market_rate,
                COALESCE(inv.total_qty, 0) AS available_stock
            FROM products p
            LEFT JOIN users u ON u.id = p.farmer_id
            LEFT JOIN (
                SELECT product_id, SUM(COALESCE(quantity, 0) - COALESCE(reserved_quantity, 0)) AS total_qty
                FROM inventory
                GROUP BY product_id
            ) inv ON inv.product_id = p.id
            WHERE 1=1
        """

        params = []
        if search:
            sql += """
                AND (
                    p.name LIKE ?
                    OR p.category LIKE ?
                    OR p.description LIKE ?
                )
            """
            keyword = f"%{search}%"
            params.extend([keyword, keyword, keyword])

        if category and category.lower() != "all":
            sql += " AND p.category = ?"
            params.append(category)

        sql += " ORDER BY p.id DESC"
        products = query_all(sql, tuple(params))

        return jsonify({
            "success": True,
            "count": len(products),
            "products": [build_product_response(p) for p in products]
        })
    except Exception:
        logger.exception("Could not retrieve products.")
        return error_response("Unable to retrieve products.", 500)


@app.route("/api/farmer/products", methods=["GET"])
@farmer_required
def farmer_get_products():
    user = current_user()
    products = query_all(
        """
        SELECT p.*, u.name AS farmer_name
        FROM products p
        LEFT JOIN users u ON u.id = p.farmer_id
        WHERE p.farmer_id = ?
        ORDER BY p.id DESC
        """,
        (user["id"],)
    )
    return jsonify({
        "success": True,
        "count": len(products),
        "products": [build_product_response(p) for p in products]
    })


@app.route("/api/farmer/products/<int:product_id>", methods=["PUT", "POST"])
@farmer_required
def farmer_update_product(product_id):
    user = current_user()
    product = query_one(
        "SELECT * FROM products WHERE id = ? AND farmer_id = ?",
        (product_id, user["id"])
    )
    if not product:
        return error_response("Product not found or access denied.", 404)

    data = read_request_data()
    name = str(data.get("name", product["name"])).strip()
    category = str(data.get("category", product["category"] or "")).strip()
    unit = str(data.get("unit", product["unit"] or "kg")).strip()
    description = str(data.get("description", product["description"] or "")).strip()

    try:
        price = float(data.get("price", product["price"]))
    except (TypeError, ValueError):
        return error_response("Invalid price.")

    if not name or not category or price <= 0:
        return error_response("Enter valid product details.")
    if unit not in ("kg", "gram", "piece", "dozen", "box"):
        return error_response("Invalid product unit.")

    image_path = product["image"]
    try:
        image_file = request.files.get("image")
        if image_file and image_file.filename:
            image_path = save_product_image(image_file)

        execute_sql(
            """
            UPDATE products
            SET name = ?, category = ?, unit = ?, price = ?, image = ?, description = ?
            WHERE id = ? AND farmer_id = ?
            """,
            (name, category, unit, price, image_path, description, product_id, user["id"])
        )
        return jsonify({
            "success": True,
            "message": "Product updated successfully.",
            "product": build_product_response(fetch_product_by_id(product_id))
        })
    except ValueError as exc:
        return error_response(str(exc))
    except Exception:
        logger.exception("Farmer product update failed.")
        return error_response("Unable to update product.", 500)


@app.route("/api/farmer/products/<int:product_id>", methods=["DELETE"])
@farmer_required
def farmer_delete_product(product_id):
    user = current_user()
    product = query_one(
        "SELECT id FROM products WHERE id = ? AND farmer_id = ?",
        (product_id, user["id"])
    )
    if not product:
        return error_response("Product not found or access denied.", 404)

    if query_one("SELECT id FROM orders WHERE product_id = ? LIMIT 1", (product_id,)):
        return error_response("This product has order history and cannot be deleted.")

    execute_sql("DELETE FROM cart WHERE product_id = ?", (product_id,))
    execute_sql(
        "DELETE FROM products WHERE id = ? AND farmer_id = ?",
        (product_id, user["id"])
    )
    return success_response("Product deleted successfully.")


@app.route("/api/admin/products", methods=["POST"])
@admin_required
def admin_add_product():
    data = read_request_data()
    name = str(data.get("name", "")).strip()
    category = str(data.get("category", "")).strip()
    unit = str(data.get("unit", "kg")).strip()
    description = str(data.get("description", "")).strip()

    try:
        price = float(data.get("price", 0))
    except (TypeError, ValueError):
        return error_response("Invalid product price.")

    if not name or not category or price <= 0:
        return error_response("Enter valid product details.")

    try:
        image_file = request.files.get("image")
        image_path = save_product_image(image_file) if image_file and image_file.filename else None

        product_id = execute_sql(
            """
            INSERT INTO products
            (name, category, unit, price, image, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (name, category, unit, price, image_path, description, datetime.now().isoformat())
        )
        return jsonify({
            "success": True,
            "message": "Product created successfully.",
            "product": build_product_response(fetch_product_by_id(product_id))
        }), 201
    except ValueError as exc:
        return error_response(str(exc))
    except Exception:
        logger.exception("Admin product creation failed.")
        return error_response("Unable to create product.", 500)


@app.route("/api/admin/products", methods=["GET"])
@admin_required
def admin_get_products():
    products = query_all(
        """
        SELECT p.*, u.name AS farmer_name
        FROM products p
        LEFT JOIN users u ON u.id = p.farmer_id
        ORDER BY p.id DESC
        """
    )
    return jsonify({
        "success": True,
        "count": len(products),
        "products": [build_product_response(p) for p in products]
    })


@app.route("/api/admin/products/<int:product_id>", methods=["PUT", "POST"])
@admin_required
def admin_update_product(product_id):
    product = query_one("SELECT * FROM products WHERE id = ?", (product_id,))
    if not product:
        return error_response("Product not found.", 404)

    data = read_request_data()
    name = str(data.get("name", product["name"])).strip()
    category = str(data.get("category", product["category"] or "")).strip()
    unit = str(data.get("unit", product["unit"] or "kg")).strip()
    description = str(data.get("description", product["description"] or "")).strip()

    try:
        price = float(data.get("price", product["price"]))
    except (TypeError, ValueError):
        return error_response("Invalid price.")

    if not name or not category or price <= 0:
        return error_response("Enter valid product details.")

    image_path = product["image"]
    try:
        image_file = request.files.get("image")
        if image_file and image_file.filename:
            image_path = save_product_image(image_file)

        execute_sql(
            """
            UPDATE products
            SET name = ?, category = ?, unit = ?, price = ?, image = ?, description = ?
            WHERE id = ?
            """,
            (name, category, unit, price, image_path, description, product_id)
        )
        return jsonify({
            "success": True,
            "message": "Product updated successfully.",
            "product": build_product_response(fetch_product_by_id(product_id))
        })
    except ValueError as exc:
        return error_response(str(exc))
    except Exception:
        logger.exception("Admin product update failed.")
        return error_response("Unable to update product.", 500)


# ==================================================
# CART & ORDER APIs (buyer_id)
# ==================================================

def _upsert_cart_item(user_id, product_id, quantity):
    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero.")
    if not query_one("SELECT id FROM products WHERE id = ?", (product_id,)):
        return False

    with get_db() as connection:
        connection.execute(
            """
            INSERT INTO cart (buyer_id, product_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(buyer_id, product_id)
            DO UPDATE SET quantity = quantity + excluded.quantity
            """,
            (user_id, product_id, quantity)
        )
        connection.commit()
    return True


@app.route("/api/cart", methods=["GET", "POST"])
@login_required
def cart_collection():
    user = current_user()
    if user["role"] != "customer":
        return error_response("Only customers can use the shopping cart.", 403)

    if request.method == "POST":
        data = read_request_data()
        try:
            product_id = int(data.get("product_id"))
            quantity = float(data.get("quantity", 1))
        except (TypeError, ValueError):
            return error_response("Invalid product or quantity.")
        try:
            if not _upsert_cart_item(user["id"], product_id, quantity):
                return error_response("Product not found.", 404)
        except ValueError as exc:
            return error_response(str(exc))
        return success_response("Product added to cart.", status=201)

    items = query_all(
        """
        SELECT
            c.id AS cart_id,
            c.quantity,
            p.id AS product_id,
            p.name,
            p.category,
            p.unit,
            p.price,
            p.image,
            (c.quantity * p.price) AS subtotal
        FROM cart c
        JOIN products p ON p.id = c.product_id
        WHERE c.buyer_id = ?
        ORDER BY c.id DESC
        """,
        (user["id"],)
    )
    total = sum(float(item["subtotal"] or 0) for item in items)
    return jsonify({"success": True, "items": items, "total": round(total, 2)})


@app.route("/api/cart/<int:product_id>", methods=["PUT", "DELETE"])
@login_required
def cart_item_by_product(product_id):
    user = current_user()
    if user["role"] != "customer":
        return error_response("Only customers can modify the cart.", 403)

    if request.method == "DELETE":
        execute_sql(
            "DELETE FROM cart WHERE buyer_id = ? AND product_id = ?",
            (user["id"], product_id)
        )
        return success_response("Item removed from cart.")

    data = read_request_data()
    try:
        quantity = float(data.get("quantity"))
    except (TypeError, ValueError):
        return error_response("Invalid quantity.")

    if quantity <= 0:
        execute_sql(
            "DELETE FROM cart WHERE buyer_id = ? AND product_id = ?",
            (user["id"], product_id)
        )
        return success_response("Item removed from cart.")

    execute_sql(
        "UPDATE cart SET quantity = ? WHERE buyer_id = ? AND product_id = ?",
        (quantity, user["id"], product_id)
    )
    return success_response("Cart updated successfully.")


@app.route("/api/cart/add", methods=["POST"])
@login_required
def add_to_cart():
    user = current_user()
    if user["role"] != "customer":
        return error_response("Only customers can use the shopping cart.", 403)

    data = read_request_data()
    try:
        product_id = int(data.get("product_id"))
        quantity = float(data.get("quantity", 1))
        if not _upsert_cart_item(user["id"], product_id, quantity):
            return error_response("Product not found.", 404)
    except (TypeError, ValueError) as exc:
        return error_response(str(exc) if str(exc) else "Invalid product or quantity.")

    return success_response("Product added to cart.")


@app.route("/api/cart/update", methods=["POST"])
@login_required
def update_cart():
    user = current_user()
    data = read_request_data()
    try:
        cart_id = int(data.get("cart_id"))
        quantity = float(data.get("quantity"))
    except (TypeError, ValueError):
        return error_response("Invalid cart details.")

    if quantity <= 0:
        return error_response("Quantity must be greater than zero.")

    execute_sql(
        "UPDATE cart SET quantity = ? WHERE id = ? AND buyer_id = ?",
        (quantity, cart_id, user["id"])
    )
    return success_response("Cart updated successfully.")


@app.route("/api/cart/remove/<int:cart_id>", methods=["DELETE"])
@login_required
def remove_cart_item(cart_id):
    user = current_user()
    execute_sql(
        "DELETE FROM cart WHERE id = ? AND buyer_id = ?",
        (cart_id, user["id"])
    )
    return success_response("Cart item removed.")


@app.route("/api/orders", methods=["GET", "POST"])
@login_required
def orders_collection():
    user = current_user()
    if request.method == "GET":
        orders = query_all(
            """
            SELECT o.*, p.name AS product_name, p.image AS product_image, p.unit AS product_unit
            FROM orders o
            LEFT JOIN products p ON p.id = o.product_id
            WHERE o.user_id = ?
            ORDER BY o.id DESC
            """,
            (user["id"],)
        )
        return jsonify({"success": True, "orders": orders})

    if user["role"] != "customer":
        return error_response("Only customers can place orders.", 403)

    data = read_request_data()
    raw_address = data.get("delivery_location") or data.get("delivery_address") or ""
    if isinstance(raw_address, dict):
        parts = [
            str(raw_address.get(k, "")).strip()
            for k in ("address", "village", "mandal", "district", "state", "pincode")
        ]
        delivery_location = ", ".join(p for p in parts if p)
    else:
        delivery_location = str(raw_address).strip()

    if not delivery_location:
        return error_response("Please provide your delivery address.")

    cart_items = query_all(
        """
        SELECT c.product_id, c.quantity, p.price
        FROM cart c
        JOIN products p ON p.id = c.product_id
        WHERE c.buyer_id = ?
        """,
        (user["id"],)
    )
    if not cart_items:
        return error_response("Your cart is empty.")

    created_orders = []
    try:
        with get_db() as connection:
            for item in cart_items:
                quantity = float(item["quantity"])
                price = float(item["price"])
                total_amount = quantity * price

                cursor = connection.execute(
                    """
                    INSERT INTO orders
                    (user_id, product_id, quantity, total_amount, status, region, delivery_location, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user["id"], item["product_id"], quantity, total_amount,
                        "Pending", user.get("region"), delivery_location,
                        datetime.now().isoformat()
                    )
                )
                created_orders.append(cursor.lastrowid)

            connection.execute("DELETE FROM cart WHERE buyer_id = ?", (user["id"],))
            connection.commit()

        send_email(
            user["email"],
            "FreshTrack Order Confirmation",
            (
                f"Hello {user['name']},\n\n"
                "Your FreshTrack order has been received.\n"
                f"Order IDs: {created_orders}\n"
                f"Delivery address: {delivery_location}\n\n"
                "Thank you for using FreshTrack."
            )
        )
        return jsonify({
            "success": True,
            "message": "Order placed successfully.",
            "order_ids": created_orders
        }), 201
    except Exception:
        logger.exception("Order placement failed.")
        return error_response("Unable to place order.", 500)


@app.route("/api/my-orders", methods=["GET"])
@login_required
def my_orders():
    user = current_user()
    orders = query_all(
        """
        SELECT o.*, p.name AS product_name, p.image AS product_image, p.unit AS product_unit
        FROM orders o
        LEFT JOIN products p ON p.id = o.product_id
        WHERE o.user_id = ?
        ORDER BY o.id DESC
        """,
        (user["id"],)
    )
    return jsonify({"success": True, "orders": orders})


# ==================================================
# ADMIN APIs
# ==================================================

@app.route("/api/admin/orders", methods=["GET"])
@admin_required
def admin_get_orders():
    orders = query_all("""
        SELECT o.*, u.name AS customer_name, u.email AS customer_email, p.name AS product_name
        FROM orders o
        LEFT JOIN users u ON u.id = o.user_id
        LEFT JOIN products p ON p.id = o.product_id
        ORDER BY o.id DESC
    """)
    return jsonify({"success": True, "count": len(orders), "orders": orders})


@app.route("/api/admin/orders/<int:order_id>/status", methods=["PUT", "POST"])
@admin_required
def admin_update_order_status(order_id):
    data = read_request_data()
    status = str(data.get("status", "")).strip()
    allowed_statuses = ["Pending", "Confirmed", "Processing", "Shipped", "Delivered", "Cancelled"]

    if status not in allowed_statuses:
        return error_response("Invalid order status.")
    if not query_one("SELECT id FROM orders WHERE id = ?", (order_id,)):
        return error_response("Order not found.", 404)

    execute_sql("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
    return success_response("Order status updated.")


@app.route("/api/admin/customers", methods=["GET"])
@admin_required
def admin_get_customers():
    customers = query_all("""
        SELECT id, name, email, phone, role, region, created_at
        FROM users WHERE role = 'customer' ORDER BY id DESC
    """)
    return jsonify({"success": True, "count": len(customers), "customers": customers})


@app.route("/api/admin/farmers", methods=["GET"])
@admin_required
def admin_get_farmers():
    farmers = query_all("""
        SELECT id, name, email, phone, role, region, created_at
        FROM users WHERE role = 'farmer' ORDER BY id DESC
    """)
    return jsonify({"success": True, "count": len(farmers), "farmers": farmers})


@app.route("/api/admin/inventory", methods=["GET"])
@admin_required
def admin_get_inventory():
    inventory = query_all("""
        SELECT
            i.id, i.quantity, i.reserved_quantity, i.updated_at,
            p.name AS product_name, p.unit,
            w.name AS warehouse_name, w.location AS warehouse_location
        FROM inventory i
        LEFT JOIN products p ON p.id = i.product_id
        LEFT JOIN warehouses w ON w.id = i.warehouse_id
        ORDER BY i.id DESC
    """)
    return jsonify({"success": True, "count": len(inventory), "inventory": inventory})


@app.route("/api/admin/inventory", methods=["POST", "PUT"])
@admin_required
def admin_update_inventory():
    data = read_request_data()
    try:
        product_id = int(data.get("product_id"))
        warehouse_id = int(data.get("warehouse_id"))
        quantity = float(data.get("quantity"))
    except (TypeError, ValueError):
        return error_response("Invalid inventory details.")

    if quantity < 0:
        return error_response("Quantity cannot be negative.")
    if not query_one("SELECT id FROM products WHERE id = ?", (product_id,)) or \
       not query_one("SELECT id FROM warehouses WHERE id = ?", (warehouse_id,)):
        return error_response("Product or warehouse not found.", 404)

    existing = query_one(
        "SELECT id FROM inventory WHERE product_id = ? AND warehouse_id = ?",
        (product_id, warehouse_id)
    )
    now = datetime.now().isoformat()
    if existing:
        execute_sql(
            "UPDATE inventory SET quantity = ?, updated_at = ? WHERE id = ?",
            (quantity, now, existing["id"])
        )
    else:
        execute_sql(
            """
            INSERT INTO inventory (product_id, warehouse_id, quantity, reserved_quantity, updated_at)
            VALUES (?, ?, ?, 0, ?)
            """,
            (product_id, warehouse_id, quantity, now)
        )
    return success_response("Inventory updated successfully.")


@app.route("/api/admin/warehouses", methods=["GET"])
@admin_required
def admin_get_warehouses():
    warehouses = query_all("SELECT * FROM warehouses ORDER BY id DESC")
    return jsonify({"success": True, "warehouses": warehouses})


@app.route("/api/admin/warehouses", methods=["POST"])
@admin_required
def admin_add_warehouse():
    data = read_request_data()
    name = str(data.get("name", "")).strip()
    location = str(data.get("location", "")).strip()
    if not name or not location:
        return error_response("Warehouse name and location are required.")

    warehouse_id = execute_sql(
        "INSERT INTO warehouses (name, location) VALUES (?, ?)",
        (name, location)
    )
    return jsonify({"success": True, "message": "Warehouse created.", "warehouse_id": warehouse_id}), 201


# ==================================================
# MARKET PRICE & DEMAND APIs
# ==================================================

def get_market_service():
    try:
        from services import market_api_service
        return market_api_service
    except ImportError:
        logger.exception("Market API service could not be imported.")
        return None


@app.route("/api/market-rates", methods=["GET"])
def get_public_market_rates():
    """Return market-rate records for public product/market displays."""
    try:
        limit = request.args.get("limit", default=100, type=int)
        limit = max(1, min(limit or 100, 200))

        filters = []
        params = []
        for field in ("commodity", "state", "district"):
            value = request.args.get(field, "").strip()
            if value:
                filters.append(f"{field} LIKE ?")
                params.append(f"%{value}%")

        where_clause = " WHERE " + " AND ".join(filters) if filters else ""
        sql = f"""
            SELECT id, product_id, commodity, state, district, market,
                   min_price, max_price, modal_price, price_per_kg,
                   arrival_date, source, fetched_at
            FROM market_rate_details
            {where_clause}
            ORDER BY id DESC
            LIMIT ?
        """
        params.append(limit)
        prices = query_all(sql, tuple(params))
        return jsonify({
            "success": True,
            "count": len(prices),
            "prices": prices
        })
    except Exception:
        logger.exception("Public market rate retrieval failed.")
        return error_response("Unable to retrieve market rates.", 500)


@app.route("/api/admin/market-price-status", methods=["GET"])
@admin_required
def market_price_status():
    try:
        with get_db() as connection:
            market_count = connection.execute(
                "SELECT COUNT(*) FROM market_rate_details"
            ).fetchone()[0]
            latest_sync = connection.execute(
                "SELECT * FROM market_rate_sync ORDER BY id DESC LIMIT 1"
            ).fetchone()
            latest_market_date = connection.execute(
                "SELECT MAX(arrival_date) FROM market_rate_details"
            ).fetchone()[0]
            latest_fetch = connection.execute(
                "SELECT MAX(fetched_at) FROM market_rate_details"
            ).fetchone()[0]
            recent_prices = [
                dict(row)
                for row in connection.execute(
                    "SELECT * FROM market_rate_details ORDER BY id DESC LIMIT 50"
                ).fetchall()
            ]

        return jsonify({
            "success": True,
            "database": "connected",
            "market_records": market_count,
            "latest_market_date": latest_market_date,
            "latest_fetch": latest_fetch,
            "latest_sync": dict(latest_sync) if latest_sync else None,
            "prices": recent_prices
        })
    except Exception:
        logger.exception("Market price status failed.")
        return error_response("Unable to retrieve market price status.", 500)


@app.route("/api/admin/market-prices", methods=["GET"])
@admin_required
def admin_get_market_prices():
    try:
        prices = query_all("SELECT * FROM market_rate_details ORDER BY id DESC LIMIT 200")
        return jsonify({"success": True, "count": len(prices), "prices": prices})
    except Exception:
        logger.exception("Market price retrieval failed.")
        return error_response("Unable to retrieve market prices.", 500)


@app.route("/api/admin/market-sync", methods=["POST"])
@admin_required
def admin_market_sync():
    service = get_market_service()
    if service is None:
        return error_response("Market API service is unavailable.", 503)

    sync_function = getattr(service, "synchronize_market_prices", None)
    if not callable(sync_function):
        return error_response(
            "synchronize_market_prices() was not found in services.market_api_service.",
            503
        )

    try:
        result = sync_function()
        return jsonify({"success": True, "message": "Market synchronization completed.", "result": result})
    except Exception:
        logger.exception("Market synchronization failed.")
        return error_response("Market synchronization failed. Check server logs.", 500)


@app.route("/api/admin/market-sync-history", methods=["GET"])
@admin_required
def market_sync_history():
    try:
        history = query_all("SELECT * FROM market_rate_sync ORDER BY id DESC LIMIT 50")
        return jsonify({"success": True, "history": history})
    except Exception:
        logger.exception("Market sync history failed.")
        return error_response("Unable to retrieve synchronization history.", 500)


@app.route("/api/demand/search", methods=["POST"])
def track_product_search():
    data = read_request_data()
    term = str(data.get("term", "")).strip()
    region = str(data.get("region", "")).strip()
    if not term:
        return error_response("Search term is required.")

    execute_sql(
        "INSERT INTO events (event_type, region, term, action, created_at) VALUES (?, ?, ?, ?, ?)",
        ("search", region, term, "product_search", datetime.now().isoformat())
    )
    return success_response("Search activity recorded.")


@app.route("/api/demand/cart", methods=["POST"])
@login_required
def track_cart_activity():
    user = current_user()
    data = read_request_data()
    try:
        product_id = int(data.get("product_id"))
    except (TypeError, ValueError):
        return error_response("Invalid product ID.")

    execute_sql(
        "INSERT INTO events (event_type, region, product_id, action, created_at) VALUES (?, ?, ?, ?, ?)",
        ("cart", user.get("region"), product_id, "cart_activity", datetime.now().isoformat())
    )
    return success_response("Cart activity recorded.")


@app.route("/api/admin/demand", methods=["GET"])
@admin_required
def admin_demand_analytics():
    try:
        demand = query_all("""
            SELECT term, region, COUNT(*) AS search_count
            FROM events WHERE event_type = 'search'
            GROUP BY term, region ORDER BY search_count DESC LIMIT 100
        """)
        cart_activity = query_all("""
            SELECT p.name AS product_name, COUNT(*) AS cart_count
            FROM events e LEFT JOIN products p ON p.id = e.product_id
            WHERE e.event_type = 'cart'
            GROUP BY e.product_id ORDER BY cart_count DESC LIMIT 100
        """)
        return jsonify({"success": True, "search_demand": demand, "cart_demand": cart_activity})
    except Exception:
        logger.exception("Demand analytics failed.")
        return error_response("Unable to retrieve demand analytics.", 500)


@app.route("/api/admin/stats", methods=["GET"])
@admin_required
def admin_stats():
    try:
        stats = {
            "customers": query_one("SELECT COUNT(*) AS total FROM users WHERE role = 'customer'")["total"],
            "farmers": query_one("SELECT COUNT(*) AS total FROM users WHERE role = 'farmer'")["total"],
            "products": query_one("SELECT COUNT(*) AS total FROM products")["total"],
            "orders": query_one("SELECT COUNT(*) AS total FROM orders")["total"],
            "warehouses": query_one("SELECT COUNT(*) AS total FROM warehouses")["total"],
            "market_prices": query_one("SELECT COUNT(*) AS total FROM market_rate_details")["total"]
        }
        return jsonify({"success": True, "stats": stats})
    except Exception:
        logger.exception("Admin statistics failed.")
        return error_response("Unable to retrieve dashboard statistics.", 500)


# ==================================================
# PASSWORD RESET & HEALTH CHECK
# ==================================================

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "GET":
        return render_template("forgot_password.html")

    email = request.form.get("email", "").strip().lower()
    user = query_one("SELECT id, name, email FROM users WHERE email = ?", (email,))

    if user:
        token = secrets.token_urlsafe(32)
        expires = (datetime.now() + timedelta(minutes=30)).isoformat()
        execute_sql(
            "INSERT INTO password_reset_tokens (user_id, token, expires_at, used) VALUES (?, ?, ?, 0)",
            (user["id"], token, expires)
        )
        reset_url = url_for("reset_password", token=token, _external=True)
        send_email(
            user["email"],
            "FreshTrack Password Reset",
            (
                f"Hello {user['name']},\n\n"
                "Use the following link to reset your password:\n"
                f"{reset_url}\n\n"
                "This link expires in 30 minutes. "
                "If you did not request this, ignore this email."
            )
        )

    flash("If the account exists, password reset instructions will be sent.", "success")
    return redirect(url_for("forgot_password"))


@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    reset_record = query_one(
        "SELECT * FROM password_reset_tokens WHERE token = ? AND used = 0",
        (token,)
    )
    if not reset_record:
        return "Invalid or expired reset link.", 400

    try:
        expires_at = datetime.fromisoformat(reset_record["expires_at"])
    except (TypeError, ValueError):
        return "Invalid reset link.", 400

    if datetime.now() > expires_at:
        return "This password reset link has expired.", 400

    if request.method == "GET":
        return render_template("reset_password.html", token=token)

    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    if len(password) < 8:
        flash("Password must contain at least 8 characters.", "error")
        return redirect(url_for("reset_password", token=token))
    if password != confirm_password:
        flash("Passwords do not match.", "error")
        return redirect(url_for("reset_password", token=token))

    with get_db() as connection:
        connection.execute(
            "UPDATE users SET password = ? WHERE id = ?",
            (generate_password_hash(password), reset_record["user_id"])
        )
        connection.execute(
            "UPDATE password_reset_tokens SET used = 1 WHERE id = ?",
            (reset_record["id"],)
        )
        connection.commit()

    flash("Password changed successfully. Please log in.", "success")
    return redirect(url_for("login"))


@app.route("/health", methods=["GET"])
@app.route("/api/health", methods=["GET"])
def health():
    try:
        with get_db() as connection:
            connection.execute("SELECT 1")

        return jsonify({
            "success": True,
            "application": "FreshTrack",
            "database": "connected",
            "time": datetime.now().isoformat()
        })
    except Exception:
        logger.exception("Health check failed.")
        return jsonify({
            "success": False,
            "application": "FreshTrack",
            "database": "disconnected"
        }), 503



def seed_sample_data():
    """
    Insert sample products only when the products table is empty.
    Never modifies or deletes existing products.
    """

    sample_products = [
        # FRUITS
        ("Apple", "fruits", "kg", 150.0,
         "https://images.unsplash.com/photo-1560806887-1e4cd0b6cbd6?w=600",
         "Fresh apples"),

        ("Banana", "fruits", "dozen", 60.0,
         "https://images.unsplash.com/photo-1571771894821-ce9b6c11b08e?w=600",
         "Fresh bananas"),

        ("Mango", "fruits", "kg", 100.0,
         "https://images.unsplash.com/photo-1553279768-865429fa0078?w=600",
         "Fresh mangoes"),

        ("Orange", "fruits", "kg", 80.0,
         "https://images.unsplash.com/photo-1547514701-42782101795e?w=600",
         "Fresh oranges"),

        # VEGETABLES
        ("Tomato", "vegetables", "kg", 40.0,
         "https://images.unsplash.com/photo-1592924357228-91a4daadcfea?w=600",
         "Fresh tomatoes"),

        ("Potato", "vegetables", "kg", 35.0,
         "https://images.unsplash.com/photo-1518977676601-b53f82aba655?w=600",
         "Fresh potatoes"),

        ("Onion", "vegetables", "kg", 45.0,
         "https://images.unsplash.com/photo-1508747703725-719777637510?w=600",
         "Fresh onions"),

        ("Carrot", "vegetables", "kg", 50.0,
         "https://images.unsplash.com/photo-1445282768818-728615cc910a?w=600",
         "Fresh carrots"),

        # LEAFY GREENS
        ("Spinach", "leafy", "bunch", 20.0,
         "https://images.unsplash.com/photo-1576045057995-568f588f82fb?w=600",
         "Fresh spinach"),

        ("Coriander", "leafy", "bunch", 15.0,
         "https://images.unsplash.com/photo-1588879460618-9240e6d7e6b4?w=600",
         "Fresh coriander leaves"),

        ("Mint", "leafy", "bunch", 15.0,
         "https://images.unsplash.com/photo-1628557044797-f21a177c37ec?w=600",
         "Fresh mint leaves"),
    ]

    with get_db() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM products"
        ).fetchone()[0]

        if count > 0:
            logger.info(
                "Sample seeding skipped. Products already exist: %s",
                count
            )
            return

        now = datetime.now().isoformat()

        connection.executemany(
            """
            INSERT INTO products
            (name, category, unit, price, image, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (*product, now)
                for product in sample_products
            ]
        )

        connection.commit()

        logger.info(
            "Successfully seeded %s sample products.",
            len(sample_products)
        )



# ==================================================
# INITIALIZE & RUN
# ==================================================


def initialize_app():
    logger.info("Starting FreshTrack.")

    initialize_database(run_integrity_check=True)

    initialize_product_features(run_integrity_check=False)

    # Automatically insert sample products if the table is empty.
    seed_sample_data()

    logger.info("FreshTrack initialization completed.")


def ensure_database_ready():
    try:
        initialize_app()
    except FileNotFoundError:
        logger.warning(
            "Database not found; creating initial SQLite schema at %s",
            DATABASE_PATH,
        )
        DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
        initialize_database(run_integrity_check=False)
        initialize_product_features(run_integrity_check=False)
        seed_sample_data()


ensure_database_ready()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug_mode = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    if socketio:
        socketio.run(
            app,
            host="127.0.0.1",
            port=port,
            debug=debug_mode,
            use_reloader=False,
        )
    else:
        app.run(
            host="127.0.0.1",
            port=port,
            debug=debug_mode,
        )