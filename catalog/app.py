from flask import Flask, jsonify, request
import sqlite3

app = Flask(__name__)

DB_NAME = "/app/data/catalog.db"


def init_db():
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
         "undergraduate school", 12, 30)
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

    conn = sqlite3.connect(DB_NAME, timeout=15)

    cursor = conn.execute("""
        UPDATE books
        SET quantity = quantity + ?,
            price = COALESCE(?, price)
        WHERE id = ? AND quantity + ? >= 0
    """, (change, price, item_id, change))

    if cursor.rowcount == 0:
        exists = conn.execute(
            "SELECT 1 FROM books WHERE id = ?",
            (item_id,)
        ).fetchone()

        conn.close()

        if not exists:
            return jsonify({"error": "Book not found"}), 404

        return jsonify({"error": "Insufficient stock"}), 409

    conn.commit()
    conn.close()

    return jsonify({"message": "Book updated successfully"})

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5001)
