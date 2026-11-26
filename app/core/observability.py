import json
import logging
import traceback
from datetime import UTC, datetime

from prometheus_client import CollectorRegistry, Histogram


class JsonFormatter(logging.Formatter):
    def __init__(self, environment: str) -> None:
        super().__init__()
        self.environment = environment

    def format(self, record: logging.LogRecord) -> str:
        event = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "service": "url-shortner",
            "environment": self.environment,
            "event": record.getMessage(),
            "request_id": getattr(record, "request_id", None),
            "trace_id": getattr(record, "trace_id", None),
            "error_code": getattr(record, "error_code", None),
        }
        if record.exc_info:
            kind, _, frames = record.exc_info
            event["exception_type"] = kind.__name__ if kind else None
            event["stack"] = [
                {"file": frame.filename, "line": frame.lineno, "function": frame.name}
                for frame in traceback.extract_tb(frames)
            ]
        return json.dumps(event)


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.http_duration = Histogram(
            "url_shortner_http_request_duration_seconds",
            "HTTP request duration",
            ["status"],
            registry=self.registry,
        )
        self.database_duration = Histogram(
            "url_shortner_database_statement_duration_seconds",
            "Database statement duration",
            ["outcome"],
            registry=self.registry,
        )
