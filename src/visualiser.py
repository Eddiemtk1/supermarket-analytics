from pathlib import Path
from typing import Dict, List
import matplotlib.pyplot as plt
import pandas as pd


class VisualisationService:
    """Generates publication-ready charts for supermarket basket analytics."""

    def __init__(self, output_dir: str = "outputs/charts") -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def plot_top_items(self, top_df: pd.DataFrame) -> str:
        fig, ax = plt.subplots(figsize=(9, 5))
        ordered = top_df.sort_values("total_units", ascending=True)
        ax.barh(ordered["item_name"], ordered["total_units"], color="#1f77b4")
        ax.set_title("Top 10 Most Frequently Purchased Items")
        ax.set_xlabel("Total Units Purchased")
        ax.set_ylabel("Item")
        plt.tight_layout()
        path = self.output_dir / "top_10_items.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return str(path)

    def plot_monthly_activity(self, monthly_df: pd.DataFrame) -> str:
        fig, ax = plt.subplots(figsize=(10, 4.5))
        ax.plot(monthly_df["year_month"], monthly_df["basket_count"], marker="o", color="#2ca02c")
        ax.set_title("Monthly Basket Activity (2014–2015)")
        ax.set_xlabel("Month")
        ax.set_ylabel("Number of Baskets")
        ax.tick_params(axis="x", rotation=45)
        ax.grid(True, linestyle="--", alpha=0.4)
        plt.tight_layout()
        path = self.output_dir / "monthly_basket_activity.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return str(path)

    def plot_basket_size_distribution(self, basket_sizes_df: pd.DataFrame) -> str:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        max_u = int(basket_sizes_df["total_units"].max())
        bins = range(1, max_u + 2)
        ax.hist(basket_sizes_df["total_units"], bins=bins, align="left", rwidth=0.8, color="#ff7f0e")
        ax.set_title("Basket Size Distribution (Total Units per Basket)")
        ax.set_xlabel("Units per Basket")
        ax.set_ylabel("Number of Baskets")
        ax.set_xticks(range(1, max_u + 1))
        plt.tight_layout()
        path = self.output_dir / "basket_size_distribution.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return str(path)

    def plot_count_vs_lift(
        self, target_item: str, by_count: List[Dict], by_lift: List[Dict]
    ) -> str:
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))

        cnt_df = pd.DataFrame(by_count)
        axes[0].barh(cnt_df["item"][::-1], cnt_df["lift"][::-1], color="#d62728")
        axes[0].axvline(1.0, color="black", linestyle="--", linewidth=1)
        axes[0].set_title(f"Top Co-Purchased with '{target_item}' (by Count)")
        axes[0].set_xlabel("Lift (< 1 = Below Independent Baseline)")

        lift_df = pd.DataFrame(by_lift)
        axes[1].barh(lift_df["item"][::-1], lift_df["lift"][::-1], color="#17becf")
        axes[1].axvline(1.0, color="black", linestyle="--", linewidth=1)
        axes[1].set_title(f"Top Affinities with '{target_item}' (Lift, min_co >= 10)")
        axes[1].set_xlabel("Lift (> 1 = Genuine Positive Affinity)")

        plt.tight_layout()
        path = self.output_dir / f"count_vs_lift_{target_item.replace(' ', '_')}.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return str(path)