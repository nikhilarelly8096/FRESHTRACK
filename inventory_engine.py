

import sqlite3
import os
from pathlib import Path
from datetime import datetime, timezone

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
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 20000")
    return connection


def get_available_stock(product_id, warehouse_id=None):
    """Available stock = quantity - reserved."""

    with get_connection() as db:
        query = """
            SELECT
                i.id,
                i.product_id,
                p.name AS product_name,
                i.warehouse_id,
                w.name AS warehouse_name,
                w.region,
                i.quantity,
                i.reserved,
                (i.quantity - i.reserved) AS available_stock,
                i.expiry_date
            FROM inventory i
            JOIN products p ON p.id = i.product_id
            JOIN warehouses w ON w.id = i.warehouse_id
            WHERE i.product_id = ?
        """

        params = [product_id]

        if warehouse_id is not None:
            query += " AND i.warehouse_id = ?"
            params.append(warehouse_id)

        query += " ORDER BY i.expiry_date ASC"

        rows = db.execute(query, params).fetchall()

        return [dict(row) for row in rows]


def get_all_inventory():
    """Return inventory with product and warehouse information."""

    with get_connection() as db:
        rows = db.execute("""
            SELECT
                i.id,
                p.name AS product_name,
                p.category,
                p.unit,
                w.name AS warehouse_name,
                w.region,
                i.quantity,
                i.reserved,
                (i.quantity - i.reserved) AS available_stock,
                i.expiry_date
            FROM inventory i
            JOIN products p ON p.id = i.product_id
            JOIN warehouses w ON w.id = i.warehouse_id
            ORDER BY p.name, w.name
        """).fetchall()

        return [dict(row) for row in rows]


def reserve_stock(product_id, warehouse_id, quantity):
    """Reserve stock for a new order."""

    quantity = float(quantity)

    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero")

    with get_connection() as db:
        db.execute("BEGIN IMMEDIATE")

        rows = db.execute("""
            SELECT id, quantity, reserved
            FROM inventory
            WHERE product_id = ?
              AND warehouse_id = ?
            ORDER BY expiry_date ASC, id ASC
        """, (product_id, warehouse_id)).fetchall()

        total_available = sum(
            max(0, row["quantity"] - row["reserved"])
            for row in rows
        )

        if total_available < quantity:
            raise ValueError("Insufficient available stock")

        remaining = quantity

        for row in rows:
            available = max(
                0,
                row["quantity"] - row["reserved"]
            )

            if available <= 0:
                continue

            amount = min(available, remaining)

            db.execute("""
                UPDATE inventory
                SET reserved = reserved + ?
                WHERE id = ?
            """, (amount, row["id"]))

            remaining -= amount

            if remaining <= 0:
                break

    return True


def release_reserved_stock(product_id, warehouse_id, quantity):
    """Release a reservation when an order is cancelled."""

    quantity = float(quantity)

    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero")

    with get_connection() as db:
        db.execute("BEGIN IMMEDIATE")

        rows = db.execute("""
            SELECT id, reserved
            FROM inventory
            WHERE product_id = ?
              AND warehouse_id = ?
              AND reserved > 0
            ORDER BY expiry_date ASC, id ASC
        """, (product_id, warehouse_id)).fetchall()

        total_reserved = sum(row["reserved"] for row in rows)

        if total_reserved < quantity:
            raise ValueError("Not enough reserved stock to release")

        remaining = quantity

        for row in rows:
            amount = min(row["reserved"], remaining)

            db.execute("""
                UPDATE inventory
                SET reserved = reserved - ?
                WHERE id = ?
            """, (amount, row["id"]))

            remaining -= amount

            if remaining <= 0:
                break

    return True


def confirm_stock_deduction(product_id, warehouse_id, quantity):
    """
    Deduct stock after order confirmation.
    Only reserved stock can be deducted.
    """

    quantity = float(quantity)

    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero")

    with get_connection() as db:
        db.execute("BEGIN IMMEDIATE")

        rows = db.execute("""
            SELECT id, quantity, reserved
            FROM inventory
            WHERE product_id = ?
              AND warehouse_id = ?
              AND reserved > 0
            ORDER BY expiry_date ASC, id ASC
        """, (product_id, warehouse_id)).fetchall()

        total_reserved = sum(row["reserved"] for row in rows)

        if total_reserved < quantity:
            raise ValueError("Insufficient reserved stock")

        remaining = quantity

        for row in rows:
            amount = min(row["reserved"], remaining)

            db.execute("""
                UPDATE inventory
                SET quantity = quantity - ?,
                    reserved = reserved - ?
                WHERE id = ?
            """, (amount, amount, row["id"]))

            remaining -= amount

            if remaining <= 0:
                break

    return True


def add_inventory(product_id, warehouse_id, quantity, expiry_date=None):
    """Add stock to a warehouse."""

    quantity = float(quantity)

    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero")

    if expiry_date:
        datetime.strptime(expiry_date, "%Y-%m-%d")

    with get_connection() as db:
        db.execute("""
            INSERT INTO inventory (
                warehouse_id,
                product_id,
                quantity,
                reserved,
                expiry_date
            )
            VALUES (?, ?, ?, 0, ?)
        """, (
            warehouse_id,
            product_id,
            quantity,
            expiry_date
        ))

    return True


def get_expiring_inventory(days=3):
    """Find stock expiring within the specified number of days."""

    days = max(0, min(int(days), 365))

    today = datetime.now(timezone.utc).date().isoformat()

    with get_connection() as db:
        rows = db.execute("""
            SELECT
                i.id,
                p.name AS product_name,
                w.name AS warehouse_name,
                w.region,
                i.quantity,
                i.reserved,
                (i.quantity - i.reserved) AS available_stock,
                i.expiry_date
            FROM inventory i
            JOIN products p ON p.id = i.product_id
            JOIN warehouses w ON w.id = i.warehouse_id
            WHERE i.expiry_date IS NOT NULL
              AND DATE(i.expiry_date) >= DATE(?)
              AND DATE(i.expiry_date) <= DATE(?, '+' || ? || ' days')
            ORDER BY DATE(i.expiry_date) ASC
        """, (today, today, days)).fetchall()

        return [dict(row) for row in rows]


def get_low_stock(threshold=10):
    """Find inventory with low available stock."""

    threshold = float(threshold)

    with get_connection() as db:
        rows = db.execute("""
            SELECT
                p.name AS product_name,
                w.name AS warehouse_name,
                w.region,
                i.quantity,
                i.reserved,
                (i.quantity - i.reserved) AS available_stock
            FROM inventory i
            JOIN products p ON p.id = i.product_id
            JOIN warehouses w ON w.id = i.warehouse_id
            WHERE (i.quantity - i.reserved) <= ?
            ORDER BY available_stock ASC
        """, (threshold,)).fetchall()

        return [dict(row) for row in rows]


if __name__ == "__main__":
    print("\n========== FRESHTRACK INVENTORY ==========")

    print("\nCURRENT INVENTORY:")

    for item in get_all_inventory():
        print(item)

    print("\nLOW STOCK:")

    for item in get_low_stock(10):
        print(item)

    print("\nEXPIRING STOCK:")

    for item in get_expiring_inventory(3):
        print(item)

    print("\n==========================================")
