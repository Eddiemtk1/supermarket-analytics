from pathlib import Path
from typing import Dict, Any
from src.algorithms import ItemCoOccurrenceGraph
from src.analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.data_cleaner import DataCleaner
from src.data_loader import DataLoader
from src.database_manager import DatabaseManager
from src.exporter import ReportExporter
from src.logger import ActivityLogger
from src.visualiser import VisualisationService


class UserInterface:
    """Interactive command-line interface orchestrating all system modules."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.logger = ActivityLogger(config["log_path"])
        self.loader = DataLoader()
        self.cleaner = DataCleaner()
        self.db = DatabaseManager(config["db_path"])
        self.db.initialise_schema()
        self.repo = BasketRepository(self.db)
        self.analytics = BasketAnalytics(self.db)
        self.graph = ItemCoOccurrenceGraph()
        self.visualiser = VisualisationService(config["charts_dir"])
        self.exporter = ReportExporter(config["export_dir"])

    def _refresh_graph(self) -> None:
        self.graph.build_from_baskets(self.repo.get_all_baskets())

    def load_and_ingest(self) -> None:
        raw_df = self.loader.load_csv(self.config["csv_path"])
        cleaned_df, summary = self.cleaner.clean(raw_df)
        self.repo.bulk_load(cleaned_df, replace_existing=True)

        cleaned_path = Path(self.config["cleaned_csv_path"])
        cleaned_path.parent.mkdir(parents=True, exist_ok=True)
        cleaned_df.to_csv(cleaned_path, index=False)

        self._refresh_graph()
        self.logger.info(f"Loaded {summary.raw_rows} raw rows -> {summary.unique_basket_item_rows} unique rows.")
        print(
            f"\n[OK] Loaded {summary.raw_rows:,} raw rows -> {summary.unique_basket_item_rows:,} unique rows "
            f"({summary.unique_baskets:,} baskets, {summary.unique_members:,} members, {summary.unique_items} items)."
        )
        print(
            f"     Normalised {summary.inconsistent_item_rows} inconsistent item rows: "
            f"{summary.inconsistent_raw_values}"
        )
        print(f"     Aggregated {summary.exact_duplicate_rows} exact duplicates (max qty={summary.max_item_quantity}).")

    def show_analytics(self) -> None:
        kpis = self.analytics.summary_kpis()
        sizes = self.analytics.basket_size_analysis()
        repeat = self.analytics.repeat_purchase_summary(top_n=5)
        items = self.analytics.top_and_bottom_items(n=5)

        print("\n--- Summary KPIs ---")
        for k, v in kpis.items():
            print(f"  {k}: {v}")
        print(
            f"\nBasket Size -> Distinct: mean={sizes['distinct_mean']}, max={sizes['distinct_max']} | "
            f"Units: mean={sizes['units_mean']}, median={sizes['units_median']}, max={sizes['units_max']}"
        )
        print(
            f"Repeat Members: {repeat['repeat_members']}/{repeat['total_members']} "
            f"({repeat['repeat_member_pct']}%)"
        )
        print("\nTop 5 Items:\n", items["top"].to_string(index=False))
        print("\nBottom 5 Items:\n", items["bottom"].to_string(index=False))
        print("\nTop 5 Repeat-Purchase Items:\n", repeat["top_repeat_items"].to_string(index=False))
        self.logger.info("Viewed summary analytics.")

    def filter_menu(self) -> None:
        member = input("Member ID (blank to skip): ").strip()
        item = input("Item contains (blank to skip): ").strip()
        year = input("Year YYYY (blank to skip): ").strip()
        month = input("Month 1-12 (blank to skip): ").strip()
        min_sz = input("Min basket size in units (blank to skip): ").strip()

        df = self.repo.filter_records(
            member_id=int(member) if member else None,
            item_name=item or None,
            year=int(year) if year else None,
            month=int(month) if month else None,
            min_basket_size=int(min_sz) if min_sz else None,
        )
        print(f"\nMatched {len(df)} rows. Showing first 15:")
        print(df.head(15).to_string(index=False))
        if input("Export filtered results to CSV? (y/n): ").strip().lower() == "y":
            out = self.exporter.export_csv(df, "filtered_baskets.csv")
            print(f"[OK] Exported to {out}")
        self.logger.info(f"Filtered records: {len(df)} matched.")

    def crud_menu(self) -> None:
        print("\n1. Add item to basket | 2. Update quantity | 3. Delete item | 4. Delete transaction")
        choice = input("Select CRUD action: ").strip()
        if choice == "1":
            m = int(input("Member ID: "))
            d = input("Date (YYYY-MM-DD): ").strip()
            it = input("Item name: ").strip()
            q = int(input("Quantity: "))
            tx = self.repo.add_basket_item(m, d, it, q)
            print(f"[OK] Added to transaction {tx}")
        elif choice == "2":
            tx = input("Transaction ID: ").strip()
            it = input("Item name: ").strip()
            q = int(input("New quantity: "))
            ok = self.repo.update_item_quantity(tx, it, q)
            print("[OK] Updated." if ok else "[WARN] Record not found.")
        elif choice == "3":
            tx = input("Transaction ID: ").strip()
            it = input("Item name: ").strip()
            ok = self.repo.delete_basket_item(tx, it)
            print("[OK] Deleted." if ok else "[WARN] Record not found.")
        elif choice == "4":
            tx = input("Transaction ID: ").strip()
            ok = self.repo.delete_transaction(tx)
            print("[OK] Transaction deleted." if ok else "[WARN] Transaction not found.")
        self._refresh_graph()
        self.logger.info(f"Executed CRUD action {choice}.")

    def graph_menu(self) -> None:
        if self.graph.total_baskets == 0:
            self._refresh_graph()
        item = input("Enter target item (default 'whole milk'): ").strip() or "whole milk"
        k = self.config["default_top_k"]
        min_co = self.config["min_co_baskets"]

        print(f"\nGraph Stats: V={self.graph.num_nodes} nodes, E={self.graph.num_edges} edges")
        print(f"\nTop {k} by Raw Co-Occurrence for '{item}':")
        for row in self.graph.recommend_by_count(item, k=k):
            print(" ", row)
        print(f"\nTop {k} by Lift (min_co_baskets >= {min_co}) for '{item}':")
        for row in self.graph.recommend_by_lift(item, k=k, min_co_baskets=min_co):
            print(" ", row)

        # Cross-check Python Graph vs SQL Self-Join
        graph_top5 = self.graph.top_k_pairs(5)
        sql_top5 = self.repo.sql_top_cooccurring_pairs(5)
        print("\nSQL Self-Join vs Graph Top-5 Parity:", graph_top5 == sql_top5)
        self.logger.info(f"Ran graph recommendations for '{item}'.")

    def sql_console(self) -> None:
        plan = self.repo.explain_query_plan(
            "SELECT * FROM transactions WHERE member_id = ?", (3180,)
        )
        print("\nIndex Verification (EXPLAIN QUERY PLAN):", plan)
        query = input("Enter SELECT query (blank to skip): ").strip()
        if query:
            df = self.repo.run_select_query(query)
            print(df.head(20).to_string(index=False))
            self.logger.info("Executed custom SELECT query.")

    def generate_charts(self) -> None:
        if self.graph.total_baskets == 0:
            self._refresh_graph()
        p1 = self.visualiser.plot_top_items(self.analytics.top_and_bottom_items(10)["top"])
        p2 = self.visualiser.plot_monthly_activity(self.analytics.monthly_activity())
        p3 = self.visualiser.plot_basket_size_distribution(self.analytics.basket_size_analysis()["raw_df"])
        p4 = self.visualiser.plot_count_vs_lift(
            "whole milk",
            self.graph.recommend_by_count("whole milk", 5),
            self.graph.recommend_by_lift("whole milk", 5, self.config["min_co_baskets"]),
        )
        print(f"\n[OK] Saved charts:\n  {p1}\n  {p2}\n  {p3}\n  {p4}")
        self.logger.info("Generated 4 analytics charts.")

    def run(self) -> None:
        menu = {
            "1": ("Load / Refresh Dataset", self.load_and_ingest),
            "2": ("View Analytics & Repeat Purchases", self.show_analytics),
            "3": ("Filter Basket Data & Export CSV", self.filter_menu),
            "4": ("CRUD Operations", self.crud_menu),
            "5": ("Graph Recommendations (Count vs Lift) & SQL Parity", self.graph_menu),
            "6": ("SQL Console & EXPLAIN QUERY PLAN", self.sql_console),
            "7": ("Generate Visualisations (4 Charts)", self.generate_charts),
        }
        try:
            while True:
                print("\n=== Supermarket Basket Analytics System ===")
                for key, (label, _) in menu.items():
                    print(f"  {key}. {label}")
                print("  0. Exit")
                choice = input("Select option: ").strip()
                if choice == "0":
                    break
                if choice in menu:
                    try:
                        menu[choice][1]()
                    except Exception as exc:
                        print(f"[ERROR] {exc}")
                        self.logger.error(str(exc))
                else:
                    print("[WARN] Invalid menu selection.")
        finally:
            self.db.close()