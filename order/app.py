
import os
import sqlite3
import requests
from flask import Flask, jsonify

app = Flask(__name__)

CATALOG_URL = os.getenv(
    "CATALOG_URL", "http://catalog:5001"
)

DB_NAME = "/app/data/orders.db"


def init_db():
    os.makedirs("/app/data", exist_ok=True)

    conn = sqlite3.connect(DB_NAME)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER,
            title TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


@app.route("/purchase/<int:item_id>", methods=["POST"])
def purchase(item_id):

    try:
        # Check book availability from Catalog
        response = requests.get(
            f"{CATALOG_URL}/info/{item_id}",
            timeout=5
        )

        if response.status_code == 404:
            return jsonify({"error": "Book not found"}), 404

        response.raise_for_status()
        book = response.json()

        if book["quantity"] <= 0:
            return jsonify({"error": "Out of stock"}), 409

        # Decrease the stock by one
        update_response = requests.put(
            f"{CATALOG_URL}/update/{item_id}",
            json={"quantity_change": -1},
            timeout=5
        )

        if update_response.status_code == 409:
            return jsonify({"error": "Out of stock"}), 409

        update_response.raise_for_status()

    except requests.RequestException:
        return jsonify({
            "error": "Catalog service unavailable"
        }), 503

    # Save the order in SQLite
    conn = sqlite3.connect(DB_NAME)

    conn.execute(
        "INSERT INTO orders (item_id, title) VALUES (?, ?)",
        (item_id, book["title"])
    )

    conn.commit()
    conn.close()

    print(f"bought book {book['title']}", flush=True)

    return jsonify({
        "message": "Purchase successful",
        "title": book["title"],
        "item_id": item_id
    }), 200


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5002, threaded=True)
