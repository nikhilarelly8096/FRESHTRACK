
import sqlite3
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

SOURCE_DB = BASE_DIR / "freshtrack.db"
RECOVERY_DIR = BASE_DIR / "database_backup" / "recovery"
RECOVERED_DB = RECOVERY_DIR / "freshtrack_recovered.db"

RECOVERY_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 55)
print("FRESHTRACK DATABASE RECOVERY")
print("=" * 55)

if not SOURCE_DB.exists():
    raise FileNotFoundError(f"Database not found: {SOURCE_DB}")

print("Original database:", SOURCE_DB)
print("Original size:", SOURCE_DB.stat().st_size, "bytes")

# Never overwrite the original database.
if RECOVERED_DB.exists():
    raise FileExistsError(
        f"Recovery destination already exists: {RECOVERED_DB}\n"
        "Choose a different destination before continuing."
    )

# Create a byte-for-byte backup before recovery.
backup = RECOVERY_DIR / "freshtrack_original_backup.db"

if not backup.exists():
    import shutil
    shutil.copy2(SOURCE_DB, backup)
    print("Original backup created:", backup)

# Check original database.
source = sqlite3.connect(
    f"file:{SOURCE_DB.as_posix()}?mode=ro",
    uri=True
)

destination = sqlite3.connect(str(RECOVERED_DB))

try:
    print("\nAttempting SQLite backup...")

    source.backup(destination)

    print("Backup operation completed.")

except sqlite3.DatabaseError as error:
    print("\nNormal backup failed:", error)

    destination.close()

    if RECOVERED_DB.exists():
        RECOVERED_DB.unlink()

    print("\nPython SQLite backup cannot repair this corruption.")
    print("Original database and backup are preserved.")
    print("Next step: use SQLite .recover or another recovery method.")

    source.close()
    raise SystemExit(1)

finally:
    if source:
        source.close()

if destination:
    destination.close()

# Verify recovered database.
check = sqlite3.connect(str(RECOVERED_DB))

try:
    result = check.execute("PRAGMA integrity_check").fetchone()[0]

    print("\nRECOVERED DATABASE INTEGRITY:", result)

    tables = check.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table'
        AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """).fetchall()

    print("\nRECOVERED TABLES:")

    for (name,) in tables:
        count = check.execute(
            f'SELECT COUNT(*) FROM "{name}"'
        ).fetchone()[0]

        print(f"{name}: {count} records")

finally:
    check.close()

print("\nRecovery inspection completed.")
print("Original database was not overwritten.")

