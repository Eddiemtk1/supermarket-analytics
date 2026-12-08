from pathlib import Path
from typing import Set
import pandas as pd


class DataLoader:
    """Loads supermarket basket CSV files and validates required columns."""

    REQUIRED_COLUMNS: Set[str] = {"Member_number", "Date", "itemDescription"}

    def load_csv(self, csv_path: str) -> pd.DataFrame:
        path = Path(csv_path)
        if not path.exists():
            raise FileNotFoundError(f"Dataset file not found: {csv_path}")

        df = pd.read_csv(path)
        missing = self.REQUIRED_COLUMNS - set(df.columns)
        if missing:
            raise ValueError(f"Missing required column(s): {sorted(missing)}")

        if df.empty:
            raise ValueError("Loaded CSV file contains zero rows.")

        return df