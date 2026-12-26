"""Sentry initialization shared by the API server and background workers."""
from __future__ import annotations

import logging

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration

from app.core.config import Settings, get_settings

_initialized = False


def init_sentry(settings: Settings | None = None) -> bool:
    """Initialize the Sentry SDK once per process.

    Returns True when a DSN is configured and the SDK was initialized, and
    False when monitoring is disabled (blank DSN, e.g. local tests).
    """
    global _initialized
    if _initialized:
        return True

    s = settings or get_settings()
    dsn = (s.sentry_dsn or "").strip()
    if not dsn:
        return False

    runtime_env = (s.environment or "development").strip().lower() or "development"
    environment = (s.sentry_environment or "").strip() or runtime_env
    is_production = runtime_env == "production" or environment == "production"

    options: dict = {
        "dsn": dsn,
        "environment": environment,
        # Trace 100% locally so verification traces show up; start low (10%)
        # in production and tune from usage stats.
        "traces_sample_rate": 0.1 if is_production else 1.0,
        # Profiles run alongside sampled traces (continuous profiling).
        "profile_session_sample_rate": 0.1 if is_production else 1.0,
        "profile_lifecycle": "trace",
        "data_collection": {
            "user_info": True,
            # FastAPI frames carry huge request/app objects; sending local
            # variables bloats error events past Sentry's size limit (413)
            # and risks leaking secrets/tokens. Stack traces are enough.
            "stack_frame_variables": False,
        },
        # Capture the app's standard-library logs as Sentry structured logs.
        "integrations": [LoggingIntegration()],
    }
    release = (s.sentry_release or "").strip()
    if release:
        options["release"] = release

    sentry_sdk.init(**options)
    _initialized = True
    return True
