import re
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
from src.database_manager import DatabaseManager


class BasketRepository:
    """Encapsulates all parameterised SQL CRUD, filtering, and diagnostics."""

    _FORBIDDEN_SQL = re.compile(
        r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|PRAGMA|VACUUM)\b",
        re.IGNORECASE,
    )

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def bulk_load(self, cleaned_df: pd.DataFrame, replace_existing: bool = True) -> int:
        if replace_existing:
            self.db.reset_database()

        with self.db.transaction() as conn:
            conn.executemany(
                "INSERT OR IGNORE INTO members (member_id) VALUES (?)",
                [(int(m),) for m in cleaned_df["member_id"].unique()],
            )
            conn.executemany(
                "INSERT OR IGNORE INTO items (item_name) VALUES (?)",
                [(str(i),) for i in cleaned_df["item_name"].unique()],
            )
            item_map = {
                row["item_name"]: row["item_id"]
                for row in conn.execute("SELECT item_id, item_name FROM items")
            }
            tx_df = cleaned_df[["transaction_id", "member_id", "transaction_date"]].drop_duplicates()
            conn.executemany(
                """
                INSERT OR IGNORE INTO transactions (transaction_id, member_id, transaction_date)
                VALUES (?, ?, ?)
                """,
                list(tx_df.itertuples(index=False, name=None)),
            )
            bi_rows = [
                (r.transaction_id, item_map[r.item_name], int(r.quantity))
                for r in cleaned_df.itertuples(index=False)
            ]
            conn.executemany(
                """
                INSERT INTO basket_items (transaction_id, item_id, quantity)
                VALUES (?, ?, ?)
                ON CONFLICT(transaction_id, item_id)
                DO UPDATE SET quantity = quantity + excluded.quantity
                """,
                bi_rows,
            )
        return len(cleaned_df)

    # --- CRUD Operations ---

    def add_basket_item(
        self, member_id: int, transaction_date: str, item_name: str, quantity: int = 1
    ) -> str:
        clean_item = item_name.strip().lower()
        if not clean_item:
            raise ValueError("Item name cannot be empty.")
        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero.")

        tx_id = f"{member_id}_{transaction_date}"
        with self.db.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO members (member_id) VALUES (?)", (member_id,))
            conn.execute("INSERT OR IGNORE INTO items (item_name) VALUES (?)", (clean_item,))
            item_id = conn.execute(
                "SELECT item_id FROM items WHERE item_name = ?", (clean_item,)
            ).fetchone()["item_id"]
            conn.execute(
                """
                INSERT OR IGNORE INTO transactions (transaction_id, member_id, transaction_date)
                VALUES (?, ?, ?)
                """,
                (tx_id, member_id, transaction_date),
            )
            conn.execute(
                """
                INSERT INTO basket_items (transaction_id, item_id, quantity)
                VALUES (?, ?, ?)
                ON CONFLICT(transaction_id, item_id)
                DO UPDATE SET quantity = quantity + excluded.quantity
                """,
                (tx_id, item_id, quantity),
            )
        return tx_id

    def update_item_quantity(self, transaction_id: str, item_name: str, new_quantity: int) -> bool:
        if new_quantity <= 0:
            raise ValueError("New quantity must be greater than zero.")
        clean_item = item_name.strip().lower()
        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                UPDATE basket_items
                SET quantity = ?
                WHERE transaction_id = ?
                  AND item_id = (SELECT item_id FROM items WHERE item_name = ?)
                """,
                (new_quantity, transaction_id, clean_item),
            )
            return cur.rowcount > 0

    def delete_basket_item(self, transaction_id: str, item_name: str) -> bool:
        clean_item = item_name.strip().lower()
        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                DELETE FROM basket_items
                WHERE transaction_id = ?
                  AND item_id = (SELECT item_id FROM items WHERE item_name = ?)
                """,
                (transaction_id, clean_item),
            )
            if cur.rowcount > 0:
                remaining = conn.execute(
                    "SELECT COUNT(*) FROM basket_items WHERE transaction_id = ?",
                    (transaction_id,),
                ).fetchone()[0]
                if remaining == 0:
                    conn.execute(
                        "DELETE FROM transactions WHERE transaction_id = ?", (transaction_id,)
                    )
                return True
            return False

    def delete_transaction(self, transaction_id: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "DELETE FROM transactions WHERE transaction_id = ?", (transaction_id,)
            )
            return cur.rowcount > 0

    # --- Filtering & Queries ---

    def filter_records(
        self,
        member_id: Optional[int] = None,
        item_name: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        year: Optional[int] = None,
        month: Optional[int] = None,
        min_basket_size: Optional[int] = None,
        max_basket_size: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> pd.DataFrame:
        sql = """
        WITH basket_sizes AS (
            SELECT transaction_id,
                   COUNT(item_id) AS distinct_items,
                   SUM(quantity) AS total_units
            FROM basket_items
            GROUP BY transaction_id
        )
        SELECT t.transaction_id,
               t.member_id,
               t.transaction_date,
               i.item_name,
               b.quantity,
               bs.distinct_items,
               bs.total_units
        FROM basket_items b
        JOIN transactions t ON b.transaction_id = t.transaction_id
        JOIN items i ON b.item_id = i.item_id
        JOIN basket_sizes bs ON b.transaction_id = bs.transaction_id
        WHERE 1 = 1
        """
        params: List[Any] = []

        if member_id is not None:
            sql += " AND t.member_id = ?"
            params.append(member_id)
        if item_name:
            sql += " AND i.item_name LIKE ?"
            params.append(f"%{item_name.strip().lower()}%")
        if start_date:
            sql += " AND t.transaction_date >= ?"
            params.append(start_date)
        if end_date:
            sql += " AND t.transaction_date <= ?"
            params.append(end_date)
        if year is not None:
            sql += " AND strftime('%Y', t.transaction_date) = ?"
            params.append(f"{year:04d}")
        if month is not None:
            sql += " AND strftime('%m', t.transaction_date) = ?"
            params.append(f"{month:02d}")
        if min_basket_size is not None:
            sql += " AND bs.total_units >= ?"
            params.append(min_basket_size)
        if max_basket_size is not None:
            sql += " AND bs.total_units <= ?"
            params.append(max_basket_size)

        sql += " ORDER BY t.transaction_date, t.member_id, i.item_name"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)

        return pd.read_sql_query(sql, self.db.connection, params=params)

    def get_all_baskets(self) -> List[List[str]]:
        rows = self.db.connection.execute(
            """
            SELECT b.transaction_id, i.item_name
            FROM basket_items b
            JOIN items i ON b.item_id = i.item_id
            ORDER BY b.transaction_id
            """
        ).fetchall()
        baskets: Dict[str, List[str]] = {}
        for r in rows:
            baskets.setdefault(r["transaction_id"], []).append(r["item_name"])
        return list(baskets.values())

    def sql_top_cooccurring_pairs(self, limit: int = 10) -> List[Tuple[str, str, int]]:
        """SQL self-join query to cross-check Python ItemCoOccurrenceGraph counts."""
        rows = self.db.connection.execute(
            """
            SELECT CASE WHEN i1.item_name < i2.item_name THEN i1.item_name ELSE i2.item_name END AS item_a,
                   CASE WHEN i1.item_name < i2.item_name THEN i2.item_name ELSE i1.item_name END AS item_b,
                   COUNT(*) AS co_baskets
            FROM basket_items b1
            JOIN basket_items b2
              ON b1.transaction_id = b2.transaction_id
             AND b1.item_id < b2.item_id
            JOIN items i1 ON b1.item_id = i1.item_id
            JOIN items i2 ON b2.item_id = i2.item_id
            GROUP BY b1.item_id, b2.item_id
            ORDER BY co_baskets DESC, item_a ASC, item_b ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [(r["item_a"], r["item_b"], int(r["co_baskets"])) for r in rows]

    def run_select_query(self, query: str) -> pd.DataFrame:
        cleaned = query.strip().rstrip(";")
        if not cleaned.upper().startswith(("SELECT", "WITH")):
            raise ValueError("Only read-only SELECT/WITH queries are permitted.")
        if ";" in cleaned or self._FORBIDDEN_SQL.search(cleaned):
            raise ValueError("Query contains forbidden SQL keywords or multiple statements.")
        return pd.read_sql_query(cleaned, self.db.connection)

    def explain_query_plan(self, query: str, params: Tuple[Any, ...] = ()) -> List[str]:
        rows = self.db.connection.execute(f"EXPLAIN QUERY PLAN {query}", params).fetchall()
        return [r["detail"] for r in rows]