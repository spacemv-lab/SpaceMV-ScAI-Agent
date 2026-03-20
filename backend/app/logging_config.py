from __future__ import annotations

import io
import logging
import re
import sys
from contextvars import ContextVar, Token
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import RLock


_LOG_USER_ID: ContextVar[str] = ContextVar("scai_log_user_id", default="-")
_STDOUT_REDIRECTED = False


def bind_user_log_context(user_id: str | None) -> Token:
    normalized = str(user_id).strip() if user_id is not None else "-"
    if not normalized:
        normalized = "-"
    return _LOG_USER_ID.set(normalized)


def reset_user_log_context(token: Token) -> None:
    _LOG_USER_ID.reset(token)


def get_log_user_id() -> str:
    return _LOG_USER_ID.get()


def _normalize_level(level_name: str | int | None, default: int = logging.INFO) -> int:
    if isinstance(level_name, int):
        return level_name
    if not isinstance(level_name, str):
        return default
    return getattr(logging, level_name.strip().upper(), default)


class UserContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:  # noqa: D401
        user_id = getattr(record, "user_id", None) or get_log_user_id()
        record.user_id = user_id
        return True


class PerUserFileRouterHandler(logging.Handler):
    """Route records into per-user rotating log files by record.user_id."""

    def __init__(
        self,
        users_dir: Path,
        max_bytes: int = 10 * 1024 * 1024,
        backup_count: int = 5,
    ) -> None:
        super().__init__()
        self.users_dir = users_dir
        self.users_dir.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self._handlers: dict[str, RotatingFileHandler] = {}
        self._lock = RLock()

    @staticmethod
    def _safe_user_id(user_id: str) -> str:
        return re.sub(r"[^0-9A-Za-z_.-]", "_", user_id)

    def _get_handler(self, user_id: str) -> RotatingFileHandler:
        safe_id = self._safe_user_id(user_id)
        with self._lock:
            handler = self._handlers.get(safe_id)
            if handler is not None:
                return handler

            file_path = self.users_dir / f"{safe_id}.log"
            handler = RotatingFileHandler(
                file_path,
                maxBytes=self.max_bytes,
                backupCount=self.backup_count,
                encoding="utf-8",
            )
            handler.setLevel(self.level)
            if self.formatter:
                handler.setFormatter(self.formatter)
            for f in self.filters:
                handler.addFilter(f)
            self._handlers[safe_id] = handler
            return handler

    def emit(self, record: logging.LogRecord) -> None:
        user_id = str(getattr(record, "user_id", "") or "").strip()
        if not user_id or user_id in {"-", "anonymous", "system"}:
            return

        handler = self._get_handler(user_id)
        handler.emit(record)

    def close(self) -> None:
        with self._lock:
            for handler in self._handlers.values():
                try:
                    handler.close()
                except Exception:
                    pass
            self._handlers.clear()
        super().close()


class StdoutToLogger(io.TextIOBase):
    """Redirect writes on stdout into logger records."""

    def __init__(self, logger: logging.Logger, level: int = logging.INFO) -> None:
        self.logger = logger
        self.level = level
        self._buffer = ""

    @property
    def encoding(self) -> str:
        return "utf-8"

    def isatty(self) -> bool:
        return False

    def write(self, data: str) -> int:
        text = str(data)
        if not text:
            return 0

        self._buffer += text
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            line = line.strip()
            if line:
                self.logger.log(self.level, line)
        return len(text)

    def flush(self) -> None:
        line = self._buffer.strip()
        if line:
            self.logger.log(self.level, line)
        self._buffer = ""


def configure_logging(
    log_dir: str | Path = "logs",
    level: str | int = logging.INFO,
    console_level: str | int = logging.WARNING,
) -> None:
    global _STDOUT_REDIRECTED

    root = logging.getLogger()
    if getattr(root, "_scai_logging_configured", False):
        return

    base_dir = Path(log_dir)
    if not base_dir.is_absolute():
        base_dir = Path(__file__).resolve().parents[1] / base_dir
    base_dir.mkdir(parents=True, exist_ok=True)

    public_log_path = base_dir / "backend.log"
    users_log_dir = base_dir / "users"

    log_level = _normalize_level(level, logging.INFO)
    console_log_level = _normalize_level(console_level, logging.WARNING)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | user=%(user_id)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    context_filter = UserContextFilter()

    for handler in list(root.handlers):
        root.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass

    root.setLevel(log_level)

    console_handler = logging.StreamHandler(stream=sys.__stderr__)
    console_handler.setLevel(console_log_level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(context_filter)

    public_file_handler = RotatingFileHandler(
        public_log_path,
        maxBytes=20 * 1024 * 1024,
        backupCount=10,
        encoding="utf-8",
    )
    public_file_handler.setLevel(log_level)
    public_file_handler.setFormatter(formatter)
    public_file_handler.addFilter(context_filter)

    per_user_handler = PerUserFileRouterHandler(
        users_dir=users_log_dir,
        max_bytes=10 * 1024 * 1024,
        backup_count=7,
    )
    per_user_handler.setLevel(log_level)
    per_user_handler.setFormatter(formatter)
    per_user_handler.addFilter(context_filter)

    root.addHandler(console_handler)
    root.addHandler(public_file_handler)
    root.addHandler(per_user_handler)

    logging.captureWarnings(True)

    if not _STDOUT_REDIRECTED:
        sys.stdout = StdoutToLogger(logging.getLogger("stdout"), logging.INFO)
        _STDOUT_REDIRECTED = True

    root._scai_logging_configured = True
    logging.getLogger(__name__).info("Logging configured at %s", str(base_dir))
