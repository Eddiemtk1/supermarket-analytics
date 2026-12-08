import logging
from pathlib import Path


class ActivityLogger:
    """Configures and exposes file-based audit logging for user actions."""

    def __init__(self, log_path: str = "outputs/activity.log") -> None:
        Path(log_path).parent.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger("SupermarketAnalytics")
        self.logger.setLevel(logging.INFO)

        if not self.logger.handlers:
            handler = logging.FileHandler(log_path, encoding="utf-8")
            formatter = logging.Formatter(
                "%(asctime)s | %(levelname)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

    def info(self, message: str) -> None:
        self.logger.info(message)

    def warning(self, message: str) -> None:
        self.logger.warning(message)

    def error(self, message: str) -> None:
        self.logger.error(message)