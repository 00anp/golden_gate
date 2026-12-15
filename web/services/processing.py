"""Processing jobs: upload -> review -> analysis -> process -> ZIP download.

A job keeps the uploaded workbook in a private temp folder (never inside
the repository). Everything is deleted after download or after 1 hour.
The only mutable state in the web app lives here, behind a lock."""
import io
import os
import shutil
import tempfile
import threading
import time
import uuid
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

import openpyxl
from openpyxl.worksheet.worksheet import Worksheet

from core.filter_engine import COL_CUSTOMER, get_all_flagged_rows, remove_rows
from core.helpers import safe_str
from core.models import FilterSettings, PaymentTier, SettlementRule, SettlementSettings
from core.processor import process_workbook
from core.splitter import PasswordFor, build_company_files
from web.services.review import SECTION_KEYS, SectionKey

JOB_TTL_SECONDS: int = 60 * 60
JobState = Literal["review", "running", "done", "failed"]


@dataclass(frozen=True)
class ProcessingInputs:
    """Everything the pipeline needs, read from SQLite before it starts."""
    rules: tuple[SettlementRule, ...]
    tiers: tuple[PaymentTier, ...]
    settings: SettlementSettings
    password_for: PasswordFor
    username: str


@dataclass(frozen=True)
class RunSummary:
    total_rows: int
    rows_removed: int
    files_created: int
    companies: tuple[str, ...]
    rules_applied: dict[str, int]
    duration_seconds: float


@dataclass
class Job:
    id: str
    owner_id: int
    filename: str
    workdir: str
    input_path: str
    wb: openpyxl.Workbook
    flagged: dict[SectionKey, tuple[int, ...]]
    low_balance_threshold: float
    created: float = field(default_factory=time.time)
    rows_to_remove: frozenset[int] = frozenset()
    excluded_prefixes: frozenset[str] = frozenset()
    state: JobState = "review"
    progress: float = 0.0
    status: str = ""
    error: str = ""
    zip_bytes: bytes | None = None
    zip_name: str = ""
    summary: RunSummary | None = None

    @property
    def ws(self) -> Worksheet:
        return self.wb.active


_jobs: dict[str, Job] = {}
_lock = threading.Lock()


def flag_rows(ws: Worksheet, low_balance_threshold: float) -> dict[SectionKey, tuple[int, ...]]:
    flagged = get_all_flagged_rows(ws, FilterSettings(low_balance_threshold=low_balance_threshold))
    return {key: tuple(flagged[key]) for key in SECTION_KEYS}


def create_job(owner_id: int, filename: str, content: bytes, low_balance_threshold: float) -> Job:
    cleanup_expired()
    workdir = tempfile.mkdtemp(prefix="razo_")
    os.chmod(workdir, 0o700)
    input_path = os.path.join(workdir, "input.xlsx")
    with open(input_path, "wb") as f:
        f.write(content)
    try:
        wb = openpyxl.load_workbook(input_path)
    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        raise
    job = Job(id=uuid.uuid4().hex, owner_id=owner_id, filename=os.path.basename(filename), workdir=workdir,
              input_path=input_path, wb=wb, flagged=flag_rows(wb.active, low_balance_threshold),
              low_balance_threshold=low_balance_threshold)
    with _lock:
        _jobs[job.id] = job
    return job


def get_job(job_id: str, owner_id: int) -> Job | None:
    """A job is only visible to the user who uploaded the file."""
    with _lock:
        job = _jobs.get(job_id)
    if job is None or job.owner_id != owner_id:
        return None
    if time.time() - job.created > JOB_TTL_SECONDS and job.state != "running":
        delete_job(job.id)
        return None
    return job


def delete_job(job_id: str) -> None:
    with _lock:
        job = _jobs.pop(job_id, None)
    if job:
        shutil.rmtree(job.workdir, ignore_errors=True)


def cleanup_expired() -> None:
    now = time.time()
    with _lock:
        expired = [j.id for j in _jobs.values() if now - j.created > JOB_TTL_SECONDS and j.state != "running"]
    for job_id in expired:
        delete_job(job_id)


def set_threshold(job: Job, threshold: float) -> None:
    """Re-flags rows; selections that are no longer flagged are dropped."""
    job.low_balance_threshold = threshold
    job.flagged = flag_rows(job.ws, threshold)
    still_flagged = frozenset(r for rows in job.flagged.values() for r in rows)
    job.rows_to_remove = job.rows_to_remove & still_flagged


def rows_with_prefixes(ws: Worksheet, prefixes: frozenset[str]) -> frozenset[int]:
    if not prefixes:
        return frozenset()
    return frozenset(i for i in range(2, ws.max_row + 1) if safe_str(ws.cell(i, COL_CUSTOMER).value) in prefixes)


def build_zip(files: Sequence[tuple[str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in files:
            zf.writestr(name, content)
    return buffer.getvalue()


def run_pipeline(job: Job, inputs: ProcessingInputs) -> RunSummary:
    """Remove rows -> apply rules -> split and protect -> ZIP. Runs on a fresh
    copy of the upload so a job can be processed again."""
    start = time.time()

    def on_progress(value: float) -> None:
        job.progress = max(0.0, min(1.0, value))

    def on_status(message: str) -> None:
        job.status = message

    wb = openpyxl.load_workbook(job.input_path)
    to_remove = job.rows_to_remove | rows_with_prefixes(wb.active, job.excluded_prefixes)
    on_status(f"Removing {len(to_remove)} rows...")
    removed = remove_rows(wb.active, set(to_remove))

    processed, rules_applied = process_workbook(wb, on_progress, on_status, rules=inputs.rules,
                                                tiers=inputs.tiers, settings=inputs.settings)
    on_status("Splitting files by company...")
    files = build_company_files(processed, inputs.password_for, progress_callback=on_progress,
                                status_callback=on_status)
    job.zip_bytes = build_zip(files)
    stamp = files[0][0].split("_TLC_")[-1].removesuffix(".xlsx") if files else time.strftime("%Y_%m_%d_%H_%M")
    job.zip_name = f"Razo_LLC_TLC_{stamp}.zip"
    return RunSummary(total_rows=processed.active.max_row - 1, rows_removed=removed, files_created=len(files),
                      companies=tuple(name.split("_TLC_")[0] for name, _ in files),
                      rules_applied=dict(rules_applied), duration_seconds=time.time() - start)


OnDone = Callable[[Job, RunSummary], None]


def start_job(job: Job, inputs: ProcessingInputs, on_done: OnDone) -> None:
    job.state, job.progress, job.error, job.status = "running", 0.0, "", "Starting process..."

    def worker() -> None:
        try:
            summary = run_pipeline(job, inputs)
            job.summary, job.progress, job.status, job.state = summary, 1.0, "Process complete.", "done"
            on_done(job, summary)
        except Exception as error:   # shown to the user
            job.error, job.state = (str(error) or error.__class__.__name__), "failed"

    threading.Thread(target=worker, daemon=True).start()

