
import sqlite3
from pathlib import Path

DB_PATH = Path("freshtrack.db")

print("=" * 55)
print("       FRESHTRACK ORIGINAL DATABASE CHECK")
print("=" * 55)

if not DB_PATH.exists():
    print("ERROR: freshtrack.db not found!")
    raise SystemExit(1)

print("\nDatabase:", DB_PATH.resolve())
print("File size:", DB_PATH.stat().st_size, "bytes")

connection = None

try:
    # Open original database in read-only mode
    connection = sqlite3.connect(
        f"file:{DB_PATH.resolve().as_posix()}?mode=ro",
        uri=True
    )

    cursor = connection.cursor()

    print("\nRunning integrity check...")

    cursor.execute("PRAGMA integrity_check")
    results = cursor.fetchall()

    for result in results:
        print(result[0])

    print("\nChecking database tables...")

    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        ORDER BY name
    """)

    tables = cursor.fetchall()

    for table in tables:
        print("Table:", table[0])

except sqlite3.DatabaseError as error:
    print("\nDATABASE ERROR:", error)

except Exception as error:
    print("\nERROR:", error)

finally:
    if connection:
        connection.close()

print("\n" + "=" * 55)
print("             CHECK COMPLETED")
print("=" * 55)
