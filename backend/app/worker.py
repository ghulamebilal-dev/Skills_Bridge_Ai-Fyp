"""Standalone transactional email worker process.

Usage:
    python -m app.worker            # run continuously (background service)
    python -m app.worker --once     # process one due batch and exit
"""
from __future__ import annotations

import argparse
import logging
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SkillBridge AI email worker")
    parser.add_argument("--once", action="store_true",
                        help="Process one batch of due deliveries and exit")
    parser.add_argument("--worker-id", default=None,
                        help="Optional stable worker identifier for leases")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    from app.core.sentry import init_sentry
    init_sentry()
    from app.core.email_worker import run_worker
    summary = run_worker(once=args.once, worker_id=args.worker_id)
    if args.once:
        print(summary or {})
    return 0


if __name__ == "__main__":  # pragma: no cover - process entry point
    sys.exit(main())
