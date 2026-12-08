"""Secret-safe structured logging configuration."""

import json
import logging
import re
from datetime import UTC, datetime

SECRET_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"(X-API-Key['\":=\s]+)[A-Za-z0-9\-._~+/]{4,}", re.IGNORECASE),
    re.compile(r"(AIza[0-9A-Za-z\-_]{10,})"),
    re.compile(r"((?:gemini|operator|admin)[_-]?(?:api[_-]?)?key['\":=\s]+)[^\s,;\"']+", re.IGNORECASE),
    re.compile(r"-----BEGIN PRIVATE KEY-----[\s\S]*?-----END PRIVATE KEY-----"),
    re.compile(r'("private_key"\s*:\s*")[^"]+(?=")', re.IGNORECASE),
]


def redact_secrets(text: str) -> str:
    """Mask known token and API key patterns before writing log output."""
    sanitized = text
    for pattern in SECRET_PATTERNS:
        if pattern.groups >= 1:
            sanitized = pattern.sub(r"\1[REDACTED]", sanitized)
        else:
            sanitized = pattern.sub("[REDACTED]", sanitized)
    return sanitized


class SecretRedactingFilter(logging.Filter):
    """Logging filter that scrubs credentials from log messages and args."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        record.msg = redact_secrets(message)
        record.args = ()
        return True


class JsonLogFormatter(logging.Formatter):
    """Lightweight JSON formatter for structured operational logs."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        return json.dumps(payload, ensure_ascii=True)


def configure_logging(level: int = logging.INFO) -> None:
    """Attach secret-redacting structured formatting to the root logger."""
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    if not root_logger.handlers:
        handler = logging.StreamHandler()
        handler.addFilter(SecretRedactingFilter())
        handler.setFormatter(JsonLogFormatter())
        root_logger.addHandler(handler)
    else:
        for handler in root_logger.handlers:
            if not any(isinstance(f, SecretRedactingFilter) for f in handler.filters):
                handler.addFilter(SecretRedactingFilter())
