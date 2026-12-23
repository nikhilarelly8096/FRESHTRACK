
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "freshtrack.db"

products = [
    ("Tomato", "Vegetable", "kg", 30, "https://images.unsplash.com/photo-1546094096-0df4bcaaa337?w=500"),
    ("Potato", "Vegetable", "kg", 35, "https://images.unsplash.com/photo-1518977676601-b53f82aba655?w=500"),
    ("Onion", "Vegetable", "kg", 40, "https://images.unsplash.com/photo-1508747703725-719777637510?w=500"),
    ("Carrot", "Vegetable", "kg", 50, "https://images.unsplash.com/photo-1445282768818-728615cc910a?w=500"),
    ("Cabbage", "Vegetable", "kg", 30, "https://images.unsplash.com/photo-1594282486552-05b4d80fbb9f?w=500"),
    ("Spinach", "Leafy Vegetable", "bunch", 20, "https://images.unsplash.com/photo-1576045057995-568f588f82fb?w=500"),
    ("Green Chilli", "Vegetable", "kg", 60, "https://images.unsplash.com/photo-1588252303782-cb80119abd6d?w=500"),
    ("Apple", "Fruit", "kg", 150, "https://images.unsplash.com/photo-1560806887-1e4cd0b6cbd6?w=500"),
    ("Banana", "Fruit", "dozen", 60, "https://images.unsplash.com/photo-1571771894821-ce9b6c11b08e?w=500"),
    ("Mango", "Fruit", "kg", 100, "https://images.unsplash.com/photo-1553279768-865429fa0078?w=500"),
    ("Orange", "Fruit", "kg", 80, "https://images.unsplash.com/photo-1547514701-42782101795e?w=500"),
    ("Grapes", "Fruit", "kg", 90, "https://images.unsplash.com/photo-1537640538966-79f369143f8f?w=500"),
]

def seed_products():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    connection = sqlite3.connect(DB_PATH)

    try:
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(products)")
        }

        required = {"name", "category", "unit", "price", "image"}
        missing = required - columns

        if missing:
            raise RuntimeError(f"Missing products columns: {missing}")

        inserted = 0

        for name, category, unit, price, image in products:
            existing = connection.execute(
                "SELECT 1 FROM products WHERE LOWER(name) = LOWER(?)",
                (name,)
            ).fetchone()

            if existing:
                continue

            connection.execute(
                """
                INSERT INTO products
                (name, category, unit, price, image)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name, category, unit, price, image)
            )
            inserted += 1

        connection.commit()
        print(f"Successfully added {inserted} products.")
        print(f"Total catalogue products: {connection.execute('SELECT COUNT(*) FROM products').fetchone()[0]}")

    finally:
        connection.close()


if __name__ == "__main__":
    seed_products()

