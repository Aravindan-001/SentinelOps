"""Detection worker settings controlled by DETECTION_* environment variables."""

import os


def _positive_int_setting(name: str, default: int) -> int:
    value = int(os.getenv(name, str(default)))
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


DETECTION_JOB_LEASE_TIMEOUT_SECONDS = _positive_int_setting(
    "DETECTION_JOB_LEASE_TIMEOUT_SECONDS",
    300,
)
DETECTION_JOB_MAX_ATTEMPTS = _positive_int_setting(
    "DETECTION_JOB_MAX_ATTEMPTS",
    5,
)
DETECTION_JOB_RETRY_BASE_SECONDS = _positive_int_setting(
    "DETECTION_JOB_RETRY_BASE_SECONDS",
    5,
)
DETECTION_JOB_RETRY_MAX_SECONDS = _positive_int_setting(
    "DETECTION_JOB_RETRY_MAX_SECONDS",
    300,
)
DETECTION_WORKER_POLL_INTERVAL_SECONDS = _positive_int_setting(
    "DETECTION_WORKER_POLL_INTERVAL_SECONDS",
    1,
)
