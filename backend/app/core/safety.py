"""Guard for operations that can destroy data (downgrade, drop, reset, flush).

A database or Redis instance is treated as disposable only when *all* of these agree:

1. ``ARTY_ENVIRONMENT`` is ``test``;
2. ``ARTY_SANDBOX_TOKEN`` is a random per-run secret (at least 32 characters);
3. the target is not the default development address;
4. the database name starts with ``arty_test`` and, inside PostgreSQL, the database carries a
   marker (``ALTER DATABASE ... SET arty.sandbox_token``) equal to the token; for Redis the
   password equals the token and the server has persistence switched off.

No single name or variable is enough: the marker is written by ``compose.test.yaml`` when it creates
a fresh container, so a development database cannot satisfy it by accident or by configuration.
Error messages name the failed check only. They never include URLs, passwords or the token.
"""

import hmac
from typing import Final
from urllib.parse import unquote, urlsplit

from redis import Redis
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from app.core.config import Settings

SANDBOX_DB_PREFIX: Final = "arty_test"
SANDBOX_GUC: Final = "arty.sandbox_token"
MIN_TOKEN_LENGTH: Final = 32
# Where `compose.yaml` publishes the development stack on the host.
_DEV_ENDPOINTS: Final = {("localhost", 15432), ("127.0.0.1", 15432), ("localhost", 16379)}
_CONNECT_TIMEOUT_SECONDS: Final = 3


class UnsafeTargetError(RuntimeError):
    """Raised before any destructive step when a target is not a verified test sandbox."""


def _token(settings: Settings) -> str:
    if settings.environment != "test":
        raise UnsafeTargetError("ARTY_ENVIRONMENT must be 'test' for destructive operations")
    secret = settings.sandbox_token
    token = secret.get_secret_value() if secret is not None else ""
    if len(token) < MIN_TOKEN_LENGTH:
        raise UnsafeTargetError(
            f"ARTY_SANDBOX_TOKEN is missing or shorter than {MIN_TOKEN_LENGTH} characters"
        )
    return token


def _is_dev_endpoint(host: str | None, port: int | None) -> bool:
    return (host or "", port or 0) in _DEV_ENDPOINTS


def require_disposable_postgres(settings: Settings) -> None:
    """Return normally only if ``settings.database_url`` is a verified disposable test database."""
    token = _token(settings)
    url = make_url(settings.database_url)
    if _is_dev_endpoint(url.host, url.port):
        raise UnsafeTargetError("database address is the development default")
    name = url.database or ""
    if not name.startswith(SANDBOX_DB_PREFIX):
        raise UnsafeTargetError(f"database name must start with '{SANDBOX_DB_PREFIX}'")

    engine = create_engine(
        settings.sync_database_url,
        poolclass=NullPool,
        connect_args={"connect_timeout": _CONNECT_TIMEOUT_SECONDS},
    )
    try:
        with engine.connect() as connection:
            current = connection.execute(text("SELECT current_database()")).scalar_one()
            marker = connection.execute(
                text("SELECT current_setting(:guc, true)"), {"guc": SANDBOX_GUC}
            ).scalar_one_or_none()
    except Exception as exc:
        # The driver message can contain the connection string, so only the type is reported.
        raise UnsafeTargetError(
            f"cannot verify the database sandbox marker ({type(exc).__name__})"
        ) from None
    finally:
        engine.dispose()

    if current != name:
        raise UnsafeTargetError("connected database differs from the configured name")
    if not isinstance(marker, str) or not hmac.compare_digest(marker, token):
        raise UnsafeTargetError("database has no matching sandbox marker")


def require_disposable_redis(settings: Settings) -> None:
    """Return normally only if ``settings.redis_url`` is a verified, non-persistent test Redis."""
    token = _token(settings)
    url = urlsplit(settings.redis_url)
    if _is_dev_endpoint(url.hostname, url.port):
        raise UnsafeTargetError("redis address is the development default")
    if not hmac.compare_digest(unquote(url.password or ""), token):
        raise UnsafeTargetError("redis password does not match the sandbox token")

    client: Redis = Redis.from_url(  # pyright: ignore[reportUnknownMemberType]
        settings.redis_url,
        socket_connect_timeout=_CONNECT_TIMEOUT_SECONDS,
        socket_timeout=_CONNECT_TIMEOUT_SECONDS,
        decode_responses=True,
    )
    try:
        client.ping()  # pyright: ignore[reportUnknownMemberType]
        appendonly = client.config_get("appendonly")  # pyright: ignore[reportUnknownMemberType,reportUnknownVariableType]
        save = client.config_get("save")  # pyright: ignore[reportUnknownMemberType,reportUnknownVariableType]
    except Exception as exc:
        raise UnsafeTargetError(
            f"cannot verify the redis sandbox configuration ({type(exc).__name__})"
        ) from None
    finally:
        client.close()

    if appendonly.get("appendonly") != "no" or save.get("save") != "":  # pyright: ignore[reportUnknownMemberType,reportUnknownVariableType]
        raise UnsafeTargetError("redis persistence is enabled; not a disposable instance")


def require_disposable_stack(settings: Settings) -> None:
    require_disposable_postgres(settings)
    require_disposable_redis(settings)
