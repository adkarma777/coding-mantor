"""Logging and error reporting setup."""
import logging
import sys


def setup_logging(level: str = "INFO") -> None:
    """Timestamped, leveled logs to stdout (12-factor; collected by the platform)."""
    root = logging.getLogger()
    if any(getattr(h, "_coding_mentor", False) for h in root.handlers):
        return  # already configured (e.g. --reload re-import)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler._coding_mentor = True
    root.addHandler(handler)
    root.setLevel(level.upper())
    # Third-party noise
    for noisy in ("httpx", "httpcore", "hpack", "google_genai", "alembic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def setup_sentry(settings) -> bool:
    """Enable Sentry only when SENTRY_DSN is set. Never sends user content."""
    if not settings.sentry_dsn:
        return False
    try:
        import sentry_sdk
    except ImportError:
        logging.getLogger(__name__).warning("SENTRY_DSN set but sentry-sdk is not installed")
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,          # no IPs, cookies, auth headers
        max_request_body_size="never",   # request bodies contain user chat messages
    )
    return True
