"""Opt-in usage telemetry.

One singleton (``telemetry``) sends events to PostHog, only with
``CODEBOARDING_TELEMETRY=true`` and without ``DO_NOT_TRACK=1``. No repo content, paths,
or API keys are ever sent; the repository's owning account is, so events are
pseudonymous rather than anonymous. See ``service.py`` for the identity rules.
"""

from infra.monitoring.telemetry.service import ProductTelemetry, telemetry

__all__ = ["ProductTelemetry", "telemetry"]
