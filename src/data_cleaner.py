from dataclasses import dataclass, field
from typing import List, Tuple
import pandas as pd


@dataclass
class CleaningSummary:
    raw_rows: int
    missing_rows_dropped: int
    invalid_dates_dropped: int
    inconsistent_item_rows: int
    inconsistent_raw_values: List[str] = field(default_factory=list)
    exact_duplicate_rows: int = 0
    unique_basket_item_rows: int = 0
    unique_members: int = 0
    unique_items: int = 0
    unique_baskets: int = 0
    max_item_quantity: int = 0


class DataCleaner:
    """Cleans, standardises, and aggregates raw supermarket basket records."""

    def clean(self, raw_df: pd.DataFrame) -> Tuple[pd.DataFrame, CleaningSummary]:
        df = raw_df.copy()
        raw_rows = len(df)

        # 1. Missing values
        missing_mask = df[["Member_number", "Date", "itemDescription"]].isnull().any(axis=1)
        missing_dropped = int(missing_mask.sum())
        df = df.loc[~missing_mask].copy()

        # 2. Validate member IDs
        df["member_id"] = pd.to_numeric(df["Member_number"], errors="coerce")
        df = df.dropna(subset=["member_id"]).copy()
        df["member_id"] = df["member_id"].astype(int)

        # 3. Parse DD-MM-YYYY or DD/MM/YYYY dates into ISO-8601 (YYYY-MM-DD)
        date_str = df["Date"].astype(str).str.strip()
        parsed_dates = pd.to_datetime(date_str, format="%d-%m-%Y", errors="coerce").fillna(
            pd.to_datetime(date_str, format="%d/%m/%Y", errors="coerce")
        )
        invalid_dates = int(parsed_dates.isnull().sum())
        df = df.loc[parsed_dates.notnull()].copy()
        df["transaction_date"] = parsed_dates.loc[parsed_dates.notnull()].dt.strftime("%Y-%m-%d")

        # 4. Standardise item names (whitespace + lowercase) and audit affected rows
        raw_items = df["itemDescription"].astype(str)
        clean_items = raw_items.str.strip().str.lower()
        inconsistent_mask = raw_items != clean_items
        inconsistent_rows = int(inconsistent_mask.sum())
        inconsistent_values = sorted(raw_items.loc[inconsistent_mask].unique().tolist())
        df["item_name"] = clean_items
        df = df.loc[df["item_name"] != ""].copy()

        # 5. Synthesise deterministic basket/transaction identifier
        df["transaction_id"] = df["member_id"].astype(str) + "_" + df["transaction_date"]

        # 6. Aggregate exact duplicates into unit quantity rather than dropping volume
        exact_duplicates = int(
            df.duplicated(subset=["transaction_id", "item_name"]).sum()
        )
        cleaned = (
            df.groupby(["transaction_id", "member_id", "transaction_date", "item_name"], as_index=False)
            .size()
            .rename(columns={"size": "quantity"})
            .sort_values(["transaction_date", "member_id", "item_name"])
            .reset_index(drop=True)
        )

        summary = CleaningSummary(
            raw_rows=raw_rows,
            missing_rows_dropped=missing_dropped,
            invalid_dates_dropped=invalid_dates,
            inconsistent_item_rows=inconsistent_rows,
            inconsistent_raw_values=inconsistent_values,
            exact_duplicate_rows=exact_duplicates,
            unique_basket_item_rows=len(cleaned),
            unique_members=int(cleaned["member_id"].nunique()),
            unique_items=int(cleaned["item_name"].nunique()),
            unique_baskets=int(cleaned["transaction_id"].nunique()),
            max_item_quantity=int(cleaned["quantity"].max()) if not cleaned.empty else 0,
        )
        return cleaned, summary