from typing import Any, Dict
import pandas as pd
from src.database_manager import DatabaseManager


class BasketAnalytics:
    """Computes KPIs, repeat-purchase behaviour, basket sizes, and trends."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def summary_kpis(self) -> Dict[str, Any]:
        conn = self.db.connection
        total_units = conn.execute("SELECT COALESCE(SUM(quantity), 0) FROM basket_items").fetchone()[0]
        unique_rows = conn.execute("SELECT COUNT(*) FROM basket_items").fetchone()[0]
        unique_members = conn.execute("SELECT COUNT(*) FROM members").fetchone()[0]
        unique_items = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        unique_baskets = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        date_bounds = conn.execute(
            "SELECT MIN(transaction_date), MAX(transaction_date) FROM transactions"
        ).fetchone()
        return {
            "total_units_purchased": int(total_units),
            "unique_basket_item_rows": int(unique_rows),
            "unique_members": int(unique_members),
            "unique_items": int(unique_items),
            "unique_baskets": int(unique_baskets),
            "date_start": date_bounds[0],
            "date_end": date_bounds[1],
        }

    def top_and_bottom_items(self, n: int = 10) -> Dict[str, pd.DataFrame]:
        top_df = pd.read_sql_query(
            """
            SELECT i.item_name,
                   SUM(b.quantity) AS total_units,
                   COUNT(DISTINCT b.transaction_id) AS basket_count
            FROM basket_items b
            JOIN items i ON b.item_id = i.item_id
            GROUP BY i.item_id
            ORDER BY total_units DESC, i.item_name ASC
            LIMIT ?
            """,
            self.db.connection,
            params=(n,),
        )
        bottom_df = pd.read_sql_query(
            """
            SELECT i.item_name,
                   SUM(b.quantity) AS total_units,
                   COUNT(DISTINCT b.transaction_id) AS basket_count
            FROM basket_items b
            JOIN items i ON b.item_id = i.item_id
            GROUP BY i.item_id
            ORDER BY total_units ASC, i.item_name ASC
            LIMIT ?
            """,
            self.db.connection,
            params=(n,),
        )
        return {"top": top_df, "bottom": bottom_df}

    def most_active_members(self, n: int = 10) -> pd.DataFrame:
        return pd.read_sql_query(
            """
            SELECT t.member_id,
                   COUNT(DISTINCT t.transaction_id) AS basket_count,
                   SUM(b.quantity) AS total_units
            FROM transactions t
            JOIN basket_items b ON t.transaction_id = b.transaction_id
            GROUP BY t.member_id
            ORDER BY total_units DESC, basket_count DESC
            LIMIT ?
            """,
            self.db.connection,
            params=(n,),
        )

    def repeat_purchase_summary(self, top_n: int = 10) -> Dict[str, Any]:
        conn = self.db.connection
        total_members = conn.execute("SELECT COUNT(*) FROM members").fetchone()[0]
        repeat_members = conn.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT member_id FROM transactions
                GROUP BY member_id HAVING COUNT(*) > 1
            )
            """
        ).fetchone()[0]

        top_repeat_items = pd.read_sql_query(
            """
            WITH member_item_trips AS (
                SELECT t.member_id, i.item_name, COUNT(DISTINCT t.transaction_id) AS trips
                FROM transactions t
                JOIN basket_items b ON t.transaction_id = b.transaction_id
                JOIN items i ON b.item_id = i.item_id
                GROUP BY t.member_id, i.item_id
                HAVING trips > 1
            )
            SELECT item_name, COUNT(*) AS repeat_buyers
            FROM member_item_trips
            GROUP BY item_name
            ORDER BY repeat_buyers DESC, item_name ASC
            LIMIT ?
            """,
            conn,
            params=(top_n,),
        )
        pct = round((repeat_members / total_members) * 100, 2) if total_members else 0.0
        return {
            "total_members": int(total_members),
            "repeat_members": int(repeat_members),
            "repeat_member_pct": pct,
            "top_repeat_items": top_repeat_items,
        }

    def basket_size_analysis(self) -> Dict[str, Any]:
        df = pd.read_sql_query(
            """
            SELECT transaction_id,
                   COUNT(item_id) AS distinct_items,
                   SUM(quantity) AS total_units
            FROM basket_items
            GROUP BY transaction_id
            """,
            self.db.connection,
        )
        return {
            "distinct_mean": round(float(df["distinct_items"].mean()), 2),
            "distinct_median": float(df["distinct_items"].median()),
            "distinct_max": int(df["distinct_items"].max()),
            "units_mean": round(float(df["total_units"].mean()), 2),
            "units_median": float(df["total_units"].median()),
            "units_std": round(float(df["total_units"].std()), 2),
            "units_max": int(df["total_units"].max()),
            "raw_df": df,
        }

    def monthly_activity(self) -> pd.DataFrame:
        return pd.read_sql_query(
            """
            SELECT strftime('%Y-%m', t.transaction_date) AS year_month,
                   COUNT(DISTINCT t.transaction_id) AS basket_count,
                   SUM(b.quantity) AS total_units
            FROM transactions t
            JOIN basket_items b ON t.transaction_id = b.transaction_id
            GROUP BY year_month
            ORDER BY year_month
            """,
            self.db.connection,
        )