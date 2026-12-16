"""Runs the evaluation against the real AI model: `python -m evals.run`.

It uses the TEST database only, and empties it first. Every enquiry is made up, but it
is still sent to the AI service set in .env, and the calls count against that account's
limits (and cost money if billing is on). Options:

  --only ID[,ID...]   run only these cases
  --pause SECONDS     wait between cases, to stay under per-minute limits (default 5)
"""

import argparse
import asyncio
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import sessionmaker

from app.agents.provider import connect
from app.core.config import REPO_ROOT, get_settings
from app.workflows.engine import WorkflowEngine
from evals.dataset import load
from evals.report import Results, build
from evals.runner import run_case

RESULTS = Path(__file__).with_name("results")


def test_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or dotenv_values(REPO_ROOT / ".env").get(
        "TEST_DATABASE_URL"
    )
    if not url or not (make_url(url).database or "").endswith("_test"):
        raise SystemExit("Set TEST_DATABASE_URL to a database whose name ends in _test.")
    return url


def commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
            cwd=REPO_ROOT,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    dirty = subprocess.run(
        ["git", "status", "--porcelain"],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
        cwd=REPO_ROOT,
    ).stdout.strip()
    return result.stdout.strip() + ("+changes" if dirty else "")


async def main(only: set[str], pause: float) -> None:
    ai = get_settings().ai
    if ai is None:
        raise SystemExit("No AI key is set for the chosen provider. See .env.example.")
    dataset, fingerprint = load()
    cases = [case for case in dataset.cases if not only or case.id in only]
    if unknown := only - {case.id for case in cases}:
        raise SystemExit(f"Unknown case ids: {', '.join(sorted(unknown))}")

    url = test_database_url()
    config = Config(REPO_ROOT / "backend" / "alembic.ini")
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE workspaces, users, worker_heartbeats CASCADE"))
    sessions = sessionmaker(engine, expire_on_commit=False)

    started = datetime.now(UTC)
    print(f"Running {len(cases)} enquiries on {ai.model}. The test database was emptied.")
    records = []
    async with connect(ai) as models:
        workflow = WorkflowEngine(lambda _: ai.model, models)
        for number, case in enumerate(cases, 1):
            if number > 1:
                await asyncio.sleep(pause)
            record = await run_case(sessions, workflow, case)
            records.append(record)
            print(
                f"{number:>2}/{len(cases)} {case.id}: {record.run_status} "
                f"({record.category}, {record.priority}) in {record.seconds:.0f} s"
            )
    engine.dispose()

    results = Results(
        started_at=started.isoformat(timespec="seconds"),
        finished_at=datetime.now(UTC).isoformat(timespec="seconds"),
        provider=ai.provider.value,
        model=ai.model,
        commit=commit(),
        dataset_fingerprint=fingerprint,
        records=records,
    )
    RESULTS.mkdir(exist_ok=True)
    stem = f"{started:%Y-%m-%d-%H%M}-{ai.model}" + ("-partial" if only else "")
    data = RESULTS / f"{stem}.json"
    data.write_text(results.model_dump_json(indent=2), encoding="utf-8")
    data.with_suffix(".md").write_text(build(results), encoding="utf-8")
    print(f"Wrote {data} and {data.with_suffix('.md').name}")


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--only", default="", help="comma-separated case ids")
    parser.add_argument("--pause", type=float, default=5.0, help="seconds between cases")
    args = parser.parse_args()
    only = {part.strip() for part in args.only.split(",") if part.strip()}
    asyncio.run(main(only, args.pause))


if __name__ == "__main__":
    cli()
