import json
from pathlib import Path
from src.ui import UserInterface


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    config_path = base_dir / "config.json"
    with config_path.open("r", encoding="utf-8") as f:
        config = json.load(f)
    for key in ("csv_path", "db_path", "cleaned_csv_path", "export_dir", "charts_dir", "log_path"):
        if key in config and not Path(config[key]).is_absolute():
            config[key] = str(base_dir / config[key])
    app = UserInterface(config)
    app.run()


if __name__ == "__main__":
    main()