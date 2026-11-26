import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, country TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY, name TEXT NOT NULL, unit_cents INTEGER NOT NULL,
    stock INTEGER NOT NULL, lead_days INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS quotes (
    id TEXT PRIMARY KEY, run_id TEXT NOT NULL UNIQUE,
    customer_id TEXT NOT NULL REFERENCES customers(id),
    sku TEXT NOT NULL REFERENCES products(sku), quantity INTEGER NOT NULL,
    unit_cents INTEGER NOT NULL, subtotal_cents INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected')),
    created_at TEXT NOT NULL, reviewed_at TEXT, reviewer TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, provider TEXT NOT NULL, status TEXT NOT NULL,
    elapsed_ms INTEGER NOT NULL, input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL, estimated_cost_usd REAL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, action TEXT NOT NULL,
    detail TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, content TEXT NOT NULL,
    embedding TEXT NOT NULL, embedding_model TEXT NOT NULL
);
"""


def now():
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path):
        self.path = Path(path).resolve()

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def init(self, data):
        with self.connect() as db:
            db.executescript(SCHEMA)
            customers = json.loads((data / "customers.json").read_text())
            products = json.loads((data / "catalog.json").read_text())
            db.executemany("INSERT OR IGNORE INTO customers VALUES (:id,:name,:country)", customers)
            db.executemany("INSERT OR IGNORE INTO products VALUES (:sku,:name,:unit_cents,:stock,:lead_days)", products)

    def customer(self, customer_id):
        return self._one("SELECT * FROM customers WHERE id=?", (customer_id,))

    def product(self, sku):
        return self._one("SELECT * FROM products WHERE sku=?", (sku,))

    def _one(self, query, args):
        with self.connect() as db:
            row = db.execute(query, args).fetchone()
            return dict(row) if row else None

    def draft(self, run_id, customer_id, sku, quantity):
        if type(quantity) is not int or not 1 <= quantity <= 10000:
            raise ValueError("Quantity must be an integer between 1 and 10000")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM quotes WHERE run_id=?", (run_id,)).fetchone()
            if existing:
                if (existing['customer_id'], existing['sku'], existing['quantity']) != (customer_id, sku, quantity):
                    raise ValueError("This request already has a different draft")
                return dict(existing)
            customer = db.execute("SELECT id FROM customers WHERE id=?", (customer_id,)).fetchone()
            product = db.execute("SELECT * FROM products WHERE sku=?", (sku,)).fetchone()
            if not customer or not product:
                raise ValueError("Unknown customer or product; manual review required")
            if quantity > product['stock']:
                raise ValueError("Insufficient stock; manual review required")
            quote_id = uuid4().hex[:16]
            price = product['unit_cents']
            db.execute("""INSERT INTO quotes (id,run_id,customer_id,sku,quantity,unit_cents,
                       subtotal_cents,status,created_at) VALUES (?,?,?,?,?,?,?,'pending',?)""",
                       (quote_id, run_id, customer_id, sku, quantity, price, price * quantity, now()))
            self._event(db, run_id, "draft_created", quote_id)
            return dict(db.execute("SELECT * FROM quotes WHERE id=?", (quote_id,)).fetchone())

    def review(self, quote_id, decision, reviewer):
        if decision not in {"approved", "rejected"} or not reviewer.strip():
            raise ValueError("Invalid review")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM quotes WHERE id=?", (quote_id,)).fetchone()
            if not row or row['status'] != 'pending':
                raise ValueError("Quote does not exist or is no longer pending")
            if decision == 'approved':
                product = db.execute("SELECT * FROM products WHERE sku=?", (row['sku'],)).fetchone()
                if product['stock'] < row['quantity'] or product['unit_cents'] != row['unit_cents']:
                    raise ValueError("Catalog changed; create a new draft")
            db.execute("UPDATE quotes SET status=?,reviewer=?,reviewed_at=? WHERE id=?",
                       (decision, reviewer, now(), quote_id))
            self._event(db, row['run_id'], decision, quote_id)
            return dict(db.execute("SELECT * FROM quotes WHERE id=?", (quote_id,)).fetchone())

    def quotes(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM quotes ORDER BY created_at DESC")]

    def quote_for_run(self, run_id):
        return self._one("SELECT * FROM quotes WHERE run_id=?", (run_id,))

    def _event(self, db, run_id, action, detail):
        db.execute("INSERT INTO events(run_id,action,detail,created_at) VALUES (?,?,?,?)",
                   (run_id, action, detail, now()))

    def event(self, run_id, action, detail):
        with self.connect() as db:
            self._event(db, run_id, action, detail)

    def record_run(self, run_id, provider, status, elapsed, usage, cost):
        with self.connect() as db:
            db.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?)",
                       (run_id, provider, status, elapsed, usage[0], usage[1], cost, now()))

    def metrics(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM runs ORDER BY created_at DESC")]
