
import sqlite3
from pathlib import Path

DB_PATH = Path("freshtrack_backup.db")

print("FRESHTRACK DATA RECOVERY DIAGNOSTIC")
print("-" * 45)

connection = None

try:
    connection = sqlite3.connect(
        f"file:{DB_PATH.resolve().as_posix()}?mode=ro",
        uri=True
    )

    cursor = connection.cursor()

    print("\nChecking database schema...")

    cursor.execute("""
        SELECT name, type
        FROM sqlite_master
        ORDER BY type, name
    """)

    tables = cursor.fetchall()

    if not tables:
        print("No database objects found.")

    for name, object_type in tables:
        print(f"\n{object_type}: {name}")

        if object_type == "table":
            try:
                cursor.execute(
                    f'SELECT COUNT(*) FROM "{name}"'
                )
                print("Records:", cursor.fetchone()[0])

                cursor.execute(
                    f'SELECT * FROM "{name}" LIMIT 3'
                )
                print("Sample records:", cursor.fetchall())

            except sqlite3.DatabaseError as error:
                print("Table read error:", error)

except sqlite3.DatabaseError as error:
    print("\nDATABASE ERROR:", error)

finally:
    if connection:
        connection.close()

print("\nDiagnostic finished.")
