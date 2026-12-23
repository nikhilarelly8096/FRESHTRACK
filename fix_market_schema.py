
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "freshtrack.db"

def add_column(conn, table, column, definition):
    existing = {
        row[1]
        for row in conn.execute(f"PRAGMA table_info({table})")
    }

    if column not in existing:
        conn.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
        )
        print(f"ADDED: {table}.{column}")
    else:
        print(f"EXISTS: {table}.{column}")

def main():
    if not DB_PATH.exists():
        print("Database not found:", DB_PATH)
        return

    conn = sqlite3.connect(DB_PATH)

    try:
        with conn:
            # Synchronization history compatibility
            add_column(conn, "market_rate_sync",
                       "records_fetched", "INTEGER DEFAULT 0")

            add_column(conn, "market_rate_sync",
                       "created_at", "TEXT")

            conn.execute("""
                UPDATE market_rate_sync
                SET created_at = COALESCE(
                    created_at, completed_at, started_at,
                    CURRENT_TIMESTAMP
                )
                WHERE created_at IS NULL
            """)

            # Market details compatibility
            add_column(conn, "market_rate_details",
                       "variety", "TEXT")

            add_column(conn, "market_rate_details",
                       "recorded_at", "TEXT")

            conn.execute("""
                UPDATE market_rate_details
                SET recorded_at = COALESCE(
                    recorded_at, fetched_at, arrival_date,
                    CURRENT_TIMESTAMP
                )
                WHERE recorded_at IS NULL
            """)

        print("\nSUCCESS: Market database migration completed.")

    except sqlite3.Error as error:
        print("MIGRATION ERROR:", error)

    finally:
        conn.close()

if __name__ == "__main__":
    main()
