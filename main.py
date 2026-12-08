import json
from pathlib import Path
from src.ui import UserInterface


def main() -> None:
    config_path = Path("config.json")
    with config_path.open("r", encoding="utf-8") as f:
        config = json.load(f)
    app = UserInterface(config)
    app.run()


if __name__ == "__main__":
    main()