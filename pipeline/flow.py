"""One command runs the whole pipeline: profile -> clean -> quality check -> KPIs.

Run from the project folder:
    python pipeline/flow.py

Each @task is one step. The @flow runs them in order, logs each step, and stops
if a step fails. The logic itself lives in run_pipeline.py; this file only adds
orchestration (ordering, logging, retries) on top.
Output for the dashboard: sample-data/cafe_kpis.json
"""
import json
import sys
from pathlib import Path

from prefect import flow, get_run_logger, task

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clean_data  # noqa: E402
import run_pipeline as rp  # noqa: E402


@task
def profile_data(config: dict, root: str) -> dict:
    logger = get_run_logger()
    profile = rp.profile_raw(config, root)
    logger.info(f"Profiled {profile['rows']} rows, {len(profile['columns'])} columns")
    return profile


@task
def check_columns(config: dict, profile: dict) -> None:
    missing = [c for c in rp.required_columns(config) if c not in profile["columns"]]
    if missing:
        raise rp.PipelineError(f"File is missing expected columns: {', '.join(missing)}")


@task(retries=2, retry_delay_seconds=5)
def clean_task(config: dict, root: str) -> dict:
    logger = get_run_logger()
    _, _, report = clean_data.clean(config, root)
    logger.info(f"Clean rows: {report['rows_clean']}, rejected: {report['rows_rejected']}")
    return report


@task
def quality_gate(report: dict) -> None:
    rp.check_quality(report)


@task
def compute_kpis(config: dict, root: str) -> dict:
    return rp.compute_kpis(config, root)


@task
def write_output(kpis: dict, profile: dict, report: dict, path: Path) -> str:
    payload = rp.build_payload(kpis, profile, report)
    path.write_text(json.dumps(payload, indent=2, default=str))
    return str(path)


@flow(name="cafe-sales-pipeline", log_prints=True)
def cafe_pipeline(root: str = ".") -> str:
    config = clean_data.CAFE_CONFIG
    profile = profile_data(config, root)
    check_columns(config, profile)
    report = clean_task(config, root)
    quality_gate(report)
    kpis = compute_kpis(config, root)
    out = write_output(kpis, profile, report, Path(root) / "sample-data" / "cafe_kpis.json")
    print(f"Pipeline finished. Dashboard data written to {out}")
    return out


if __name__ == "__main__":
    cafe_pipeline(sys.argv[1] if len(sys.argv) > 1 else ".")
