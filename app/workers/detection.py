import logging
import os
import time

from app.core.database import SessionLocal
from app.core.detection_config import DETECTION_WORKER_POLL_INTERVAL_SECONDS
from app.services.detection_worker import process_pending_detection_jobs

logger = logging.getLogger(__name__)


def run_detection_worker() -> None:
    worker_id = f"worker-{os.getpid()}"
    logger.info("Starting detection worker %s", worker_id)
    while True:
        with SessionLocal() as db:
            processed = process_pending_detection_jobs(db, worker_id=worker_id)
        if processed == 0:
            time.sleep(DETECTION_WORKER_POLL_INTERVAL_SECONDS)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    run_detection_worker()


if __name__ == "__main__":
    main()
