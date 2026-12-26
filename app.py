
import os
import sqlite3
import logging
import secrets
import hashlib
import time
import requests


from pathlib import Path
from datetime import datetime, timedelta
from functools import wraps
from contextlib import contextmanager


from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    jsonify,
    send_from_directory
)

from dotenv import load_dotenv
from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from werkzeug.utils import secure_filename

# ==================================================
# CONFIGURATION
# ==================================================



# ==================================================
# CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Database configuration
DATABASE_PATH = Path(
    os.getenv("DATABASE_PATH", "Traceroot.db")
)

if not DATABASE_PATH.is_absolute():
    DATABASE_PATH = BASE_DIR / DATABASE_PATH

DATABASE_PATH = DATABASE_PATH.resolve()

# Create database directory if missing
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("Traceroot")

logger.info("Traceroot database location: %s", DATABASE_PATH)


SECRET_KEY = (
    os.getenv("SECRET_KEY")
    or os.getenv("FLASK_SECRET_KEY")
)

if not SECRET_KEY:
    raise RuntimeError(
        "SECRET_KEY is missing. Configure it in Render environment variables."
    )

app = Flask(__name__)

# Maximum upload size: 5 MB
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.secret_key = SECRET_KEY

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.getenv("COOKIE_SECURE", "false").lower() == "true"
)

UPLOAD_FOLDER = Path(
    os.getenv(
        "UPLOAD_FOLDER",
        str(BASE_DIR / "static" / "uploads" / "products")
    )
)

UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)

ALLOWED_IMAGE_EXTENSIONS = {
    "png", "jpg", "jpeg", "webp"
}
# ==================================================
# EMAIL OTP CONFIGURATION
# ==================================================

OTP_TTL_SECONDS = 300
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN = 30
OTP_LENGTH = 6
# ==================================================
# OPTIONAL SOCKET.IO
# ==================================================
# ==================================================
# FLASK SOCKET.IO CONFIGURATION
# Threading mode (without Eventlet)
# ==================================================

try:
    from flask_socketio import SocketIO

    socketio = SocketIO(
        app,
        async_mode="threading",
        cors_allowed_origins="*"
    )

    logger.info("Flask-SocketIO initialized using threading mode.")

except ImportError:
    socketio = None
    logger.warning("Flask-SocketIO is not installed.")
# DATABASE HELPERS
# ==================================================
@contextmanager
def get_db():
    """Create, manage and always close SQLite database connections."""

    connection = sqlite3.connect(
        str(DATABASE_PATH),
        timeout=30
    )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
# ADD THIS FUNCTION BELOW get_db()
def ensure_market_rate_table(connection):
    """Create the market-rate table if it is missing."""
    connection.execute("""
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
        )
    """)


# ==================================================
# DATABASE INTEGRITY CHECK
# ==================================================

def check_database():
    """
    Validate an existing SQLite database.
    This function does not create or initialize databases.
    """

    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DATABASE_PATH}. "
            "Database initialization must happen first."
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
            details = "; ".join(messages[:20])

            raise sqlite3.DatabaseError(
                f"SQLite integrity check failed: {details}"
            )

        logger.info(
            "Database integrity check passed: %s",
            DATABASE_PATH
        )

        return True

    except sqlite3.DatabaseError as exc:
        logger.exception(
            "Database integrity validation failed."
        )

        raise sqlite3.DatabaseError(
            f"Traceroot cannot safely use database "
            f"'{DATABASE_PATH}'. SQLite reported: {exc}"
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


  

# ==================================================
# DATABASE INITIALIZATION
# ==================================================

def initialize_database(run_integrity_check=True):
    """
    Initialize Traceroot SQLite database.
    Create missing tables and preserve existing records.
    """

    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    db_exists = DATABASE_PATH.exists()

    # Never overwrite an empty or damaged database automatically.
    if db_exists and DATABASE_PATH.stat().st_size == 0:
        raise sqlite3.DatabaseError(
            f"Database file is empty: {DATABASE_PATH}"
        )

    # Validate an existing database before modifying its schema.
    if db_exists and run_integrity_check:
        check_database()

    if not db_exists:
        logger.warning(
            "Database not found. Creating Traceroot database: %s",
            DATABASE_PATH
        )

    connection = sqlite3.connect(
        str(DATABASE_PATH),
        timeout=30
    )

    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA foreign_keys = ON")

        # --------------------------------------------------
        # CREATE TABLES
        # --------------------------------------------------

        connection.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT,
                password TEXT NOT NULL,
                role TEXT DEFAULT 'customer',
                user_code TEXT,
                region TEXT,
                state TEXT,
                district TEXT,
                mandal TEXT,
                village TEXT,
                pincode TEXT,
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
                farmer_id INTEGER,
                rating REAL DEFAULT 0,
                rating_count INTEGER DEFAULT 0,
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

            CREATE TABLE IF NOT EXISTS cart (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                buyer_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity REAL NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(buyer_id, product_id)
            );
        """)

        # --------------------------------------------------
        # DATABASE MIGRATIONS
        # --------------------------------------------------

        migrations = {
            "users": {
                "phone": "TEXT",
                "role": "TEXT DEFAULT 'customer'",
                "user_code": "TEXT",
                "region": "TEXT",
                "state": "TEXT",
                "district": "TEXT",
                "mandal": "TEXT",
                "village": "TEXT",
                "pincode": "TEXT",
                "created_at": "TEXT"
            },

            "products": {
                "category": "TEXT",
                "unit": "TEXT DEFAULT 'kg'",
                "price": "REAL DEFAULT 0",
                "image": "TEXT",
                "description": "TEXT",
                "farmer_id": "INTEGER",
                "rating": "REAL DEFAULT 0",
                "rating_count": "INTEGER DEFAULT 0",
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
            },

            "password_reset_tokens": {
                "user_id": "INTEGER",
                "token": "TEXT",
                "expires_at": "TEXT",
                "used": "INTEGER DEFAULT 0"
            }
        }

        for table, columns in migrations.items():

            existing_columns = {
                row["name"]
                for row in connection.execute(
                    f'PRAGMA table_info("{table}")'
                ).fetchall()
            }

            for column, definition in columns.items():

                if column not in existing_columns:
                    connection.execute(
                        f'ALTER TABLE "{table}" '
                        f'ADD COLUMN "{column}" {definition}'
                    )

                    logger.info(
                        "Added database column: %s.%s",
                        table,
                        column
                    )

        # --------------------------------------------------
        # DATABASE INDEXES
        # --------------------------------------------------

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_orders_user
            ON orders(user_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_inventory_product
            ON inventory(product_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_market_product
            ON market_rate_details(product_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_products_farmer
            ON products(farmer_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_cart_buyer
            ON cart(buyer_id)
        """)

        connection.commit()

    except Exception:
        connection.rollback()
        logger.exception("Traceroot database initialization failed.")
        raise

    finally:
        connection.close()

    # --------------------------------------------------
    # VERIFY DATABASE AFTER INITIALIZATION
    # --------------------------------------------------

    check_database()

    # Create default administrator if configured.
    create_default_admin()

    logger.info(
        "Traceroot database initialization completed: %s",
        DATABASE_PATH
    )


def initialize_product_features(run_integrity_check=False):
    """
    Initialize product, farmer address and buyer cart features.
    Existing records are preserved.
    """

    # Run database integrity check only when requested.
    if run_integrity_check:
        check_database()

    try:
        # Open database connection using the context manager.
        with get_db() as connection:

            # ==========================================
            # 1. PRODUCT TABLE COLUMNS
            # ==========================================

            ensure_column(
                connection,
                "products",
                "farmer_id",
                "INTEGER"
            )

            ensure_column(
                connection,
                "products",
                "rating",
                "REAL DEFAULT 0"
            )

            ensure_column(
                connection,
                "products",
                "rating_count",
                "INTEGER DEFAULT 0"
            )

            # ==========================================
            # 2. FARMER ADDRESS COLUMNS
            # ==========================================

            ensure_column(
                connection,
                "users",
                "state",
                "TEXT"
            )

            ensure_column(
                connection,
                "users",
                "district",
                "TEXT"
            )

            ensure_column(
                connection,
                "users",
                "mandal",
                "TEXT"
            )

            ensure_column(
                connection,
                "users",
                "village",
                "TEXT"
            )

            ensure_column(
                connection,
                "users",
                "pincode",
                "TEXT"
            )

            # ==========================================
            # 3. BUYER CART TABLE
            # ==========================================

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

            # ==========================================
            # 4. DATABASE INDEXES
            # ==========================================

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_products_farmer
                ON products(farmer_id)
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_cart_buyer
                ON cart(buyer_id)
            """)

        # ==========================================
        # 5. SUCCESS MESSAGE
        # ==========================================

        logger.info(
            "Product and cart database updates completed."
        )

    except Exception:

        # get_db() automatically rolls back and closes
        # the connection if an exception occurs.
        logger.exception(
            "Product feature initialization failed."
        )

        raise

# ==================================================
# SAMPLE PRODUCT CATALOGUE (DEMO DATA)
# ==================================================




def seed_sample_products():
    """
    Insert demo products with individual online images,
    illustrative stock and sample market rates.

    These are demo prices, not live market prices.
    Existing farmer products are never modified.

    Set TRACEROOT_SEED_DEMO_PRODUCTS=false to disable.
    """

    # Support the corrected environment variable and the old spelling.
    seed_setting = os.getenv(
        "TRACEROOT_SEED_DEMO_PRODUCTS",
        os.getenv("Traceroot_SEED_DEMO_PRODUCTS", "true")
    )

    disabled_values = ("0", "false", "no", "off")

    if seed_setting.strip().lower() in disabled_values:
        logger.info("Demo product seeding disabled.")
        return

    # Individual online image URL for every demo product.
    product_images = {
        "Tomato": "https://images.unsplash.com/photo-1546094096-0df4bcaaa337?w=500",
        "Onion": "https://images.unsplash.com/photo-1508747703725-719777637510?w=500",
        "Potato": "https://images.unsplash.com/photo-1518977676601-b53f82aba655?w=500",
        "Carrot": "https://images.unsplash.com/photo-1445282768818-728615cc910a?w=500",
        "Green Chilli": "https://images.unsplash.com/photo-1588252303782-cb80119abd6d?w=500",
        "Banana": "https://images.unsplash.com/photo-1571771894821-ce9b6c11b08e?w=500",
        "Apple": "https://images.unsplash.com/photo-1560806887-1e4cd0b6cbd6?w=500",
        "Mango": "https://images.unsplash.com/photo-1553279768-865429fa0078?w=500",
        "Spinach": "https://images.unsplash.com/photo-1576045057995-568f588f82fb?w=500",
        "Coriander": "https://images.unsplash.com/photo-1601493700631-2b16ec4b4716?w=500",
        "Cabbage": "https://images.unsplash.com/photo-1594282486552-05b4d80fbb9f?w=500",
        "Cauliflower": "https://images.unsplash.com/photo-1568584711271-6c929fb49b60?w=500",
        "Papaya": "https://images.unsplash.com/photo-1517282009859-f000ec3b26fe?w=500",
        "Grapes": "https://images.unsplash.com/photo-1537640538966-79f369143f8f?w=500",
    }

    # name, category, unit, retail price, description,
    # rating, rating count, stock, demo mandi rate per kg
    sample_products = [
        ("Tomato", "Vegetables", "kg", 30.00, "Fresh tomatoes.", 4.5, 12, 120, 24.00),
        ("Onion", "Vegetables", "kg", 35.00, "Fresh onions.", 4.3, 9, 150, 29.00),
        ("Potato", "Vegetables", "kg", 28.00, "Fresh potatoes.", 4.4, 10, 180, 22.00),
        ("Carrot", "Vegetables", "kg", 45.00, "Fresh carrots.", 4.2, 7, 80, 38.00),
        ("Green Chilli", "Vegetables", "kg", 55.00, "Fresh green chillies.", 4.1, 6, 45, 48.00),
        ("Banana", "Fruits", "dozen", 50.00, "Fresh bananas.", 4.6, 15, 100, None),
        ("Apple", "Fruits", "kg", 160.00, "Fresh apples.", 4.5, 18, 60, 135.00),
        ("Mango", "Fruits", "kg", 90.00, "Seasonal mangoes.", 4.7, 8, 70, 76.00),
        ("Spinach", "Leafy Greens", "bunch", 20.00, "Fresh spinach.", 4.0, 5, 50, None),
        ("Coriander", "Leafy Greens", "bunch", 15.00, "Fresh coriander.", 4.2, 4, 55, None),
        ("Cabbage", "Vegetables", "kg", 32.00, "Fresh cabbage.", 4.3, 7, 75, 26.00),
        ("Cauliflower", "Vegetables", "kg", 40.00, "Fresh cauliflower.", 4.2, 6, 65, 34.00),
        ("Papaya", "Fruits", "kg", 45.00, "Fresh papaya.", 4.1, 5, 55, 37.00),
        ("Grapes", "Fruits", "kg", 85.00, "Fresh grapes.", 4.4, 9, 40, 72.00),
    ]

    now = datetime.now().isoformat(timespec="seconds")
    today = datetime.now().date().isoformat()

    inserted = 0
    images_updated = 0
    rates_inserted = 0
    inventory_inserted = 0

    try:
        # get_db() automatically commits, rolls back and closes.
        with get_db() as connection:

            # Find or create demo warehouse.
            warehouse = connection.execute(
                """
                SELECT id
                FROM warehouses
                WHERE name = ?
                LIMIT 1
                """,
                ("Traceroot Demo Warehouse",)
            ).fetchone()

            if warehouse:
                warehouse_id = warehouse["id"]

            else:
                cursor = connection.execute(
                    """
                    INSERT INTO warehouses (name, location, created_at)
                    VALUES (?, ?, ?)
                    """,
                    (
                        "Traceroot Demo Warehouse",
                        "Hyderabad, Telangana, India",
                        now
                    )
                )

                warehouse_id = cursor.lastrowid

            # Process all demo products.
            for (
                name, category, unit, retail_price, description,
                rating, rating_count, stock, demo_market_rate
            ) in sample_products:

                image_url = product_images.get(name)

                # Find existing demo product only.
                # Farmer products are not modified.
                existing = connection.execute(
                    """
                    SELECT id, image
                    FROM products
                    WHERE LOWER(TRIM(name)) = LOWER(TRIM(?))
                      AND farmer_id IS NULL
                    LIMIT 1
                    """,
                    (name,)
                ).fetchone()

                if existing:

                    product_id = existing["id"]

                    # Update the existing demo product unit.
                    connection.execute(
                        """
                        UPDATE products
                        SET unit = ?
                        WHERE id = ?
                          AND farmer_id IS NULL
                        """,
                        (unit, product_id)
                    )

                    # Update missing or previous Unsplash demo images.
                    current_image = existing["image"] or ""

                    if (
                        not current_image
                        or (
                            "images.unsplash.com" in current_image
                            and current_image != image_url
                        )
                    ):
                        connection.execute(
                            """
                            UPDATE products
                            SET image = ?
                            WHERE id = ?
                              AND farmer_id IS NULL
                            """,
                            (image_url, product_id)
                        )

                        images_updated += 1

                else:

                    # Insert new demo product.
                    cursor = connection.execute(
                        """
                        INSERT INTO products
                        (
                            name, category, unit, price, image,
                            description, rating, rating_count, created_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            name,
                            category,
                            unit,
                            retail_price,
                            image_url,
                            description,
                            rating,
                            rating_count,
                            now
                        )
                    )

                    product_id = cursor.lastrowid
                    inserted += 1

                # Add inventory only if this warehouse has no record.
                stock_exists = connection.execute(
                    """
                    SELECT id
                    FROM inventory
                    WHERE warehouse_id = ?
                      AND product_id = ?
                    LIMIT 1
                    """,
                    (warehouse_id, product_id)
                ).fetchone()

                if not stock_exists:

                    connection.execute(
                        """
                        INSERT INTO inventory
                        (
                            warehouse_id,
                            product_id,
                            quantity,
                            reserved_quantity,
                            updated_at
                        )
                        VALUES (?, ?, ?, 0, ?)
                        """,
                        (
                            warehouse_id,
                            product_id,
                            stock,
                            now
                        )
                    )

                    inventory_inserted += 1

                # Insert illustrative market rates only for kg products.
                if unit == "kg" and demo_market_rate is not None:

                    rate_exists = connection.execute(
                        """
                        SELECT id
                        FROM market_rate_details
                        WHERE product_id = ?
                        LIMIT 1
                        """,
                        (product_id,)
                    ).fetchone()

                    if not rate_exists:

                        rate_per_kg = float(demo_market_rate)

                        connection.execute(
                            """
                            INSERT INTO market_rate_details
                            (
                                product_id,
                                commodity,
                                state,
                                district,
                                market,
                                min_price,
                                max_price,
                                modal_price,
                                price_per_kg,
                                arrival_date,
                                source,
                                fetched_at
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                product_id,
                                name,
                                "Telangana",
                                "Hyderabad",
                                "Traceroot Demo Market",
                                round(rate_per_kg * 95, 2),
                                round(rate_per_kg * 105, 2),
                                round(rate_per_kg * 100, 2),
                                rate_per_kg,
                                today,
                                "Traceroot Demo Seed (illustrative)",
                                now
                            )
                        )

                        rates_inserted += 1

        # The database transaction has completed successfully here.
        logger.info(
            "Demo seeding completed: %s products inserted, "
            "%s images updated, %s inventory records inserted, "
            "%s illustrative market rates inserted.",
            inserted,
            images_updated,
            inventory_inserted,
            rates_inserted
        )

    except Exception:
        logger.exception("Demo product seeding failed.")
        raise


# ==================================================
# DEFAULT ADMIN ACCOUNT
# ==================================================

def create_default_admin():
    """
    Create the default administrator account if it does not exist.
    Existing administrator accounts are never overwritten.
    """

    admin_email = os.getenv(
        "ADMIN_EMAIL",
        "admin@Traceroot.com"
    ).strip().lower()

    admin_password = os.getenv("ADMIN_PASSWORD")

    # Validate configuration
    if not admin_email or "@" not in admin_email:
        logger.error("Invalid ADMIN_EMAIL configuration.")
        return

    if not admin_password:
        logger.warning(
            "ADMIN_PASSWORD is not configured. "
            "Default admin account was not created."
        )
        return

    try:
        # Check existing administrator
        existing = query_one(
            "SELECT id, role FROM users WHERE email = ?",
            (admin_email,)
        )

        if existing:
            logger.info(
                "Admin email already exists. No account changes made."
            )
            return

        # Create administrator with hashed password
        execute_sql(
            """
            INSERT INTO users
            (name, email, password, role, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                "Traceroot Administrator",
                admin_email,
                generate_password_hash(admin_password),
                "admin",
                datetime.now().isoformat()
            )
        )

        logger.info("Default admin account created successfully.")

    except sqlite3.Error:
        logger.exception("Failed to create default admin account.")
        raise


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
#  

# ==================================================
# EMAIL SERVICE - BREVO API
# ==================================================

def send_email(to_email, subject, body):
    """Send transactional emails through the Brevo API."""

    api_key = (os.getenv("BREVO_API_KEY") or "").strip()
    sender_email = (os.getenv("BREVO_SENDER_EMAIL") or "").strip()
    sender_name = (
        os.getenv("BREVO_SENDER_NAME") or "Traceroot"
    ).strip()

    # 1. Validate configuration
    if not api_key:
        logger.error("BREVO_API_KEY is missing.")
        return False

    if not sender_email or "@" not in sender_email:
        logger.error("BREVO_SENDER_EMAIL is missing or invalid.")
        return False

    if not to_email or "@" not in to_email:
        logger.error("Recipient email is invalid.")
        return False

    # 2. Brevo API endpoint
    url = "https://api.brevo.com/v3/smtp/email"

    # 3. API headers
    headers = {
        "accept": "application/json",
        "api-key": api_key,
        "content-type": "application/json"
    }

    # 4. Email payload
    payload = {
        "sender": {
            "name": sender_name,
            "email": sender_email
        },
        "to": [
            {"email": to_email.strip()}
        ],
        "subject": subject,
        "textContent": body
    }

    # 5. Send email
    try:
        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=20
        )

        logger.info(
            "Brevo API HTTP status: %s",
            response.status_code
        )

        # 6. Successful response
        if response.status_code in (200, 201, 202):
            logger.info("Brevo accepted the email request.")
            return True

        # 7. Failed response
        logger.error(
            "BREVO EMAIL FAILURE | Status: %s | Response: %s",
            response.status_code,
            response.text[:1000]
        )

        return False

    # 8. Handle timeout
    except requests.Timeout:
        logger.error("Brevo API request timed out.")
        return False

    # 9. Handle connection errors
    except requests.RequestException:
        logger.exception("Brevo API connection failed.")
        return False

    # 10. Handle unexpected errors
    except Exception:
        logger.exception("Unexpected email service error.")
        return False

# ==================================================
# AUTH & DASHBOARD ROUTES
# ==================================================


# ==================================================
# HOME PAGE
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

    rate_map = {
        item["product_id"]: item
        for item in latest_rates
    }

    return render_template(
        "index.html",
        market_rates=rate_map
    )


# ==================================================
# CROPS MARKET RATES PAGE
# ==================================================

@app.route("/crops", methods=["GET"])
def crops_page():
    return render_template("crops.html")


# ==================================================
# CUSTOMER REGISTRATION
# ==================================================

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

    if not name or not email or not password:
        if request.is_json:
            return error_response("Please complete all required fields.")
        flash("Please complete all required fields.", "error")
        return redirect(url_for("register"))

    if len(password) < 8:
        if request.is_json:
            return error_response(
                "Password must contain at least 8 characters."
            )
        flash("Password must contain at least 8 characters.", "error")
        return redirect(url_for("register"))

    # Check email verification
    if session.get("email_verified") != email:
        if request.is_json:
            return error_response(
                "Please verify your email address first.", 400
            )
        flash("Please verify your email address first.", "error")
        return redirect(url_for("register"))

    # Check existing account
    if query_one("SELECT id FROM users WHERE email = ?", (email,)):
        if request.is_json:
            return error_response(
                "An account with this email already exists.", 409
            )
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

        send_email(
            email,
            "Welcome to Traceroot",
            f"Hello {name},\n\nYour Traceroot account has been created."
        )

        session.pop("email_verified", None)
        session.pop("pending_email_otp", None)
        session.pop("otp_last_sent_at", None)
        session.pop("otp_last_sent_email", None)

        if request.is_json:
            return success_response(
                "Registration successful.",
                status=201
            )

        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))

    except sqlite3.IntegrityError:
        if request.is_json:
            return error_response(
                "This email is already registered.", 409
            )

        flash("This email is already registered.", "error")
        return redirect(url_for("register"))

    except Exception:
        logger.exception("Customer registration failed.")

        if request.is_json:
            return error_response(
                "Registration failed. Please try again.", 500
            )

        flash("Registration failed. Please try again.", "error")
        return redirect(url_for("register"))

@app.route("/farmer/register", methods=["GET", "POST"])
def farmer_register():

    if request.method == "GET":
        return render_template("farmer_register.html")

    # Get form values
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    password = request.form.get("password", "")

    state = request.form.get("state", "").strip()
    district = request.form.get("district", "").strip()
    mandal = request.form.get("mandal", "").strip()
    village = request.form.get("village", "").strip()
    pincode = request.form.get("pincode", "").strip()

    # Validate required fields
    if not all([
        name, email, phone, password,
        state, district, mandal, village, pincode
    ]):
        flash("Please complete all required fields.", "error")
        return redirect(url_for("farmer_register"))

    # Validate email
    if "@" not in email or "." not in email.split("@")[-1]:
        flash("Please enter a valid email address.", "error")
        return redirect(url_for("farmer_register"))

    # Validate phone
    if not phone.isdigit() or len(phone) != 10:
        flash("Enter a valid 10-digit mobile number.", "error")
        return redirect(url_for("farmer_register"))

    # Validate PIN code
    if not pincode.isdigit() or len(pincode) != 6:
        flash("Enter a valid 6-digit PIN code.", "error")
        return redirect(url_for("farmer_register"))

    # Validate password
    if len(password) < 8:
        flash("Password must contain at least 8 characters.", "error")
        return redirect(url_for("farmer_register"))

    # Check email OTP verification
    if session.get("email_verified") != email:
        flash("Please verify your email using OTP.", "error")
        return redirect(url_for("farmer_register"))

    # Check duplicate email
    if query_one(
        "SELECT id FROM users WHERE email = ?",
        (email,)
    ):
        flash("This email is already registered. Please log in.", "error")
        return redirect(url_for("login"))

    try:
        password_hash = generate_password_hash(password)

        execute_sql(
            """
            INSERT INTO users (
                name,
                email,
                phone,
                password,
                role,
                region,
                state,
                district,
                mandal,
                village,
                pincode,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                email,
                phone,
                password_hash,
                "farmer",
                district,
                state,
                district,
                mandal,
                village,
                pincode,
                datetime.now().isoformat()
            )
        )

          # Clear OTP verification session after successful registration
        session.pop("email_verified", None)
        session.pop("pending_email_otp", None)
        session.pop("otp_last_sent_email", None)
        session.pop("otp_last_sent_at", None)
        try:
            send_email(
                email,
                "FreshTrack Farmer Registration",
                (
                    f"Hello {name},\n\n"
                    "Your FreshTrack farmer account has been "
                    "created successfully.\n\n"
                    "You can now log in and upload fruits "
                    "and vegetables.\n\n"
                    "Thank you,\nFreshTrack Team"
                )
            )
        except Exception:
            logger.exception("Farmer welcome email failed.")

        flash(
            "Farmer registration successful. Please log in.",
            "success"
        )

        return redirect(url_for("login"))

    except sqlite3.IntegrityError:
        flash("This email is already registered.", "error")
        return redirect(url_for("login"))

    except Exception:
        logger.exception("Farmer registration failed.")
        flash("Registration failed. Please try again.", "error")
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
# GMAIL EMAIL OTP ROUTES
# ==================================================



@app.post("/send-otp")
def send_otp():
    try:
        data = read_request_data()
        email = str(data.get("email", "")).strip().lower()

        if not email or "@" not in email or len(email) > 254:
            return jsonify({
                "success": False,
                "message": "Enter a valid email address."
            }), 400

        previous_email = session.get("otp_last_sent_email")
        previous_time = float(session.get("otp_last_sent_at", 0) or 0)

        remaining = OTP_RESEND_COOLDOWN - (
            time.time() - previous_time
        )

        if previous_email == email and remaining > 0:
            return jsonify({
                "success": False,
                "message": f"Please wait {int(remaining) + 1} seconds."
            }), 429

        otp = f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"

        subject = "FreshTrack Email Verification Code"

        body = (
            f"Hello,\n\n"
            f"Your FreshTrack verification OTP is: {otp}\n\n"
            "This OTP expires in 5 minutes.\n"
            "Do not share this OTP with anyone.\n\n"
            "Regards,\nFreshTrack Team"
        )

        email_sent = send_email(email, subject, body)

        if not email_sent:
            return jsonify({
                "success": False,
                "message": "Could not send OTP email. Check Brevo configuration."
            }), 503

        session.pop("email_verified", None)

        session["pending_email_otp"] = {
            "email": email,
            "code_hash": hashlib.sha256(
                otp.encode("utf-8")
            ).hexdigest(),
            "expires_at": time.time() + OTP_TTL_SECONDS,
            "attempts": 0
        }

        session["otp_last_sent_email"] = email
        session["otp_last_sent_at"] = time.time()

        return jsonify({
            "success": True,
            "message": "OTP sent successfully."
        }), 200

    except Exception:
        logger.exception("SEND OTP ERROR")
        return jsonify({
            "success": False,
            "message": "Internal error while sending OTP."
        }), 500
 
@app.post("/verify-otp")
def verify_otp():
    try:
        # Read request data
        data = read_request_data()

        email = str(data.get("email", "")).strip().lower()
        code = str(data.get("otp", "")).strip()

        # Validate email and OTP
        if (
            not email
            or "@" not in email
            or len(email) > 254
            or not code.isdigit()
            or len(code) != OTP_LENGTH
        ):
            return jsonify({
                "success": False,
                "message": "Enter a valid email address and 6-digit OTP."
            }), 400

        # Get pending OTP from session
        record = session.get("pending_email_otp")

        if not record:
            return jsonify({
                "success": False,
                "message": "OTP not found. Please request a new OTP."
            }), 400

        # Check email match
        if record.get("email") != email:
            return jsonify({
                "success": False,
                "message": "Email does not match the OTP request."
            }), 400

        # Check expiry
        if time.time() > float(record.get("expires_at", 0)):
            session.pop("pending_email_otp", None)

            return jsonify({
                "success": False,
                "message": "OTP expired. Please request a new OTP."
            }), 400

        # Check maximum attempts
        attempts = int(record.get("attempts", 0))

        if attempts >= OTP_MAX_ATTEMPTS:
            session.pop("pending_email_otp", None)

            return jsonify({
                "success": False,
                "message": "Maximum OTP attempts reached. Request a new OTP."
            }), 429

        # Generate submitted OTP hash
        submitted_hash = hashlib.sha256(
            code.encode("utf-8")
        ).hexdigest()

        # Get stored OTP hash
        expected_hash = str(record.get("code_hash", ""))

        # Compare OTP hashes securely
        if not secrets.compare_digest(
            submitted_hash,
            expected_hash
        ):
            record["attempts"] = attempts + 1
            session["pending_email_otp"] = record

            remaining_attempts = (
                OTP_MAX_ATTEMPTS - record["attempts"]
            )

            return jsonify({
                "success": False,
                "message": (
                    f"Incorrect OTP. {remaining_attempts} "
                    "attempt(s) remaining."
                )
            }), 400

        # OTP verification successful
        session["email_verified"] = email

        # Remove used OTP
        session.pop("pending_email_otp", None)

        logger.info("Email OTP verified successfully.")

        return jsonify({
            "success": True,
            "message": "Email verified successfully.",
            "email": email
        }), 200

    except Exception:
        logger.exception("VERIFY OTP ERROR")

        return jsonify({
            "success": False,
            "message": "Internal error during OTP verification."
        }), 500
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
        raise ValueError(
            "Only PNG, JPG, JPEG and WEBP images are allowed."
        )

    original_name = secure_filename(file.filename)

    if not original_name or "." not in original_name:
        raise ValueError("Invalid image filename.")

    extension = original_name.rsplit(".", 1)[1].lower()

    filename = f"{secrets.token_hex(16)}.{extension}"

    file_path = UPLOAD_FOLDER / filename
    file.save(file_path)

    # Store only the generated filename in the database.
    return filename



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
        "rating": row.get("rating", 0),
        "rating_count": row.get("rating_count", 0),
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
            "Traceroot Order Confirmation",
            (
                f"Hello {user['name']},\n\n"
                "Your Traceroot order has been received.\n"
                f"Order IDs: {created_orders}\n"
                f"Delivery address: {delivery_location}\n\n"
                "Thank you for using Traceroot."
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
    """Return filtered market rates for TraceRoot crops page."""

    try:
        limit = request.args.get("limit", default=1000, type=int)
        limit = max(1, min(limit or 1000, 1000))

        crop = (
            request.args.get("crop", "")
            or request.args.get("commodity", "")
        ).strip().lower()

        state = request.args.get("state", "").strip().lower()
        district = request.args.get("district", "").strip().lower()

        crop_aliases = {
            "chili": ["chili", "chilli", "mirchi"],
            "chilli": ["chili", "chilli", "mirchi"],
            "mirchi": ["chili", "chilli", "mirchi"],
            "green chili": ["green chili", "green chilli"],
            "green chilli": ["green chili", "green chilli"],
            "cotton": ["cotton", "kapas"],
            "kapas": ["cotton", "kapas"],
            "rice": ["rice", "paddy", "dhan"],
            "paddy": ["rice", "paddy", "dhan"],
            "dhan": ["rice", "paddy", "dhan"]
        }

        conditions = []
        params = []

        # Crop filter
        if crop and crop != "all":

            aliases = crop_aliases.get(crop, [crop])

            crop_conditions = []

            for alias in aliases:
                crop_conditions.append(
                    "LOWER(COALESCE(commodity, '')) LIKE ?"
                )
                params.append(f"%{alias}%")

            conditions.append(
                "(" + " OR ".join(crop_conditions) + ")"
            )

        # State filter
        if state and state != "all":
            conditions.append(
                "LOWER(COALESCE(state, '')) LIKE ?"
            )
            params.append(f"%{state}%")

        # District filter
        if district and district != "all":
            conditions.append(
                "LOWER(COALESCE(district, '')) LIKE ?"
            )
            params.append(f"%{district}%")

        where_clause = (
            "WHERE " + " AND ".join(conditions)
            if conditions else ""
        )

        sql = f"""
            SELECT
                id,
                product_id,
                commodity,
                state,
                district,
                market,
                min_price,
                max_price,
                modal_price,
                price_per_kg,
                arrival_date,
                source,
                fetched_at
            FROM market_rate_details
            {where_clause}
            ORDER BY arrival_date DESC, id DESC
            LIMIT ?
        """

        params.append(limit)

        prices = query_all(sql, tuple(params))

        return jsonify({
            "success": True,
            "count": len(prices),
            "prices": prices
        }), 200

    except Exception:
        logger.exception("Public market rate retrieval failed.")

        return error_response(
            "Unable to retrieve market rates.",
            500
        )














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
            "Traceroot Password Reset",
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
            "application": "Traceroot",
            "database": "connected",
            "time": datetime.now().isoformat()
        })
    except Exception:
        logger.exception("Health check failed.")
        return jsonify({
            "success": False,
            "application": "Traceroot",
            "database": "disconnected"
        }), 503



# ==================================================
# INITIALIZE & RUN
# ==================================================



# Your next existing route/function starts here
# ==================================================
# APPLICATION INITIALIZATION
# ==================================================

def initialize_app():
    """
    Initialize Traceroot database and application features.
    Runs when the application module is loaded.
    """

    try:
        logger.info("Starting Traceroot application.")

        # Initialize database and migrations
        initialize_database(run_integrity_check=True)

        # Initialize product and cart features
        initialize_product_features(run_integrity_check=False)

        # Insert demo products if enabled
        seed_sample_products()

        logger.info(
            "Traceroot application initialization completed successfully."
        )

    except Exception:
        logger.exception(
            "Traceroot application initialization failed."
        )
        raise



# Initialize for Gunicorn and local execution
initialize_app()


# ==================================================
# PRODUCT IMAGE SERVING ROUTE
# ==================================================

@app.route("/product-images/<filename>")
def product_image(filename):
    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        filename
    )


# ==================================================
# APPLICATION ENTRY POINT
# ==================================================


# ==================================================
# APPLICATION ENTRY POINT
# ==================================================

if __name__ == "__main__":

    port = int(os.getenv("PORT", "5000"))

    debug_mode = (
        os.getenv("FLASK_DEBUG", "false").strip().lower() == "true"
    )

    logger.info("Starting Traceroot server on port %s", port)

    if socketio:
        socketio.run(
            app,
            host="0.0.0.0",
            port=port,
            debug=debug_mode,
            use_reloader=False
        )

    else:
        app.run(
            host="0.0.0.0",
            port=port,
            debug=debug_mode,
            use_reloader=False
        )
