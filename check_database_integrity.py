
import sqlite3
from pathlib import Path

# Database backup file
DB_PATH = Path("freshtrack_backup.db")

print("=" * 55)
print("       FRESHTRACK DATABASE INTEGRITY CHECK")
print("=" * 55)

if not DB_PATH.exists():
    print("\nERROR: freshtrack_backup.db not found!")
    print("Create the backup before running this script.")
    raise SystemExit(1)

print("\nDatabase file:", DB_PATH.resolve())
print("File size:", DB_PATH.stat().st_size, "bytes")

connection = None

try:
    # Open database in read-only mode
    connection = sqlite3.connect(
        f"file:{DB_PATH.resolve().as_posix()}?mode=ro",
        uri=True
    )

    cursor = connection.cursor()

    # Integrity check
    print("\n1. Running database integrity check...")
    cursor.execute("PRAGMA integrity_check")
    results = cursor.fetchall()

    for result in results:
        print("   ", result[0])

    # List tables
    print("\n2. Checking database tables...")
    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        ORDER BY name
    """)

    tables = cursor.fetchall()

    if not tables:
        print("   No tables found.")
    else:
        for table in tables:
            table_name = table[0]
            print("\n   TABLE:", table_name)

            try:
                cursor.execute(
                    f'SELECT COUNT(*) FROM "{table_name}"'
                )
                count = cursor.fetchone()[0]
                print("   Records:", count)
            except sqlite3.DatabaseError as error:
                print("   Could not count records:", error)

    print("\n3. Database check completed.")

except sqlite3.DatabaseError as error:
    print("\nDATABASE ERROR:", error)

except Exception as error:
    print("\nERROR:", error)

finally:
    if connection:
        connection.close()

print("\n" + "=" * 55)
print("                 CHECK FINISHED")
print("=" * 55)
