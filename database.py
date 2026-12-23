
import os
import sqlite3
from pathlib import Path
from contextlib import contextmanager
from dotenv import load_dotenv

load_dotenv()

# ==========================================
# DATABASE CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / os.getenv("DATABASE_PATH", "freshtrack.db")


# ==========================================
# DATABASE CONNECTION
# ==========================================

@contextmanager
def get_db():

    connection = sqlite3.connect(
        DB_PATH,
        timeout=20
    )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

def initialize_database():

    with get_db() as db:

        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                phone TEXT,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'customer',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                category TEXT,
                unit TEXT DEFAULT 'kg',
                price REAL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS warehouses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                region TEXT NOT NULL,
                latitude REAL,
                longitude REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                warehouse_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity REAL DEFAULT 0,
                reserved REAL DEFAULT 0,
                expiry_date TEXT,
                UNIQUE(warehouse_id, product_id),
                FOREIGN KEY (warehouse_id)
                    REFERENCES warehouses(id),
                FOREIGN KEY (product_id)
                    REFERENCES products(id)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
       i         product_id INTEGER,
                quantity REAL NOT NULL,
                region TEXT,
                customer_lat REAL,
                customer_lon REAL,
                warehouse_id INTEGER,
                status TEXT DEFAULT 'Pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                customer_name TEXT,
                customer_email TEXT,
                customer_phone TEXT,
                delivery_address TEXT,
                state TEXT,
                district TEXT,
                city TEXT,
                mandal TEXT,
                pincode TEXT,
                FOREIGN KEY (user_id)
                    REFERENCES users(id),
                FOREIGN KEY (product_id)
                    REFERENCES products(id),
                FOREIGN KEY (warehouse_id)
                    REFERENCES warehouses(id)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS shipments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                warehouse_id INTEGER,
                status TEXT DEFAULT 'Preparing',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (order_id)
                    REFERENCES orders(id),
                FOREIGN KEY (warehouse_id)
                    REFERENCES warehouses(id)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                region TEXT,
                product_id INTEGER,
                term TEXT,
                action TEXT,
                quantity REAL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (product_id)
                    REFERENCES products(id)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS market_prices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER,
                market_name TEXT,
                region TEXT,
                price REAL DEFAULT 0,
                unit TEXT DEFAULT 'kg',
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (product_id)
                    REFERENCES products(id)
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_users_email
            ON users(email)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_orders_status
            ON orders(status)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_events_region
            ON events(region)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_inventory_product
            ON inventory(product_id)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_market_product_date
            ON market_prices(product_id, updated_at)
        """)


# ==========================================
# SAFE SCHEMA MIGRATION
# ==========================================

def add_missing_column(table, column, definition):

    allowed_tables = {
        "users",
        "products",
        "warehouses",
        "inventory",
        "orders",
        "shipments",
        "events",
        "market_prices"
    }

    if table not in allowed_tables:
        raise ValueError("Invalid table name")

    with get_db() as db:

        existing_columns = {
            row["name"]
            for row in db.execute(
                f"PRAGMA table_info({table})"
            ).fetchall()
        }

        if column not in existing_columns:

            db.execute(
                f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
            )


def migrate_database():

    # Additive migrations only.
    # Existing records are preserved.

    migrations = {
        "users": [
            ("full_name", "TEXT"),
            ("phone", "TEXT"),
            ("password_hash", "TEXT"),
            ("role", "TEXT DEFAULT 'customer'"),
            ("created_at", "TEXT")
        ],

        "products": [
            ("category", "TEXT"),
            ("unit", "TEXT DEFAULT 'kg'"),
            ("price", "REAL DEFAULT 0"),
            ("created_at", "TEXT")
        ],

        "orders": [
            ("user_id", "INTEGER"),
            ("product_id", "INTEGER"),
            ("region", "TEXT"),
            ("customer_lat", "REAL"),
            ("customer_lon", "REAL"),
            ("warehouse_id", "INTEGER"),
            ("status", "TEXT DEFAULT 'Pending'"),
            ("created_at", "TEXT"),
            ("customer_name", "TEXT"),
            ("customer_email", "TEXT"),
            ("customer_phone", "TEXT"),
            ("delivery_address", "TEXT"),
            ("state", "TEXT"),
            ("district", "TEXT"),
            ("city", "TEXT"),
            ("mandal", "TEXT"),
            ("pincode", "TEXT")
        ],

        "inventory": [
            ("quantity", "REAL DEFAULT 0"),
            ("reserved", "REAL DEFAULT 0"),
            ("expiry_date", "TEXT")
        ],

        "warehouses": [
            ("region", "TEXT"),
            ("latitude", "REAL"),
            ("longitude", "REAL")
        ],

        "shipments": [
            ("warehouse_id", "INTEGER"),
            ("status", "TEXT DEFAULT 'Preparing'"),
            ("created_at", "TEXT")
        ],

        "events": [
            ("event_type", "TEXT"),
            ("region", "TEXT"),
            ("product_id", "INTEGER"),
            ("term", "TEXT"),
            ("action", "TEXT"),
            ("quantity", "REAL DEFAULT 0"),
            ("created_at", "TEXT")
        ],

        "market_prices": [
            ("product_id", "INTEGER"),
            ("market_name", "TEXT"),
            ("region", "TEXT"),
            ("price", "REAL DEFAULT 0"),
            ("unit", "TEXT DEFAULT 'kg'"),
            ("updated_at", "TEXT")
        ]
    }

    for table, columns in migrations.items():

        for column, definition in columns:

            add_missing_column(
                table,
                column,
                definition
            )


# ==========================================
# USER FUNCTIONS
# ==========================================

def get_user_by_email(email):

    with get_db() as db:

        user = db.execute("""
            SELECT *
            FROM users
            WHERE LOWER(email) = LOWER(?)
            LIMIT 1
        """, (email.strip(),)).fetchone()

        return dict(user) if user else None


def get_user_by_id(user_id):

    with get_db() as db:

        user = db.execute("""
            SELECT *
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()

        return dict(user) if user else None


def get_total_users():

    with get_db() as db:

        return db.execute("""
            SELECT COUNT(*) FROM users
        """).fetchone()[0]


def get_total_customers():

    with get_db() as db:

        return db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE LOWER(role) = 'customer'
        """).fetchone()[0]


def get_total_admins():

    with get_db() as db:

        return db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE LOWER(role) = 'admin'
        """).fetchone()[0]


# ==========================================
# DASHBOARD STATISTICS
# ==========================================

def get_dashboard_statistics():

    with get_db() as db:

        total_products = db.execute(
            "SELECT COUNT(*) FROM products"
        ).fetchone()[0]

        total_customers = db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE LOWER(role) = 'customer'
        """).fetchone()[0]

        total_users = db.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        total_orders = db.execute(
            "SELECT COUNT(*) FROM orders"
        ).fetchone()[0]

        pending_orders = db.execute("""
            SELECT COUNT(*)
            FROM orders
            WHERE LOWER(status) = 'pending'
        """).fetchone()[0]

        total_warehouses = db.execute(
            "SELECT COUNT(*) FROM warehouses"
        ).fetchone()[0]

        active_shipments = db.execute("""
            SELECT COUNT(*)
            FROM shipments
            WHERE LOWER(status) NOT IN (
                'delivered', 'cancelled'
            )
        """).fetchone()[0]

        total_inventory = db.execute("""
            SELECT COALESCE(SUM(quantity), 0)
            FROM inventory
        """).fetchone()[0]

        low_stock = db.execute("""
            SELECT COUNT(*)
            FROM inventory
            WHERE quantity - reserved < 10
        """).fetchone()[0]

        return {
            "total_users": total_users,
            "total_products": total_products,
            "total_customers": total_customers,
            "total_orders": total_orders,
            "pending_orders": pending_orders,
            "total_warehouses": total_warehouses,
            "active_shipments": active_shipments,
            "total_inventory": total_inventory,
            "low_stock": low_stock
        }


# ==========================================
# PRODUCT FUNCTIONS
# ==========================================

def get_all_products():

    with get_db() as db:

        rows = db.execute("""
            SELECT *
            FROM products
            ORDER BY id DESC
        """).fetchall()

        return [dict(row) for row in rows]


def get_products_with_prices():

    with get_db() as db:

        rows = db.execute("""
            SELECT
                p.id,
                p.name,
                p.category,
                p.unit,

                COALESCE(
                    (
                        SELECT mp.price
                        FROM market_prices mp
                        WHERE mp.product_id = p.id
                          AND mp.price > 0
                        ORDER BY mp.updated_at DESC, mp.id DESC
                        LIMIT 1
                    ),
                    NULLIF(p.price, 0),
                    0
                ) AS price

            FROM products p
            ORDER BY p.name ASC
        """).fetchall()

        return [dict(row) for row in rows]


# ==========================================
# CUSTOMER FUNCTIONS
# ==========================================

def get_all_customers():

    with get_db() as db:

        rows = db.execute("""
            SELECT
                id,
                full_name,
                email,
                phone,
                created_at
            FROM users
            WHERE LOWER(role) = 'customer'
            ORDER BY id DESC
        """).fetchall()

        return [dict(row) for row in rows]


# ==========================================
# ORDER FUNCTIONS
# ==========================================

def get_all_orders():

    with get_db() as db:

        rows = db.execute("""
            SELECT
                o.*,
                p.name AS product_name,
                u.full_name AS customer_name,
                w.name AS warehouse_name

            FROM orders o

            LEFT JOIN products p
                ON p.id = o.product_id

            LEFT JOIN users u
                ON u.id = o.user_id

            LEFT JOIN warehouses w
                ON w.id = o.warehouse_id

            ORDER BY o.id DESC
        """).fetchall()

        return [dict(row) for row in rows]


# ==========================================
# INVENTORY FUNCTIONS
# ==========================================

def get_all_inventory():

    with get_db() as db:

        rows = db.execute("""
            SELECT
                i.*,
                p.name AS product_name,
                w.name AS warehouse_name,
                (i.quantity - i.reserved) AS available_quantity

            FROM inventory i

            LEFT JOIN products p
                ON p.id = i.product_id

            LEFT JOIN warehouses w
                ON w.id = i.warehouse_id

            ORDER BY i.id DESC
        """).fetchall()

        return [dict(row) for row in rows]


# ==========================================
# WAREHOUSE FUNCTIONS
# ==========================================

def get_all_warehouses():

    with get_db() as db:

        rows = db.execute("""
            SELECT *
            FROM warehouses
            ORDER BY id DESC
        """).fetchall()

        return [dict(row) for row in rows]


# ==========================================
# SHIPMENT FUNCTIONS
# ==========================================

def get_all_shipments():

    with get_db() as db:

        rows = db.execute("""
            SELECT
                s.*,
                o.product_id,
                o.quantity,
                o.region,
                w.name AS warehouse_name

            FROM shipments s

            LEFT JOIN orders o
                ON o.id = s.order_id

            LEFT JOIN warehouses w
                ON w.id = s.warehouse_id

            ORDER BY s.id DESC
        """).fetchall()

        return [dict(row) for row in rows]


# ==========================================
# DEMAND FUNCTIONS
# ==========================================

def get_demand_data():

    with get_db() as db:

        rows = db.execute("""
            SELECT
                COALESCE(region, 'Unknown') AS region,
                COUNT(*) AS demand_count,
                COALESCE(SUM(quantity), 0) AS total_quantity

            FROM events

            GROUP BY region
            ORDER BY demand_count DESC
        """).fetchall()

        return [dict(row) for row in rows]


# ==========================================
# MARKET PRICE FUNCTIONS
# ==========================================

def get_market_prices():

    with get_db() as db:

        rows = db.execute("""
            SELECT
                mp.*,
                p.name AS product_name

            FROM market_prices mp

            LEFT JOIN products p
                ON p.id = mp.product_id

            ORDER BY mp.updated_at DESC, mp.id DESC
        """).fetchall()

        return [dict(row) for row in rows]


# ==========================================
# DATABASE STARTUP
# ==========================================

def setup_database():

    initialize_database()
    migrate_database()
