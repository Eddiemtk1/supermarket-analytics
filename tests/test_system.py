import sqlite3
import unittest
import pandas as pd
from src.algorithms import ItemCoOccurrenceGraph, TopKHeap
from src.analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.data_cleaner import DataCleaner
from src.database_manager import DatabaseManager


class TestSupermarketSystem(unittest.TestCase):
    def setUp(self) -> None:
        self.db = DatabaseManager(":memory:")
        self.db.initialise_schema()
        self.repo = BasketRepository(self.db)
        self.analytics = BasketAnalytics(self.db)
        self.cleaner = DataCleaner()

        sample = pd.DataFrame(
            [
                {"Member_number": 1001, "Date": "21-07-2015", "itemDescription": "Whole Milk"},
                {"Member_number": 1001, "Date": "21-07-2015", "itemDescription": "whole milk"},
                {"Member_number": 1001, "Date": "21-07-2015", "itemDescription": "cream cheese "},
                {"Member_number": 1001, "Date": "22-07-2015", "itemDescription": "whole milk"},
                {"Member_number": 1002, "Date": "21-07-2015", "itemDescription": "soda"},
                {"Member_number": 1002, "Date": "21-07-2015", "itemDescription": "rolls/buns"},
            ]
        )
        self.cleaned_df, self.summary = self.cleaner.clean(sample)
        self.repo.bulk_load(self.cleaned_df)

    def tearDown(self) -> None:
        self.db.close()

    def test_cleaning_normalisation_and_duplicates(self) -> None:
        self.assertEqual(self.summary.inconsistent_item_rows, 2)
        self.assertEqual(self.summary.exact_duplicate_rows, 1)
        self.assertEqual(self.summary.unique_basket_item_rows, 5)
        self.assertEqual(self.summary.max_item_quantity, 2)

    def test_cleaning_slash_date_format(self) -> None:
        df = pd.DataFrame(
            [{"Member_number": 1001, "Date": "21/07/2015", "itemDescription": "whole milk"}]
        )
        cleaned, summary = self.cleaner.clean(df)
        self.assertEqual(summary.invalid_dates_dropped, 0)
        self.assertEqual(summary.unique_basket_item_rows, 1)
        self.assertEqual(cleaned.iloc[0]["transaction_date"], "2015-07-21")

    def test_memory_db_persistence_and_index_plan(self) -> None:
        plan = self.repo.explain_query_plan(
            "SELECT * FROM transactions WHERE member_id = ?", (1001,)
        )
        self.assertTrue(any("idx_tx_member" in step for step in plan))

    def test_date_check_constraint_rejects_invalid_dates(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.add_basket_item(1001, "2015-02-30", "yogurt", 1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.add_basket_item(1001, "21-07-2015", "yogurt", 1)

    def test_item_on_delete_restrict(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.transaction() as conn:
                conn.execute("DELETE FROM items WHERE item_name = 'whole milk'")

    def test_crud_and_select_only_guard(self) -> None:
        tx = self.repo.add_basket_item(1003, "2015-08-01", "yogurt", 2)
        self.assertTrue(self.repo.update_item_quantity(tx, "yogurt", 5))
        self.assertTrue(self.repo.delete_basket_item(tx, "yogurt"))
        with self.assertRaises(ValueError):
            self.repo.run_select_query("DELETE FROM transactions")

    def test_topk_heap_and_graph_sql_parity(self) -> None:
        heap = TopKHeap(2)
        for score, name in [(3, "a"), (10, "b"), (7, "c"), (1, "d")]:
            heap.push(score, name)
        self.assertEqual(heap.get_sorted(), [("b", 10), ("c", 7)])

        graph = ItemCoOccurrenceGraph()
        graph.build_from_baskets(self.repo.get_all_baskets())
        self.assertEqual(graph.top_k_pairs(5), self.repo.sql_top_cooccurring_pairs(5))

    def test_repeat_purchase_metrics(self) -> None:
        rep = self.analytics.repeat_purchase_summary()
        self.assertEqual(rep["repeat_members"], 1)
        self.assertEqual(rep["total_members"], 2)


if __name__ == "__main__":
    unittest.main()