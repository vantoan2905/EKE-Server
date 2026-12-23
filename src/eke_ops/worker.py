"""Process durable document jobs and queued experiment runs from PostgreSQL."""

import logging
import time

from psycopg import connect
from sqlalchemy.engine import make_url

from eke_ops.api.dependencies import ApplicationServices
from eke_ops.core.config import settings
from eke_ops.infrastructure.database.session import create_database
from eke_ops.modules.experiments.repository import RUN_CHANNEL


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    engine = create_database(settings.database_url)
    services = ApplicationServices(settings, engine)
    jobs = (services.ingestion.process_next, services.experiments.process_next)
    connection_url = make_url(settings.database_url).set(drivername="postgresql")
    try:
        while True:
            try:
                with connect(
                    connection_url.render_as_string(hide_password=False), autocommit=True
                ) as listener:
                    listener.execute("LISTEN eke_document_jobs")
                    listener.execute(f"LISTEN {RUN_CHANNEL}")
                    while True:
                        # Drain every queue before waiting for the next notification.
                        if not any([process() for process in jobs]):
                            for _ in listener.notifies(timeout=5, stop_after=1):
                                pass
            except Exception as exc:
                logging.getLogger(__name__).warning(
                    "Worker could not claim a job (%s)", type(exc).__name__
                )
                time.sleep(5)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
