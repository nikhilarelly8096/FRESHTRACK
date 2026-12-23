

import os
import sqlite3
import logging

from pathlib import Path
from datetime import datetime, timezone, timedelta
from contextlib import contextmanager

from dotenv import load_dotenv


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

database_setting = os.getenv(
    "DATABASE_PATH",
    "freshtrack.db"
)

DB_PATH = Path(database_setting)

if not DB_PATH.is_absolute():
    DB_PATH = BASE_DIR / DB_PATH


logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)


# ==========================================
# DATABASE CONNECTION
# ==========================================

@contextmanager
def get_connection():

    conn = sqlite3.connect(
        str(DB_PATH),
        timeout=20
    )

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA busy_timeout = 20000")

    try:
        yield conn
        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# RECORD CUSTOMER EVENTS
# ==========================================

def record_event(
    event_type,
    region,
    product_id=None,
    term=None,
    action=None,
    quantity=1
):

    allowed_events = {
        "search",
        "cart",
        "add_to_cart",
        "order",
        "purchase"
    }

    event_type = str(event_type).strip().lower()

    if event_type not in allowed_events:
        raise ValueError(
            f"Invalid event type: {event_type}"
        )

    region = str(region or "Unknown").strip()[:150]

    term = (
        str(term).strip()[:250]
        if term else None
    )

    action = (
        str(action).strip()[:100]
        if action else None
    )

    quantity = float(quantity)

    if quantity < 0 or quantity > 100000:
        raise ValueError("Invalid quantity")

    if product_id is not None:
        product_id = int(product_id)

        if product_id <= 0:
            raise ValueError("Invalid product ID")

    created_at = datetime.now(
        timezone.utc
    ).isoformat()

    with get_connection() as conn:

        conn.execute(
            """
            INSERT INTO events (
                event_type,
                region,
                product_id,
                term,
                action,
                quantity,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_type,
                region,
                product_id,
                term,
                action,
                quantity,
                created_at
            )
        )

    logger.info(
        "Event recorded: %s | %s",
        event_type,
        region
    )

    return True


# ==========================================
# REGIONAL DEMAND ANALYSIS
# ==========================================

def get_regional_demand(hours=24):

    hours = max(1, min(int(hours), 720))

    cutoff = (
        datetime.now(timezone.utc)
        - timedelta(hours=hours)
    ).isoformat()

    with get_connection() as conn:

        rows = conn.execute(
            """
            SELECT
                region,

                SUM(
                    CASE
                        WHEN event_type = 'search'
                        THEN 1 ELSE 0
                    END
                ) AS searches,

                SUM(
                    CASE
                        WHEN event_type IN (
                            'cart',
                            'add_to_cart'
                        )
                        THEN 1 ELSE 0
                    END
                ) AS cart_additions,

                SUM(
                    CASE
                        WHEN event_type IN (
                            'order',
                            'purchase'
                        )
                        THEN 1 ELSE 0
                    END
                ) AS orders,

                SUM(
                    CASE
                        WHEN event_type IN (
                            'order',
                            'purchase'
                        )
                        THEN quantity ELSE 0
                    END
                ) AS ordered_quantity,

                SUM(
                    CASE
                        WHEN event_type = 'search'
                        THEN 1

                        WHEN event_type IN (
                            'cart',
                            'add_to_cart'
                        )
                        THEN 3

                        WHEN event_type IN (
                            'order',
                            'purchase'
                        )
                        THEN 5

                        ELSE 0
                    END
                ) AS demand_score

            FROM events

            WHERE created_at >= ?

            GROUP BY region

            ORDER BY
                demand_score DESC,
                region ASC
            """,
            (cutoff,)
        ).fetchall()

    return [
        {
            "region": row["region"],
            "searches": row["searches"] or 0,
            "cart_additions": row["cart_additions"] or 0,
            "orders": row["orders"] or 0,
            "ordered_quantity": row["ordered_quantity"] or 0,
            "demand_score": row["demand_score"] or 0
        }
        for row in rows
    ]


# ==========================================
# TOP DEMAND REGIONS
# ==========================================

def get_top_demand_regions(
    hours=24,
    limit=10
):

    limit = max(1, min(int(limit), 100))

    results = get_regional_demand(hours)

    return results[:limit]


# ==========================================
# PRODUCT DEMAND BY REGION
# ==========================================

def get_product_demand(
    product_id,
    hours=24
):

    product_id = int(product_id)

    hours = max(1, min(int(hours), 720))

    cutoff = (
        datetime.now(timezone.utc)
        - timedelta(hours=hours)
    ).isoformat()

    with get_connection() as conn:

        rows = conn.execute(
            """
            SELECT
                region,

                SUM(
                    CASE
                        WHEN event_type = 'search'
                        THEN 1 ELSE 0
                    END
                ) AS searches,

                SUM(
                    CASE
                        WHEN event_type IN (
                            'cart',
                            'add_to_cart'
                        )
                        THEN 1 ELSE 0
                    END
                ) AS cart_additions,

                SUM(
                    CASE
                        WHEN event_type IN (
                            'order',
                            'purchase'
                        )
                        THEN 1 ELSE 0
                    END
                ) AS orders,

                SUM(
                    CASE
                        WHEN event_type IN (
                            'order',
                            'purchase'
                        )
                        THEN quantity ELSE 0
                    END
                ) AS ordered_quantity

            FROM events

            WHERE product_id = ?
            AND created_at >= ?

            GROUP BY region

            ORDER BY ordered_quantity DESC
            """,
            (product_id, cutoff)
        ).fetchall()

    return [dict(row) for row in rows]


# ==========================================
# TOP DEMAND PRODUCTS
# ==========================================

def get_top_demand_products(
    hours=24,
    limit=10
):

    hours = max(1, min(int(hours), 720))

    limit = max(1, min(int(limit), 100))

    cutoff = (
        datetime.now(timezone.utc)
        - timedelta(hours=hours)
    ).isoformat()

    with get_connection() as conn:

        rows = conn.execute(
            """
            SELECT
                p.id AS product_id,
                p.name AS product_name,

                COUNT(
                    CASE
                        WHEN e.event_type = 'search'
                        THEN 1
                    END
                ) AS searches,

                COUNT(
                    CASE
                        WHEN e.event_type IN (
                            'cart',
                            'add_to_cart'
                        )
                        THEN 1
                    END
                ) AS cart_additions,

                COUNT(
                    CASE
                        WHEN e.event_type IN (
                            'order',
                            'purchase'
                        )
                        THEN 1
                    END
                ) AS orders,

                SUM(
                    CASE
                        WHEN e.event_type IN (
                            'order',
                            'purchase'
                        )
                        THEN e.quantity
                        ELSE 0
                    END
                ) AS ordered_quantity

            FROM events e

            INNER JOIN products p
                ON p.id = e.product_id

            WHERE e.created_at >= ?

            GROUP BY p.id, p.name

            ORDER BY
                ordered_quantity DESC,
                searches DESC

            LIMIT ?
            """,
            (cutoff, limit)
        ).fetchall()

    return [dict(row) for row in rows]


# ==========================================
# BACKWARD COMPATIBILITY
# ==========================================

def regional_demand(hours=24):

    return get_regional_demand(hours)


# ==========================================
# TEST
# ==========================================

if __name__ == "__main__":

    print("\n================================")
    print("FRESHTRACK DEMAND ENGINE")
    print("================================")

    print("\nDatabase:", DB_PATH)

    print("\nRegional Demand:")

    for item in get_regional_demand(24):
        print(item)

    print("\nTop Demand Regions:")

    for item in get_top_demand_regions(24, 10):
        print(item)

    print("\nTop Demand Products:")

    for item in get_top_demand_products(24, 10):
        print(item)

    print("\nDemand Engine Completed.")
