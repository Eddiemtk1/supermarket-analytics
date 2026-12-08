from pathlib import Path
from typing import Dict
import pandas as pd


class ReportExporter:
    """Exports cleaned datasets, filtered query results, and analytical summaries."""

    def __init__(self, export_dir: str = "outputs/exports") -> None:
        self.export_dir = Path(export_dir)
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def export_csv(self, df: pd.DataFrame, filename: str) -> str:
        path = self.export_dir / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(path, index=False)
        return str(path)

    def export_excel_report(self, sheets: Dict[str, pd.DataFrame], filename: str) -> str:
        path = self.export_dir / filename
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for name, df in sheets.items():
                df.to_excel(writer, sheet_name=name[:31], index=False)
        return str(path)