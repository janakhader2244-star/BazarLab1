
import os
import sqlite3
import requests
from flask import Flask, jsonify, request
from threading import Lock
from contextlib import closing

app = Flask(__name__)

CATALOG_URL = os.getenv(
    "CATALOG_URL", "http://catalog1:5001"
)

ORDER_ROLE = os.getenv(
    "ORDER_ROLE", "primary"
)

PRIMARY_ORDER_URL = os.getenv(
    "PRIMARY_ORDER_URL", "http://order1:5002"
)

BACKUP_ORDER_URL = os.getenv(
    "BACKUP_ORDER_URL", "http://order2:5002"
)

DB_NAME = "/app/data/orders.db"

# Protect concurrent database writes
write_lock = Lock()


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


# Save the order in both replicas
def save_order(item_id, title):

    # Send order to the primary if this is the backup
    if ORDER_ROLE == "backup":

        response = requests.post(
            f"{PRIMARY_ORDER_URL}/record",
            json={
                "item_id": item_id,
                "title": title
            },
            timeout=20
        )

        response.raise_for_status()

        return response.json()["order_id"]

    # Primary coordinates database writes
    with write_lock:

        with closing(sqlite3.connect(DB_NAME)) as conn:

            cursor = conn.execute(
                "INSERT INTO orders (item_id, title) VALUES (?, ?)",
                (item_id, title)
            )

            order_id = cursor.lastrowid

            created_at = conn.execute(
                "SELECT created_at FROM orders WHERE id = ?",
                (order_id,)
            ).fetchone()[0]

            # Replicate the same order to the backup
            response = requests.put(
                f"{BACKUP_ORDER_URL}/replicate",
                json={
                    "order_id": order_id,
                    "item_id": item_id,
                    "title": title,
                    "created_at": created_at
                },
                timeout=5
            )

            response.raise_for_status()

            conn.commit()

            print(
                f"[ORDER REPLICATION SUCCESS] Order {order_id}",
                flush=True
            )

            return order_id


# Receive an order record from the backup
@app.route("/record", methods=["POST"])
def record():

    if ORDER_ROLE != "primary":
        return jsonify({
            "error": "Only primary can record orders"
        }), 403

    data = request.get_json(silent=True)

    if (
        not isinstance(data, dict)
        or type(data.get("item_id")) is not int
        or not isinstance(data.get("title"), str)
    ):
        return jsonify({"error": "Invalid order"}), 400

    try:

        order_id = save_order(
            data["item_id"],
            data["title"]
        )

        return jsonify({
            "order_id": order_id,
            "message": "Order recorded"
        }), 200

    except (requests.RequestException, sqlite3.Error):

        return jsonify({
            "error": "Order replication failed"
        }), 503


# Replicate order data to the backup database
@app.route("/replicate", methods=["PUT"])
def replicate():

    if ORDER_ROLE != "backup":
        return jsonify({
            "error": "Only backup accepts replication"
        }), 403

    data = request.get_json(silent=True)

    if (
        not isinstance(data, dict)
        or type(data.get("order_id")) is not int
        or type(data.get("item_id")) is not int
        or not isinstance(data.get("title"), str)
        or not isinstance(data.get("created_at"), str)
    ):
        return jsonify({"error": "Invalid order"}), 400

    try:

        with write_lock:

            with closing(sqlite3.connect(DB_NAME)) as conn:

                conn.execute("""
                    INSERT INTO orders
                    (id, item_id, title, created_at)
                    VALUES (?, ?, ?, ?)
                """, (
                    data["order_id"],
                    data["item_id"],
                    data["title"],
                    data["created_at"]
                ))

                conn.commit()

        print(
            f"[ORDER REPLICA UPDATED] Order {data['order_id']}",
            flush=True
        )

        return jsonify({
            "message": "Order replicated successfully"
        }), 200

    except sqlite3.Error:

        return jsonify({
            "error": "Failed to replicate order"
        }), 500


# Purchase a book
@app.route("/purchase/<int:item_id>", methods=["POST"])
def purchase(item_id):

    try:

        # Get book information
        response = requests.get(
            f"{CATALOG_URL}/info/{item_id}",
            timeout=5
        )

        if response.status_code == 404:
            return jsonify({"error": "Book not found"}), 404

        response.raise_for_status()

        book = response.json()

        # Update stock in both catalog replicas
        update_response = requests.put(
            f"{CATALOG_URL}/update/{item_id}",
            json={"quantity_change": -1},
            timeout=35
        )

        if update_response.status_code == 409:
            return jsonify({"error": "Out of stock"}), 409

        if update_response.status_code == 404:
            return jsonify({"error": "Book not found"}), 404

        update_response.raise_for_status()

    except (requests.RequestException, ValueError):

        return jsonify({
            "error": "Catalog update failed or uncertain"
        }), 503

    # Save order in both order replicas
    try:

        order_id = save_order(
            item_id,
            book["title"]
        )

    except (
        requests.RequestException,
        sqlite3.Error,
        ValueError,
        KeyError
    ):

        return jsonify({
            "error": "Stock updated but order recording failed"
        }), 503

    print(
        f"[PURCHASE SUCCESS] Order {order_id}: {book['title']}",
        flush=True
    )

    return jsonify({
        "message": "Purchase successful",
        "title": book["title"],
        "item_id": item_id,
        "order_id": order_id
    }), 200


# Display saved orders for testing
@app.route("/orders", methods=["GET"])
def get_orders():

    with closing(sqlite3.connect(DB_NAME)) as conn:

        rows = conn.execute("""
            SELECT id, item_id, title, created_at
            FROM orders
            ORDER BY id
        """).fetchall()

    return jsonify([
        {
            "order_id": row[0],
            "item_id": row[1],
            "title": row[2],
            "created_at": row[3]
        }
        for row in rows
    ])


if __name__ == "__main__":

    init_db()

    app.run(
        host="0.0.0.0",
        port=5002,
        threaded=True
    )
