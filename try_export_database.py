
import sqlite3
from pathlib import Path

SOURCE = Path("freshtrack_emergency_copy.db")
OUTPUT = Path("recovered.sql")

print("=" * 45)
print("FRESHTRACK DATABASE EXPORT")
print("=" * 45)

if not SOURCE.exists():
    print("ERROR: Emergency database copy not found!")
    raise SystemExit(1)

connection = None

try:
    connection = sqlite3.connect(
        f"file:{SOURCE.resolve().as_posix()}?mode=ro",
        uri=True
    )

    print("\nStarting SQL export...")

    count = 0

    with OUTPUT.open("w", encoding="utf-8") as file:
        for statement in connection.iterdump():
            file.write(statement + "\n")
            count += 1

    print("\nEXPORT COMPLETED")
    print("SQL statements:", count)
    print("Output file:", OUTPUT.resolve())
    print("File size:", OUTPUT.stat().st_size, "bytes")

except sqlite3.DatabaseError as error:
    print("\nEXPORT FAILED:", error)

except Exception as error:
    print("\nERROR:", error)

finally:
    if connection:
        connection.close()

print("\nExport test finished.")
