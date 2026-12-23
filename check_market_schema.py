
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "freshtrack.db"

if not DB_PATH.exists():
    print("ERROR: freshtrack.db not found!")
    raise SystemExit(1)

connection = sqlite3.connect(DB_PATH)

tables = [
    "market_rate_sync",
    "market_rate_details",
    "market_prices"
]

for table in tables:
    print("\n" + "=" * 50)
    print(f"TABLE: {table}")
    print("=" * 50)

    exists = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table,)
    ).fetchone()

    if not exists:
        print("Table does not exist.")
        continue

    columns = connection.execute(
        f"PRAGMA table_info({table})"
    ).fetchall()

    if not columns:
        print("No columns found.")
    else:
        for column in columns:
            print(
                f"Column: {column[1]} | "
                f"Type: {column[2]} | "
                f"Not Null: {column[3]} | "
                f"Primary Key: {column[5]}"
            )

connection.close()

print("\nDatabase schema check completed.")
