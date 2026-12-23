 
import os
import re
import json
import sqlite3
import logging
import shutil
import subprocess

from pathlib import Path
from datetime import datetime, date, timezone
from urllib.parse import urlencode
from dotenv import load_dotenv


# =========================================================
# FRESHTRACK MARKET PRICE SERVICE - UPDATED VERSION
# Uses Windows curl.exe instead of Python requests
# Preserves existing SQLite database and records
# =========================================================

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATABASE_PATH = os.getenv("DATABASE_PATH", "freshtrack.db")
DB_PATH = Path(DATABASE_PATH)

if not DB_PATH.is_absolute():
    DB_PATH = BASE_DIR / DB_PATH

API_KEY = os.getenv("DATA_GOV_API_KEY", "").strip()

RESOURCE_ID = os.getenv(
    "DATA_GOV_RESOURCE_ID",
    "9ef84268-d588-465a-a308-a864a43d0070"
).strip()

API_BASE_URL = os.getenv(
    "DATA_GOV_API_URL",
    "https://api.data.gov.in/resource/"
).strip()

STATE = os.getenv("MARKET_PRICE_STATE", "Telangana").strip()

LIMIT = max(1, min(int(os.getenv("MARKET_PRICE_LIMIT", "1000")), 1000))

CURL_TIMEOUT = 60

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("FreshTrackMarket")


# =========================================================
# DATABASE
# =========================================================

def get_connection():
    connection = sqlite3.connect(str(DB_PATH), timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection


def current_time():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def table_exists(connection, table_name):
    row = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,)
    ).fetchone()
    return row is not None


def get_columns(connection, table_name):
    if not table_exists(connection, table_name):
        return []

    return [
        row["name"]
        for row in connection.execute(
            f"PRAGMA table_info({table_name})"
        ).fetchall()
    ]


def ensure_column(connection, table_name, column_name, column_type):
    if column_name not in get_columns(connection, table_name):
        connection.execute(
            f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"
        )
        logger.info(
            "Added database column: %s.%s",
            table_name,
            column_name
        )


# =========================================================
# DATABASE INITIALIZATION AND SAFE MIGRATIONS
# =========================================================

def initialize_market_tables():
    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS market_rate_details (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER,
                state TEXT,
                district TEXT,
                market TEXT,
                commodity TEXT,
                variety TEXT,
                arrival_date TEXT,
                min_price REAL,
                max_price REAL,
                modal_price REAL,
                price_per_kg REAL,
                source TEXT,
                recorded_at TEXT
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS market_rate_sync (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                status TEXT,
                records_fetched INTEGER DEFAULT 0,
                records_saved INTEGER DEFAULT 0,
                message TEXT,
                created_at TEXT
            )
        """)

        detail_columns = {
            "product_id": "INTEGER",
            "state": "TEXT",
            "district": "TEXT",
            "market": "TEXT",
            "commodity": "TEXT",
            "variety": "TEXT",
            "arrival_date": "TEXT",
            "min_price": "REAL",
            "max_price": "REAL",
            "modal_price": "REAL",
            "price_per_kg": "REAL",
            "source": "TEXT",
            "recorded_at": "TEXT",
            "fetched_at": "TEXT"
        }

        for column, column_type in detail_columns.items():
            ensure_column(
                connection,
                "market_rate_details",
                column,
                column_type
            )

        sync_columns = {
            "status": "TEXT",
            "records_fetched": "INTEGER DEFAULT 0",
            "records_saved": "INTEGER DEFAULT 0",
            "records_received": "INTEGER DEFAULT 0",
            "message": "TEXT",
            "created_at": "TEXT",
            "started_at": "TEXT",
            "completed_at": "TEXT"
        }

        for column, column_type in sync_columns.items():
            ensure_column(
                connection,
                "market_rate_sync",
                column,
                column_type
            )

        connection.execute("""
            UPDATE market_rate_sync
            SET records_fetched = COALESCE(
                records_fetched,
                records_received,
                0
            )
            WHERE records_fetched IS NULL OR records_fetched = 0
        """)

        connection.execute("""
            UPDATE market_rate_sync
            SET created_at = COALESCE(
                created_at,
                completed_at,
                started_at,
                CURRENT_TIMESTAMP
            )
            WHERE created_at IS NULL
        """)

        connection.execute("""
            UPDATE market_rate_details
            SET recorded_at = COALESCE(
                recorded_at,
                fetched_at,
                arrival_date,
                CURRENT_TIMESTAMP
            )
            WHERE recorded_at IS NULL
        """)

        if table_exists(connection, "market_prices"):

            market_columns = {
                "state": "TEXT",
                "district": "TEXT",
                "market": "TEXT",
                "commodity": "TEXT",
                "variety": "TEXT",
                "arrival_date": "TEXT",
                "price_per_kg": "REAL",
                "source": "TEXT",
                "unit": "TEXT",
                "updated_at": "TEXT"
            }

            for column, column_type in market_columns.items():
                ensure_column(
                    connection,
                    "market_prices",
                    column,
                    column_type
                )

        connection.commit()
        logger.info("Market database initialized successfully.")

    finally:
        connection.close()


# =========================================================
# BASIC HELPERS
# =========================================================

def safe_float(value):
    if value is None:
        return None

    try:
        cleaned = str(value).replace(",", "").strip()

        if cleaned.upper() in ("", "-", "NA", "N/A", "NONE"):
            return None

        number = float(cleaned)

        if number < 0:
            return None

        return number

    except (ValueError, TypeError):
        return None


def normalize_name(value):
    if not value:
        return ""

    return re.sub(r"[^a-z0-9]", "", str(value).lower().strip())


def convert_quintal_to_kg(price):
    price = safe_float(price)

    if price is None:
        return None

    return round(price / 100, 2)


def parse_market_date(value):
    if not value:
        return None

    value = str(value).strip()

    formats = [
        "%d/%m/%Y",
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%Y/%m/%d",
        "%d/%m/%y",
        "%Y-%m-%dT%H:%M:%S"
    ]

    for fmt in formats:
        try:
            return datetime.strptime(
                value[:19],
                fmt
            ).strftime("%Y-%m-%d")
        except ValueError:
            pass

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        ).date().isoformat()
    except ValueError:
        return None


def get_value(record, *names):
    for name in names:
        value = record.get(name)

        if value not in (None, ""):
            return value

    return None


# =========================================================
# PRODUCT MAPPING
# =========================================================

def get_product_mapping():
    connection = get_connection()

    try:
        if not table_exists(connection, "products"):
            logger.warning("Products table does not exist.")
            return {}

        rows = connection.execute("""
            SELECT id, name, category
            FROM products
        """).fetchall()

        mapping = {}

        for row in rows:
            if row["name"]:
                mapping[normalize_name(row["name"])] = {
                    "id": row["id"],
                    "name": row["name"],
                    "category": row["category"]
                }

        return mapping

    finally:
        connection.close()


def match_product(commodity, mapping):
    """Match a Data.gov.in commodity name to a FreshTrack product."""

    if not commodity:
        return None

    normalized = normalize_name(commodity)

    # Exact product match.
    if normalized in mapping:
        return mapping[normalized]

    # Alternate names commonly returned by mandi datasets.
    aliases = {
        "tomato": ["tomatoes"],
        "potato": ["potatoes"],
        "onion": ["onions"],
        "banana": [
            "bananas",
            "bananagreen",
            "greenbanana"
        ],
        "mango": [
            "mangoes",
            "mangorawripe",
            "mangoraw",
            "mangoripe"
        ],
        "apple": ["apples"],
        "carrot": ["carrots"],
        "cabbage": ["cabbages"],
        "brinjal": ["eggplant", "aubergine"],
        "ladyfinger": ["okra", "bhindi"],
        "chilli": ["greenchilli", "chillies"],
        "spinach": ["palak", "leafyvegetable", "leafyvegetables"],
        "coriander": ["corianderleaves", "dhaniya"],
        "grapes": ["grape"]
    }

    for product_name, alternatives in aliases.items():

        accepted_names = [
            normalize_name(product_name)
        ]

        accepted_names.extend(
            normalize_name(name)
            for name in alternatives
        )

        if normalized in accepted_names:

            for name in accepted_names:
                if name in mapping:
                    return mapping[name]

    # Do not match category names such as Leafy Vegetable.
    return None


# =========================================================
# API CONFIGURATION
# =========================================================

def get_api_url():
    return API_BASE_URL.rstrip("/") + "/" + RESOURCE_ID


def build_api_params():

    if not API_KEY:
        raise ValueError("DATA_GOV_API_KEY is missing from .env")

    if not RESOURCE_ID:
        raise ValueError("DATA_GOV_RESOURCE_ID is missing from .env")

    return {
        "api-key": API_KEY,
        "format": "json",
        "limit": LIMIT,
        "filters[state]": STATE
    }


# =========================================================
# FETCH USING WINDOWS CURL
# =========================================================

def fetch_market_prices():

    curl_path = shutil.which("curl.exe") or shutil.which("curl")

    if not curl_path:
        raise RuntimeError(
            "curl.exe was not found. Check Windows curl installation."
        )

    url = get_api_url()
    params = build_api_params()

    request_url = url + "?" + urlencode(params)

    logger.info("Connecting to Data.gov.in using Windows curl.")
    logger.info("Resource ID: %s", RESOURCE_ID)
    logger.info("Requested state: %s", STATE)
    logger.info("Requested limit: %s", LIMIT)

    command = [
        curl_path,
        "--silent",
        "--show-error",
        "--location",
        "--connect-timeout", "15",
        "--max-time", str(CURL_TIMEOUT),
        "--write-out", "\n__FRESHTRACK_HTTP_STATUS__:%{http_code}",
        request_url
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CURL_TIMEOUT + 10,
            check=False
        )

    except subprocess.TimeoutExpired:
        raise TimeoutError("Data.gov.in curl request timed out.")

    if result.returncode != 0:

        raise RuntimeError(
            "curl request failed. "
            f"Exit code: {result.returncode}. "
            f"Error: {result.stderr[:300]}"
        )

    body, marker, status_text = result.stdout.rpartition(
        "\n__FRESHTRACK_HTTP_STATUS__:"
    )

    if not marker:
        raise RuntimeError("Could not read HTTP status from curl response.")

    try:
        http_status = int(status_text.strip())
    except ValueError:
        raise RuntimeError("Invalid HTTP status returned by curl.")

    logger.info("Market API HTTP status: %s", http_status)

    if http_status != 200:
        raise RuntimeError(
            f"Data.gov.in returned HTTP {http_status}: {body[:500]}"
        )

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        raise ValueError("Data.gov.in returned invalid JSON.")

    if not isinstance(data, dict):
        raise ValueError("Unexpected API response format.")

    records = data.get("records", [])

    if not isinstance(records, list):
        raise ValueError(
            "API response does not contain a valid records list."
        )

    logger.info("API total records: %s", data.get("total", "Unknown"))
    logger.info("Records received: %s", len(records))

    if not records:
        logger.warning(
            "No records returned. Check the Telangana state filter."
        )

    for record in records:

        returned_state = get_value(
            record,
            "state",
            "State"
        )

        if (
            returned_state
            and normalize_name(returned_state) != normalize_name(STATE)
        ):
            raise ValueError(
                "API returned records for a different state. "
                "Check the state filter."
            )

    return records


# =========================================================
# PREPARE API RECORD
# =========================================================

def prepare_record(record, product_mapping):

    if not isinstance(record, dict):
        return None

    state = get_value(record, "state", "State")

    if state and normalize_name(state) != normalize_name(STATE):
        return None

    commodity = get_value(record, "commodity", "Commodity")

    if not commodity:
        return None

    product = match_product(commodity, product_mapping)

    if not product:
        logger.debug("No FreshTrack product match: %s", commodity)
        return None

    modal_price = safe_float(
        get_value(record, "modal_price", "Modal_Price", "modalprice")
    )

    if modal_price is None:
        return None

    min_price = safe_float(
        get_value(record, "min_price", "Min_Price", "minprice")
    )

    max_price = safe_float(
        get_value(record, "max_price", "Max_Price", "maxprice")
    )

    arrival_date = parse_market_date(
        get_value(
            record,
            "arrival_date",
            "Arrival_Date",
            "date",
            "Date"
        )
    )

    return {
        "product_id": product["id"],
        "product_name": product["name"],
        "state": state or STATE,
        "district": get_value(record, "district", "District"),
        "market": get_value(record, "market", "Market"),
        "commodity": commodity,
        "variety": get_value(record, "variety", "Variety"),
        "arrival_date": arrival_date,
        "min_price": min_price,
        "max_price": max_price,
        "modal_price": modal_price,
        "price_per_kg": convert_quintal_to_kg(modal_price),
        "source": "Data.gov.in"
    }


# =========================================================
# DUPLICATE CHECK
# =========================================================

def market_record_exists(connection, table_name, record):

    columns = get_columns(connection, table_name)

    required = [
        "product_id",
        "market",
        "commodity",
        "arrival_date"
    ]

    if not all(column in columns for column in required):
        return False

    query = """
        SELECT 1
        FROM {}
        WHERE product_id = ?
          AND COALESCE(market, '') = COALESCE(?, '')
          AND COALESCE(commodity, '') = COALESCE(?, '')
          AND COALESCE(arrival_date, '') = COALESCE(?, '')
    """.format(table_name)

    values = [
        record["product_id"],
        record["market"],
        record["commodity"],
        record["arrival_date"]
    ]

    if "variety" in columns:
        query += " AND COALESCE(variety, '') = COALESCE(?, '')"
        values.append(record["variety"])

    return connection.execute(
        query,
        values
    ).fetchone() is not None


# =========================================================
# SAVE MARKET PRICES
# =========================================================

def save_market_prices(records):

    initialize_market_tables()

    product_mapping = get_product_mapping()

    if not product_mapping:
        logger.warning("No FreshTrack products available.")
        return 0

    connection = get_connection()
    saved_count = 0

    try:

        for raw_record in records:

            prepared = prepare_record(
                raw_record,
                product_mapping
            )

            if not prepared:
                continue

            if market_record_exists(
                connection,
                "market_rate_details",
                prepared
            ):
                continue

            now = current_time()

            connection.execute("""
                INSERT INTO market_rate_details (
                    product_id, state, district, market,
                    commodity, variety, arrival_date,
                    min_price, max_price, modal_price,
                    price_per_kg, source, recorded_at, fetched_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                prepared["product_id"],
                prepared["state"],
                prepared["district"],
                prepared["market"],
                prepared["commodity"],
                prepared["variety"],
                prepared["arrival_date"],
                prepared["min_price"],
                prepared["max_price"],
                prepared["modal_price"],
                prepared["price_per_kg"],
                prepared["source"],
                now,
                now
            ))

            # Mirror records into the existing market_prices table.
            if table_exists(connection, "market_prices"):

                columns = get_columns(
                    connection,
                    "market_prices"
                )

                if not market_record_exists(
                    connection,
                    "market_prices",
                    prepared
                ):

                    values = {
                        "product_id": prepared["product_id"],
                        "region": prepared["state"],
                        "price": prepared["price_per_kg"],
                        "unit": "kg",
                        "recorded_at": now,
                        "updated_at": now,
                        "state": prepared["state"],
                        "district": prepared["district"],
                        "market": prepared["market"],
                        "commodity": prepared["commodity"],
                        "variety": prepared["variety"],
                        "arrival_date": prepared["arrival_date"],
                        "price_per_kg": prepared["price_per_kg"],
                        "source": prepared["source"]
                    }

                    available = {
                        key: value
                        for key, value in values.items()
                        if key in columns
                    }

                    if available:

                        names = ", ".join(available.keys())

                        placeholders = ", ".join(
                            ["?"] * len(available)
                        )

                        connection.execute(
                            f"INSERT INTO market_prices ({names}) "
                            f"VALUES ({placeholders})",
                            tuple(available.values())
                        )

            saved_count += 1

        connection.commit()

        logger.info(
            "New market records saved: %s",
            saved_count
        )

        return saved_count

    except Exception:

        connection.rollback()

        logger.exception("Failed to save market prices.")

        raise

    finally:
        connection.close()


# =========================================================
# SYNC HISTORY
# =========================================================

def save_sync_history(
    status,
    records_fetched=0,
    records_saved=0,
    message=""
):

    initialize_market_tables()

    connection = get_connection()

    try:

        columns = get_columns(
            connection,
            "market_rate_sync"
        )

        values = {
            "status": status,
            "records_fetched": records_fetched,
            "records_saved": records_saved,
            "records_received": records_fetched,
            "message": str(message)[:1000],
            "created_at": current_time(),
            "started_at": current_time(),
            "completed_at": current_time()
        }

        available = {
            key: value
            for key, value in values.items()
            if key in columns
        }

        names = ", ".join(available.keys())

        placeholders = ", ".join(
            ["?"] * len(available)
        )

        connection.execute(
            f"INSERT INTO market_rate_sync ({names}) "
            f"VALUES ({placeholders})",
            tuple(available.values())
        )

        connection.commit()

    finally:
        connection.close()


def get_sync_history(limit=20):

    initialize_market_tables()

    connection = get_connection()

    try:

        rows = connection.execute("""
            SELECT *
            FROM market_rate_sync
            ORDER BY id DESC
            LIMIT ?
        """, (limit,)).fetchall()

        return [
            dict(row)
            for row in rows
        ]

    finally:
        connection.close()


# =========================================================
# MAIN SYNCHRONIZATION
# =========================================================

def synchronize_market_prices():

    initialize_market_tables()

    logger.info(
        "Starting FreshTrack market synchronization."
    )

    records_fetched = 0
    records_saved = 0

    try:

        records = fetch_market_prices()

        records_fetched = len(records)

        records_saved = save_market_prices(records)

        message = (
            f"Market sync completed. "
            f"Fetched: {records_fetched}, "
            f"New records saved: {records_saved}"
        )

        save_sync_history(
            status="Success",
            records_fetched=records_fetched,
            records_saved=records_saved,
            message=message
        )

        logger.info(message)

        return {
            "success": True,
            "status": "Success",
            "records_fetched": records_fetched,
            "records_saved": records_saved,
            "message": message
        }

    except Exception as error:

        message = f"{type(error).__name__}: {error}"

        logger.exception(
            "Market synchronization failed."
        )

        try:

            save_sync_history(
                status="Failed",
                records_fetched=records_fetched,
                records_saved=records_saved,
                message=message
            )

        except Exception:

            logger.exception(
                "Could not save synchronization history."
            )

        return {
            "success": False,
            "status": "Failed",
            "records_fetched": records_fetched,
            "records_saved": records_saved,
            "message": message
        }


# =========================================================
# GET LATEST MARKET PRICES
# =========================================================

def get_latest_market_prices():

    initialize_market_tables()

    connection = get_connection()

    try:

        if not table_exists(
            connection,
            "market_rate_details"
        ):
            return []

        rows = connection.execute("""
            SELECT
                m.id,
                m.product_id,
                p.name AS product_name,
                m.state,
                m.district,
                m.market,
                m.commodity,
                m.variety,
                m.arrival_date,
                m.min_price,
                m.max_price,
                m.modal_price,
                m.price_per_kg,
                m.source,
                m.recorded_at
            FROM market_rate_details m
            LEFT JOIN products p ON p.id = m.product_id
            WHERE m.id IN (
                SELECT MAX(id)
                FROM market_rate_details
                GROUP BY product_id
            )
            ORDER BY p.name
        """).fetchall()

        return [
            dict(row)
            for row in rows
        ]

    finally:
        connection.close()


# =========================================================
# MARKET STATUS
# =========================================================

def calculate_market_status(arrival_date):

    if not arrival_date:
        return "Unavailable"

    parsed_date = parse_market_date(arrival_date)

    if not parsed_date:
        return "Unavailable"

    try:

        market_day = date.fromisoformat(parsed_date)

        today = datetime.now().date()

        age = (today - market_day).days

        if age < 0:
            return "Unavailable"

        if age <= 2:
            return "Updated"

        if age <= 7:
            return "Stale"

        return "Outdated"

    except (ValueError, TypeError):
        return "Unavailable"


def calculate_price_status(market_rate, selling_price):

    market_rate = safe_float(market_rate)

    selling_price = safe_float(selling_price)

    if market_rate is None or selling_price is None:
        return "Unavailable"

    if abs(selling_price - market_rate) < 0.01:
        return "At Market"

    if selling_price > market_rate:
        return "Above Market"

    return "Below Market"


# =========================================================
# CONFIGURATION CHECK
# =========================================================

def check_configuration():

    print(
        "\n========== FRESHTRACK MARKET CONFIGURATION =========="
    )

    print("Database exists:", DB_PATH.exists())

    print("API key loaded:", bool(API_KEY))

    print("Resource ID loaded:", bool(RESOURCE_ID))

    print("Resource ID:", RESOURCE_ID)

    print("API URL:", get_api_url())

    print("State:", STATE)

    print("Limit:", LIMIT)

    print(
        "curl.exe available:",
        bool(shutil.which("curl.exe"))
    )

    print(
        "=====================================================\n"
    )


# =========================================================
# RUN DIRECTLY
# =========================================================

if __name__ == "__main__":

    check_configuration()

    initialize_market_tables()

    result = synchronize_market_prices()

    print("\n========== MARKET SYNC RESULT ==========")

    for key, value in result.items():
        print(f"{key}: {value}")

    print("\n========== LATEST MARKET PRICES ==========")

    for item in get_latest_market_prices():

        print(
            item["product_name"],
            "| Market:", item["market"],
            "| Rate per kg:", item["price_per_kg"],
            "| Date:", item["arrival_date"]
        )

    print("\n=========================================")
