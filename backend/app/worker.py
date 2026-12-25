"""Single-consumer worker for Compose. Never send the daemon socket to a guest."""

import time

from sqlalchemy import select

from .db import Session, WorkflowRun
from .workflows.engine import initialize, perform


def main():
    initialize(recover_queued=False)
    while True:
        with Session() as db:
            job = db.scalar(
                select(WorkflowRun.id)
                .filter_by(status="queued")
                .order_by(WorkflowRun.created)
                .limit(1)
            )
        if job:
            perform(job)
        else:
            time.sleep(0.5)


if __name__ == "__main__":
    main()
