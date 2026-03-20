"""ClickHouse connection utilities."""

import logging
import re

from app.config import settings

logger = logging.getLogger(__name__)
_missing_clickhouse_driver_logged = False


def _validate_identifier(identifier: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", identifier):
        return identifier
    raise ValueError(f"Invalid ClickHouse identifier: {identifier!r}")


def _new_client(database: str | None = None):
    import clickhouse_connect

    kwargs = {
        "host": settings.clickhouse_host,
        "port": settings.clickhouse_port,
        "username": settings.clickhouse_user,
        "password": settings.clickhouse_password,
    }
    if database:
        kwargs["database"] = database
    return clickhouse_connect.get_client(**kwargs)


async def get_client():
    """Return a ClickHouse client, bootstrapping target database when needed."""
    global _missing_clickhouse_driver_logged
    database_name = settings.clickhouse_database
    try:
        try:
            return _new_client(database_name)
        except ModuleNotFoundError as exc:
            if not _missing_clickhouse_driver_logged:
                logger.warning(
                    "ClickHouse driver unavailable (%s). Falling back to in-memory mode.",
                    exc,
                )
                _missing_clickhouse_driver_logged = True
            return None
        except Exception as primary_error:
            logger.warning(
                "ClickHouse direct connection failed: host=%s port=%s database=%s error=%s; trying bootstrap",
                settings.clickhouse_host,
                settings.clickhouse_port,
                database_name,
                primary_error,
            )

        try:
            bootstrap_client = _new_client()
        except ModuleNotFoundError as exc:
            if not _missing_clickhouse_driver_logged:
                logger.warning(
                    "ClickHouse driver unavailable (%s). Falling back to in-memory mode.",
                    exc,
                )
                _missing_clickhouse_driver_logged = True
            return None
        try:
            safe_database = _validate_identifier(database_name)
            bootstrap_client.command(f"CREATE DATABASE IF NOT EXISTS {safe_database}")
        finally:
            await close_client(bootstrap_client)

        return _new_client(database_name)
    except Exception:
        logger.exception(
            "ClickHouse connection failed, fallback to in-memory store: host=%s port=%s database=%s",
            settings.clickhouse_host,
            settings.clickhouse_port,
            database_name,
        )
        return None


async def close_client(client):
    """Close a ClickHouse client."""
    if client:
        try:
            client.close()
        except Exception:
            pass
