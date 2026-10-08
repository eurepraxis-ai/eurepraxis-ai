"""The process that runs workflows and activities."""

from __future__ import annotations

import asyncio
import logging
import os
import sys

from dotenv import find_dotenv, load_dotenv
from temporalio.client import Client
from temporalio.worker import Worker

from eurepraxis_orchestrator.activities import run_stage, survey_corpus
from eurepraxis_orchestrator.workflow import InvestigationWorkflow

load_dotenv(find_dotenv(usecwd=True), override=False)

log = logging.getLogger("eurepraxis.orchestrator")

TASK_QUEUE = "eurepraxis-investigations"


def address() -> str:
    return os.getenv("TEMPORAL_ADDRESS", "localhost:7233")


async def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        client = await Client.connect(address())
    except Exception as e:  # noqa: BLE001 - a clear message beats a stack trace
        log.error(
            "cannot reach Temporal at %s: %.120s\nStart it with `docker compose up -d temporal`.",
            address(),
            e,
        )
        return 1

    log.info("worker ready on %s, queue %s", address(), TASK_QUEUE)
    async with Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[InvestigationWorkflow],
        activities=[survey_corpus, run_stage],
    ):
        # Runs until interrupted. A workflow in flight survives this process
        # ending and continues when a worker returns.
        await asyncio.Future()


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()) or 0)
    except KeyboardInterrupt:
        sys.exit(0)
