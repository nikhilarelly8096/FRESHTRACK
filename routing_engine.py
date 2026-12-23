

import sqlite3
import os
import math
from pathlib import Path
from datetime import date

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = Path(
    os.getenv("DATABASE_PATH", str(BASE_DIR / "freshtrack.db"))
)


def get_connection():
    connection = sqlite3.connect(
        str(DB_PATH),
        timeout=20
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 20000")
    return connection


def calculate_distance(lat1, lon1, lat2, lon2):
    """Calculate approximate straight-line distance in kilometres."""

    earth_radius = 6371

    lat1 = math.radians(float(lat1))
    lon1 = math.radians(float(lon1))
    lat2 = math.radians(float(lat2))
    lon2 = math.radians(float(lon2))

    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return round(earth_radius * c, 2)


def validate_coordinates(latitude, longitude):
    latitude = float(latitude)
    longitude = float(longitude)

    if not -90 <= latitude <= 90:
        raise ValueError("Invalid latitude")

    if not -180 <= longitude <= 180:
        raise ValueError("Invalid longitude")

    return latitude, longitude


def get_warehouse_candidates(
    product_id,
    quantity,
    customer_lat,
    customer_lon
):
    """
    Find warehouses with sufficient non-expired available stock.
    Rank candidates by approximate distance.
    """

    quantity = float(quantity)

    if quantity <= 0:
        raise ValueError("Quantity must be positive")

    customer_lat, customer_lon = validate_coordinates(
        customer_lat,
        customer_lon
    )

    today = date.today().isoformat()

    with get_connection() as db:
        rows = db.execute("""
            SELECT
                w.id AS warehouse_id,
                w.name AS warehouse_name,
                w.region,
                w.latitude,
                w.longitude,

                COALESCE(SUM(
                    CASE
                        WHEN i.expiry_date IS NULL
                          OR DATE(i.expiry_date) >= DATE(?)
                        THEN MAX(0, i.quantity - i.reserved)
                        ELSE 0
                    END
                ), 0) AS available_stock,

                MIN(
                    CASE
                        WHEN i.quantity > i.reserved
                         AND (
                            i.expiry_date IS NULL
                            OR DATE(i.expiry_date) >= DATE(?)
                         )
                        THEN i.expiry_date
                        ELSE NULL
                    END
                ) AS earliest_expiry

            FROM warehouses w

            LEFT JOIN inventory i
                ON i.warehouse_id = w.id
                AND i.product_id = ?

            GROUP BY
                w.id,
                w.name,
                w.region,
                w.latitude,
                w.longitude
        """, (today, today, product_id)).fetchall()

    candidates = []

    for row in rows:
        stock = float(row["available_stock"] or 0)

        if stock < quantity:
            continue

        distance = calculate_distance(
            customer_lat,
            customer_lon,
            row["latitude"],
            row["longitude"]
        )

        candidates.append({
            "warehouse_id": row["warehouse_id"],
            "warehouse_name": row["warehouse_name"],
            "region": row["region"],
            "latitude": row["latitude"],
            "longitude": row["longitude"],
            "available_stock": stock,
            "earliest_expiry": row["earliest_expiry"],
            "distance_km": distance
        })

    candidates.sort(
        key=lambda item: (
            item["distance_km"],
            item["earliest_expiry"] or "9999-12-31"
        )
    )

    return candidates


def find_best_warehouse(
    product_id,
    quantity,
    customer_lat,
    customer_lon
):
    """Return the nearest eligible warehouse."""

    candidates = get_warehouse_candidates(
        product_id,
        quantity,
        customer_lat,
        customer_lon
    )

    if not candidates:
        return {
            "success": False,
            "message": "No warehouse has sufficient available stock.",
            "warehouse": None
        }

    return {
        "success": True,
        "message": "Suitable warehouse found.",
        "warehouse": candidates[0],
        "other_candidates": candidates[1:]
    }


def estimate_travel_time(distance_km, average_speed_kmh=30):
    """
    Rough travel-time estimate.
    This is not a live road-navigation ETA.
    """

    speed = float(average_speed_kmh)

    if speed <= 0:
        raise ValueError("Average speed must be positive")

    hours = float(distance_km) / speed

    return round(hours * 60, 1)


def get_shipment_route(
    product_id,
    quantity,
    customer_lat,
    customer_lon
):
    """Prepare a warehouse selection and distance estimate."""

    result = find_best_warehouse(
        product_id,
        quantity,
        customer_lat,
        customer_lon
    )

    if not result["success"]:
        return result

    warehouse = result["warehouse"]

    warehouse["estimated_travel_minutes"] = (
        estimate_travel_time(warehouse["distance_km"])
    )

    return result


if __name__ == "__main__":

    print("\n========== FRESHTRACK ROUTING ==========")

    # Example customer location: Hyderabad
    # Replace these example coordinates when testing.

    result = get_shipment_route(
        product_id=1,
        quantity=5,
        customer_lat=17.3850,
        customer_lon=78.4867
    )

    if result["success"]:
        print("\nSELECTED WAREHOUSE:")

        for key, value in result["warehouse"].items():
            print(f"{key}: {value}")

        print("\nOTHER AVAILABLE WAREHOUSES:")

        for warehouse in result["other_candidates"]:
            print(warehouse)

    else:
        print(result["message"])

    print("\n========================================")
