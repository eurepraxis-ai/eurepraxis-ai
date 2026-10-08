"""Start, watch, or pause an investigation."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import datetime

from temporalio.client import Client
from temporalio.service import RPCError

from eurepraxis_orchestrator.worker import TASK_QUEUE, address
from eurepraxis_orchestrator.workflow import Investigation, InvestigationWorkflow

log = logging.getLogger("eurepraxis.orchestrator")


async def connect() -> Client:
    return await Client.connect(address())


async def start(max_stages: int, allow_metered: bool, wait: bool) -> int:
    client = await connect()
    run_id = f"investigation-{datetime.now():%Y%m%d-%H%M%S}"

    handle = await client.start_workflow(
        InvestigationWorkflow.run,
        Investigation(max_stages=max_stages, allow_metered=allow_metered),
        id=run_id,
        task_queue=TASK_QUEUE,
    )
    print(f"{run_id} started")
    print(f"  watch:  python -m eurepraxis_orchestrator.start watch {run_id}")
    print(f"  pause:  python -m eurepraxis_orchestrator.start pause {run_id}")
    print(f"  ui:     http://localhost:8233/namespaces/default/workflows/{run_id}")

    if not wait:
        # The run outlives this process, which is the point of it being durable.
        return 0

    progress = await handle.result()
    print(f"\n{progress.stages_run} stages run, stopped: {progress.stopped_because}")
    return 0


async def watch(run_id: str) -> int:
    client = await connect()
    handle = client.get_workflow_handle(run_id)
    try:
        progress = await handle.query(InvestigationWorkflow.progress)
    except RPCError as e:
        log.error("no run %s: %.100s", run_id, e)
        return 1

    print(f"{run_id}")
    print(f"  stages run   {progress.stages_run}")
    print(f"  failed       {progress.stages_failed}")
    print(f"  last         {progress.last or '-'}")
    print(f"  stopped      {progress.stopped_because or '(still running)'}")
    return 0


async def pause(run_id: str) -> int:
    client = await connect()
    await client.get_workflow_handle(run_id).signal(InvestigationWorkflow.pause)
    # Signalled rather than cancelled: the stage in flight finishes and its
    # work is kept.
    print(f"{run_id} will stop after the stage in flight")
    return 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Run a durable investigation")
    sub = parser.add_subparsers(dest="command", required=True)

    begin = sub.add_parser("start", help="start a run")
    begin.add_argument("--max-stages", type=int, default=12)
    begin.add_argument(
        "--free-only",
        action="store_true",
        help="skip stages that spend hosted tokens",
    )
    begin.add_argument("--wait", action="store_true", help="block until it finishes")

    seen = sub.add_parser("watch", help="read a run's progress")
    seen.add_argument("run_id")

    held = sub.add_parser("pause", help="stop after the stage in flight")
    held.add_argument("run_id")

    args = parser.parse_args()

    if args.command == "start":
        return asyncio.run(start(args.max_stages, not args.free_only, args.wait))
    if args.command == "watch":
        return asyncio.run(watch(args.run_id))
    return asyncio.run(pause(args.run_id))


if __name__ == "__main__":
    sys.exit(main())
