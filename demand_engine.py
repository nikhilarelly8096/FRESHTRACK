

import os
import sqlite3
import logging

from pathlib import Path
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

DB_PATH = Path(
    os.getenv("DATABASE_PATH", str(BASE_DIR / "freshtrack.db"))
)

if not DB_PATH.is_absolute():
    DB_PATH = BASE_DIR / DB_PATH

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("FreshTrackDemand")


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 20000")
    return conn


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

    event_type = str(event_type).lower().strip()
    region = str(region or "Unknown").strip()

    if event_type not in allowed_events:
        raise ValueError("Invalid event type")

    if not region:
        region = "Unknown"

    quantity = float(quantity)

    if quantity <= 0:
        raise ValueError("Quantity must be positive")

    if product_id is not None:
        product_id = int(product_id)

    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as conn:
        conn.execute("""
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
        """, (
            event_type,
            region,
            product_id,
            term,
            action,
            quantity,
            timestamp
        ))

    return True


# ==========================================
# REGIONAL DEMAND ANALYTICS
# ==========================================

def get_regional_demand(hours=24):

    hours = max(1, int(hours))

    cutoff = (
        datetime.now(timezone.utc) -
        timedelta(hours=hours)
    ).isoformat()

    with get_connection() as conn:

        rows = conn.execute("""
            SELECT
                e.region,
                e.product_id,
                p.name AS product_name,

                SUM(
                    CASE
                        WHEN e.event_type = 'search'
                        THEN 1 ELSE 0
                    END
                ) AS searches,

                SUM(
                    CASE
                        WHEN e.event_type IN ('cart', 'add_to_cart')
                        THEN 1 ELSE 0
                    END
                ) AS cart_additions,

                SUM(
                    CASE
                        WHEN e.event_type IN ('order', 'purchase')
                        THEN 1 ELSE 0
                    END
                ) AS orders,

                SUM(
                    CASE
                        WHEN e.event_type IN ('order', 'purchase')
                        THEN e.quantity ELSE 0
                    END
                ) AS ordered_quantity

            FROM events e

            LEFT JOIN products p
                ON p.id = e.product_id

            WHERE e.created_at >= ?

            GROUP BY
                e.region,
                e.product_id,
                p.name

            ORDER BY orders DESC, cart_additions DESC, searches DESC

        """, (cutoff,)).fetchall()

    results = []

    for row in rows:

        searches = int(row["searches"] or 0)
        carts = int(row["cart_additions"] or 0)
        orders = int(row["orders"] or 0)
        ordered_quantity = float(row["ordered_quantity"] or 0)

        score = (
            searches * 1 +
            carts * 3 +
            orders * 5
        )

        results.append({
            "region": row["region"],
            "product_id": row["product_id"],
            "product_name": row["product_name"] or "Unknown",
            "searches": searches,
            "cart_additions": carts,
            "orders": orders,
            "ordered_quantity": ordered_quantity,
            "demand_score": score
        })

    return results


# ==========================================
# COMPATIBILITY FUNCTION
# ==========================================

def regional_demand(hours=24):
    return get_regional_demand(hours)


# ==========================================
# TOP DEMAND REGIONS
# ==========================================

def get_top_demand_regions(hours=24):

    demand = get_regional_demand(hours)

    regions = {}

    for item in demand:

        region = item["region"]

        if region not in regions:
            regions[region] = {
                "region": region,
                "searches": 0,
                "cart_additions": 0,
                "orders": 0,
                "ordered_quantity": 0,
                "demand_score": 0
            }

        regions[region]["searches"] += item["searches"]
        regions[region]["cart_additions"] += item["cart_additions"]
        regions[region]["orders"] += item["orders"]
        regions[region]["ordered_quantity"] += item["ordered_quantity"]
        regions[region]["demand_score"] += item["demand_score"]

    return sorted(
        regions.values(),
        key=lambda x: x["demand_score"],
        reverse=True
    )


# ==========================================
# PRODUCT DEMAND
# ==========================================

def get_product_demand(product_id, hours=24):

    product_id = int(product_id)

    demand = get_regional_demand(hours)

    return [
        item for item in demand
        if item["product_id"] == product_id
    ]


# ==========================================
# TEST
# ==========================================

if __name__ == "__main__":

    print("================================")
    print("       FRESHTRACK DEMAND")
    print("================================")

    print("Database:", DB_PATH)

    try:

        print("\nRegional Demand:")
        for item in get_regional_demand():
            print(item)

        print("\nTop Demand Regions:")
        for item in get_top_demand_regions():
            print(item)

        print("\nDemand engine working successfully.")

    except Exception:
        logger.exception("Demand engine test failed")
def get_regional_demand(hours=24):
    return regional_demand(hours)