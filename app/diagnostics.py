import json
import logging
from datetime import UTC, datetime


class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
            **getattr(record, "fields", {}),
        })


def configure_logging(level: str):
    logger = logging.getLogger("clippings")
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.handlers[:] = [handler]
    logger.setLevel(level)
    logger.propagate = False


class IntakeError(Exception):
    def __init__(self, code: str, message: str, status: int, **details):
        super().__init__(message)
        self.code, self.status, self.details = code, status, details
