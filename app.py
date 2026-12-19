import os
import sqlite3
from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))
FRONTEND_DIR = os.path.join(PROJECT_ROOT, "frontend")
DB_PATH = os.path.join(BASE_DIR, "inventory.db")

app = Flask(__name__)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            sku TEXT UNIQUE NOT NULL,
            category TEXT NOT NULL DEFAULT 'General',
            quantity INTEGER NOT NULL DEFAULT 0,
            min_stock INTEGER NOT NULL DEFAULT 5,
            unit_price REAL NOT NULL DEFAULT 0.0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    conn.close()


@app.route("/")
def serve_index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.get("/api/items")
def list_items():
    search = request.args.get("search", "").strip().lower()
    low_stock_only = request.args.get("low_stock", "").lower() == "true"

    conn = get_db()
    rows = conn.execute("SELECT * FROM items ORDER BY id DESC").fetchall()
    conn.close()

    items = [dict(r) for r in rows]
    if search:
        items = [
            i
            for i in items
            if search in i["name"].lower()
            or search in i["sku"].lower()
            or search in i["category"].lower()
        ]
    if low_stock_only:
        items = [i for i in items if i["quantity"] <= i["min_stock"]]

    total_items = len(rows)
    total_units = sum(r["quantity"] for r in rows)
    total_value = round(sum(r["quantity"] * r["unit_price"] for r in rows), 2)
    low_stock_count = sum(1 for r in rows if r["quantity"] <= r["min_stock"])

    return jsonify(
        {
            "items": items,
            "summary": {
                "total_items": total_items,
                "total_units": total_units,
                "total_value": total_value,
                "low_stock_count": low_stock_count,
            },
        }
    )


@app.post("/api/items")
def create_item():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    sku = str(data.get("sku", "")).strip()
    category = str(data.get("category", "General")).strip() or "General"

    if not name or not sku:
        return jsonify({"error": "Item name and SKU are required."}), 400

    try:
        quantity = int(data.get("quantity", 0))
        min_stock = int(data.get("min_stock", 5))
        unit_price = float(data.get("unit_price", 0.0))
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid numeric values."}), 400

    conn = get_db()
    try:
        cur = conn.execute(
            """
            INSERT INTO items (name, sku, category, quantity, min_stock, unit_price)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, sku, category, quantity, min_stock, unit_price),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM items WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return jsonify(dict(row)), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "SKU already exists."}), 409
    finally:
        conn.close()


@app.put("/api/items/<int:item_id>")
def update_item(item_id):
    data = request.get_json(silent=True) or {}
    conn = get_db()
    existing = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Item not found."}), 404

    name = str(data.get("name", existing["name"])).strip()
    sku = str(data.get("sku", existing["sku"])).strip()
    category = str(data.get("category", existing["category"])).strip() or "General"

    try:
        quantity = int(data.get("quantity", existing["quantity"]))
        min_stock = int(data.get("min_stock", existing["min_stock"]))
        unit_price = float(data.get("unit_price", existing["unit_price"]))
    except (ValueError, TypeError):
        conn.close()
        return jsonify({"error": "Invalid numeric values."}), 400

    try:
        conn.execute(
            """
            UPDATE items
            SET name = ?, sku = ?, category = ?, quantity = ?, min_stock = ?, unit_price = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (name, sku, category, quantity, min_stock, unit_price, item_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        return jsonify(dict(row))
    except sqlite3.IntegrityError:
        return jsonify({"error": "SKU already exists."}), 409
    finally:
        conn.close()


@app.delete("/api/items/<int:item_id>")
def delete_item(item_id):
    conn = get_db()
    cur = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        return jsonify({"error": "Item not found."}), 404
    return jsonify({"deleted": True, "id": item_id})


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)