

import sqlite3

DB_PATH = r"C:\Users\Nikhil\FRESHTRACK\freshtrack.db"

connection = sqlite3.connect(
    f"file:{DB_PATH}?mode=ro",
    uri=True
)
connection.row_factory = sqlite3.Row

try:
    print("\n========== FRESHTRACK DATABASE ==========")

    print("\nDATABASE INTEGRITY:")
    print(connection.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0])

    tables = connection.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """).fetchall()

    print("\nTOTAL TABLES:", len(tables))

    for table in tables:
        name = table["name"]

        print(f"\n{'=' * 50}")
        print(f"TABLE: {name}")
        print("=" * 50)

        columns = connection.execute(
            f'PRAGMA table_info("{name}")'
        ).fetchall()

        for column in columns:
            print(
                f"  {column['name']} "
                f"| {column['type']} "
                f"| NOT NULL: {column['notnull']} "
                f"| PRIMARY KEY: {column['pk']}"
            )

        count = connection.execute(
            f'SELECT COUNT(*) FROM "{name}"'
        ).fetchone()[0]

        print("\nEXISTING RECORDS:", count)

        print("\nFOREIGN KEYS:")
        foreign_keys = connection.execute(
            f'PRAGMA foreign_key_list("{name}")'
        ).fetchall()

        for fk in foreign_keys:
            print(dict(fk))

        print("\nINDEXES:")
        indexes = connection.execute(
            f'PRAGMA index_list("{name}")'
        ).fetchall()

        for index in indexes:
            print(dict(index))

    print("\n========== INSPECTION COMPLETE ==========")

finally:
    connection.close()
