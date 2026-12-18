
from flask import Flask, jsonify, request
import sqlite3
import os
import requests
import time
from threading import Lock
from contextlib import closing

app = Flask(__name__)

DB_NAME = "/app/data/catalog.db"

CATALOG_ROLE = os.getenv("CATALOG_ROLE", "primary")

PRIMARY_URL = os.getenv(
    "PRIMARY_URL", "http://catalog1:5001"
)

BACKUP_URL = os.getenv(
    "BACKUP_URL", "http://catalog2:5001"
)

FRONTEND_URL = os.getenv(
    "FRONTEND_URL", "http://frontend:5000"
)

# Serialize database updates
write_lock = Lock()


def init_db():
    os.makedirs("/app/data", exist_ok=True)

    conn = sqlite3.connect(DB_NAME)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY,
            title TEXT,
            topic TEXT,
            quantity INTEGER,
            price REAL
        )
    """)

    books = [
        (1, "How to get a good grade in DOS in 40 minutes a day",
         "distributed systems", 10, 40),

        (2, "RPCs for Noobs",
         "distributed systems", 5, 50),

        (3, "Xen and the Art of Surviving Undergraduate School",
         "undergraduate school", 8, 60),

        (4, "Cooking for the Impatient Undergrad",
         "undergraduate school", 12, 30),

        (5, "How to finish Project 3 on time",
         "distributed systems", 15, 45),

        (6, "Why theory classes are so hard.",
         "undergraduate school", 10, 55),

        (7, "Spring in the Pioneer Valley",
         "undergraduate school", 20, 35)
    ]

    conn.executemany(
        "INSERT OR IGNORE INTO books VALUES (?, ?, ?, ?, ?)",
        books
    )

    conn.commit()
    conn.close()


@app.route("/search/<topic>", methods=["GET"])
def search(topic):

    conn = sqlite3.connect(DB_NAME)

    rows = conn.execute(
        "SELECT id, title FROM books WHERE topic = ?",
        (topic,)
    ).fetchall()

    conn.close()

    return jsonify([
        {"id": row[0], "title": row[1]}
        for row in rows
    ])


@app.route("/info/<int:item_id>", methods=["GET"])
def info(item_id):

    conn = sqlite3.connect(DB_NAME)

    row = conn.execute(
        "SELECT title, quantity, price FROM books WHERE id = ?",
        (item_id,)
    ).fetchone()

    conn.close()

    if row is None:
        return jsonify({"error": "Book not found"}), 404

    return jsonify({
        "title": row[0],
        "quantity": row[1],
        "price": row[2]
    })


@app.route("/update/<int:item_id>", methods=["PUT"])
def update(item_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400

    if "quantity_change" not in data and "price" not in data:
        return jsonify({"error": "No update provided"}), 400

    change = data.get("quantity_change", 0)
    price = data.get("price")

    if type(change) is not int:
        return jsonify({"error": "Invalid quantity change"}), 400

    if price is not None and (
        type(price) not in (int, float) or price < 0
    ):
        return jsonify({"error": "Invalid price"}), 400

    # Forward write requests to the primary
    if CATALOG_ROLE == "backup":

        try:
            response = requests.put(
                f"{PRIMARY_URL}/update/{item_id}",
                json=data,
                timeout=30
            )

            return jsonify(
                response.json()
            ), response.status_code

        except (requests.RequestException, ValueError):
            return jsonify({
                "error": "Primary catalog unavailable"
            }), 503

    # Only the primary coordinates updates
    with write_lock:

        with closing(sqlite3.connect(DB_NAME)) as conn:

            row = conn.execute(
                "SELECT quantity, price FROM books WHERE id = ?",
                (item_id,)
            ).fetchone()

            if row is None:
                return jsonify({"error": "Book not found"}), 404

            new_quantity = row[0] + change
            new_price = row[1] if price is None else price

            if new_quantity < 0:
                return jsonify({
                    "error": "Insufficient stock"
                }), 409

            # Invalidate frontend cache BEFORE database writes
            try:

                start = time.perf_counter()

                invalidate_response = requests.post(
                    f"{FRONTEND_URL}/invalidate/{item_id}",
                    timeout=5
                )

                invalidate_response.raise_for_status()

                invalidation_ms = (
                    time.perf_counter() - start
                ) * 1000

                print(
                    f"[INVALIDATION] Book {item_id}: "
                    f"{invalidation_ms:.3f} ms",
                    flush=True
                )

            except requests.RequestException:
                return jsonify({
                    "error": "Cache invalidation failed"
                }), 503

            # Update primary and backup databases
            try:

                conn.execute("""
                    UPDATE books
                    SET quantity = ?, price = ?
                    WHERE id = ?
                """, (new_quantity, new_price, item_id))

                replicate_response = requests.put(
                    f"{BACKUP_URL}/replicate/{item_id}",
                    json={
                        "quantity": new_quantity,
                        "price": new_price
                    },
                    timeout=5
                )

                replicate_response.raise_for_status()

                conn.commit()

                print(
                    f"[REPLICATION SUCCESS] Book {item_id}",
                    flush=True
                )

            except (requests.RequestException, sqlite3.Error):

                conn.rollback()

                return jsonify({
                    "error": "Replication failed; "
                             "book reads remain blocked"
                }), 503

        # Notify frontend after both replicas are updated
        try:

            complete_response = requests.post(
                f"{FRONTEND_URL}/update-complete/{item_id}",
                timeout=5
            )

            complete_response.raise_for_status()

        except requests.RequestException:
            return jsonify({
                "error": "Update committed but notification failed"
            }), 503

        return jsonify({
            "message": "Book updated successfully",
            "item_id": item_id,
            "quantity": new_quantity,
            "price": new_price,
            "invalidation_ms": round(invalidation_ms, 3)
        }), 200


# Internal endpoint used only for database replication
@app.route("/replicate/<int:item_id>", methods=["PUT"])
def replicate(item_id):

    if CATALOG_ROLE != "backup":
        return jsonify({
            "error": "Replication target must be backup"
        }), 403

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400

    quantity = data.get("quantity")
    price = data.get("price")

    if type(quantity) is not int or quantity < 0:
        return jsonify({"error": "Invalid quantity"}), 400

    if type(price) not in (int, float) or price < 0:
        return jsonify({"error": "Invalid price"}), 400

    with write_lock:

        with closing(sqlite3.connect(DB_NAME)) as conn:

            cursor = conn.execute("""
                UPDATE books
                SET quantity = ?, price = ?
                WHERE id = ?
            """, (quantity, price, item_id))

            if cursor.rowcount == 0:
                return jsonify({
                    "error": "Book not found"
                }), 404

            conn.commit()

    print(
        f"[REPLICA UPDATED] Book {item_id}",
        flush=True
    )

    return jsonify({
        "message": "Replica updated successfully"
    }), 200


if __name__ == "__main__":
    init_db()

    app.run(
        host="0.0.0.0",
        port=5001,
        threaded=True
    )
