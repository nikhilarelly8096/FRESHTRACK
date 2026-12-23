

import sqlite3
import logging
from app import DATABASE_PATH, initialize_database

logging.basicConfig(level=logging.INFO)

def create_freshtrack_database():
    try:
        DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

        # Create a new empty SQLite database file
        connection = sqlite3.connect(str(DATABASE_PATH))
        connection.close()

        print("SQLite database file created.")

        # Create all FreshTrack tables
        initialize_database()

        print("\n================================")
        print("FRESHTRACK DATABASE CREATED!")
        print("================================")
        print("Database:", DATABASE_PATH)
        print("Status: SUCCESS")

    except Exception as error:
        print("Database creation failed:", error)
        raise

if __name__ == "__main__":
    create_freshtrack_database()
