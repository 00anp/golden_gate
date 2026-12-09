"""In-memory job store for the web app.

A job holds one uploaded workbook while the user walks through
Review -> Analysis -> Process -> Download. The uploaded file is kept in a
private temp folder (never inside the repo) and everything is deleted after
download or when the job expires.
"""
import io
import os
import shutil
import tempfile
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass, field

import openpyxl

from core.filter_engine import remove_rows
from core.helpers import safe_str
from core.processor import process_workbook
from core.splitter import build_company_files
from core.app_settings import load_app_settings
from ui.services.password_service import load_passwords, get_passwords_dict
from ui.services.history_service import save_history_entry

JOB_TTL_SECONDS = 60 * 60  # uploaded files and results live at most 1 hour


@dataclass
class Job:
    id: str
    filename: str
    workdir: str
    input_path: str
    created: float = field(default_factory=time.time)
    wb: openpyxl.Workbook | None = None
    rows_to_remove: set[int] = field(default_factory=set)
    excluded_prefixes: set[str] = field(default_factory=set)
    # processing state
    running: bool = False
    done: bool = False
    progress: float = 0.0
    status: str = ""
    error: str = ""
    zip_bytes: bytes | None = None
    zip_name: str = ""
    summary: dict = field(default_factory=dict)

    @property
    def ws(self):
        return self.wb.active if self.wb is not None else None


_jobs: dict[str, Job] = {}
_lock = threading.Lock()


def create_job(filename: str, content: bytes) -> Job:
    cleanup_expired()
    job_id = uuid.uuid4().hex
    workdir = tempfile.mkdtemp(prefix="golden_gate_")
    os.chmod(workdir, 0o700)
    input_path = os.path.join(workdir, "input.xlsx")
    with open(input_path, "wb") as f:
        f.write(content)
    job = Job(id=job_id, filename=os.path.basename(filename), workdir=workdir, input_path=input_path)
    job.wb = openpyxl.load_workbook(input_path)
    with _lock:
        _jobs[job_id] = job
    return job


def get_job(job_id: str) -> Job | None:
    with _lock:
        job = _jobs.get(job_id)
    if job and time.time() - job.created > JOB_TTL_SECONDS and not job.running:
        delete_job(job_id)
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
        expired = [j.id for j in _jobs.values() if now - j.created > JOB_TTL_SECONDS and not j.running]
    for job_id in expired:
        delete_job(job_id)


def rows_for_excluded_prefixes(ws, prefixes: set[str]) -> set[int]:
    if not prefixes:
        return set()
    return {i for i in range(2, ws.max_row + 1) if safe_str(ws.cell(i, 17).value) in prefixes}


def start_processing(job: Job) -> None:
    """Runs remove rows -> business rules -> split/protect -> zip in a thread."""
    job.running, job.done, job.error, job.progress = True, False, "", 0.0
    job.status = "Starting process..."

    def on_progress(value: float) -> None:
        job.progress = max(0.0, min(1.0, value))

    def on_status(message: str) -> None:
        job.status = message

    def worker() -> None:
        start = time.time()
        try:
            # Always work on a fresh copy so the job can be re-run.
            wb = openpyxl.load_workbook(job.input_path)
            ws = wb.active
            to_remove = set(job.rows_to_remove) | rows_for_excluded_prefixes(ws, job.excluded_prefixes)
            on_status(f"Removing {len(to_remove)} rows...")
            removed = remove_rows(ws, to_remove)

            processed_wb, rules_applied = process_workbook(wb, on_progress, on_status)
            on_status("Splitting files by company...")
            passwords = get_passwords_dict(load_passwords())
            default_password = load_app_settings().default_password
            files = build_company_files(processed_wb, passwords, default_password,
                                        progress_callback=on_progress, status_callback=on_status)

            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                for name, content in files:
                    zf.writestr(name, content)
            job.zip_bytes = buffer.getvalue()
            stamp = files[0][0].split("_TLC_")[-1].removesuffix(".xlsx") if files else time.strftime("%Y_%m_%d_%H_%M")
            job.zip_name = f"TLC_{stamp}.zip"

            duration = time.time() - start
            companies = [name.split("_TLC_")[0] for name, _ in files]
            job.summary = {
                "total_rows": processed_wb.active.max_row - 1,
                "rows_removed": removed,
                "files_created": len(files),
                "companies": companies,
                "duration": duration,
                "rules_applied": rules_applied,
            }
            save_history_entry(
                files_created=len(files),
                companies_found=companies,
                duration_seconds=duration,
                rules_applied=rules_applied,
            )
            job.progress = 1.0
            job.status = "Process complete."
        except Exception as error:  # surfaced to the user in the UI
            job.error = str(error) or error.__class__.__name__
        finally:
            job.running = False
            job.done = True

    threading.Thread(target=worker, daemon=True).start()
