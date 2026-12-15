"""Process workflow: File -> Review -> Analysis -> Process -> ZIP download."""
import datetime
from urllib.parse import quote

from fasthtml.common import (A, Details, Div, Form, H3, Input, Label, Li, P, Progress, RedirectResponse, Span, Summary,
                             Table, Tbody, Td, Th, Thead, Tr, Ul, UploadFile)
from starlette.responses import Response

from core.filter_engine import get_prefix_analysis, get_row_preview
from core.models import SettlementSettings
from web.context import AppContext, current_user
from web.repositories import history as history_repo, rules as rules_repo, settings as settings_repo
from web.repositories.history import HistoryEntry
from web.services import processing
from web.services.processing import Job, ProcessingInputs, RunSummary
from web.services.review import (DEFAULT_PAGE_SIZE, PAGE_SIZES, SECTION_KEYS, BulkAction, SectionKey, apply_bulk,
                                 paginate, toggle)
from web.ui.components import button, icon_button, link_button, select
from web.ui.icons import icon
from web.ui.layout import app_page

STEPS: tuple[str, ...] = ("1. File", "2. Review", "3. Analysis", "4. Process")
SECTION_INFO: dict[SectionKey, tuple[str, str]] = {
    "pdc_pcc": ("PDC / PCC", "Status (col M) is PDC or PCC."),
    "prm_ppa": ("PRM / PPA", "Status PRM/PPA and last paid within 31 days of the NSF date."),
    "low_balance": ("Low Balance", "Rows with balance under the threshold."),
}


def _steps(active: int, job: Job | None = None) -> Div:
    links = ["/", f"/job/{job.id}/review", f"/job/{job.id}/analysis", f"/job/{job.id}/run"] if job else []
    items = [A(name, href=links[i], cls="active" if i == active else "") if job and i <= active
             else Span(name, cls="active" if i == active else "disabled") for i, name in enumerate(STEPS)]
    return Div(*items, cls="tabs")


def _fmt_date(value: object) -> str:
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.strftime("%Y-%m-%d")
    return "" if value is None else str(value)


def _page(title: str, *content, active_step: int, job: Job | None = None):
    return app_page("Process File", _steps(active_step, job), H3(title), *content, active="/")


def _missing():
    return app_page("Process File", P("This job no longer exists. Jobs expire after 1 hour or after download."),
                    link_button("Upload a file", "/", "process", primary=True), active="/")


def _summary_count(job: Job) -> Span:
    return Span(f"{len(job.rows_to_remove)} rows marked for removal", id="removal-count", hx_swap_oob="true",
                cls="muted")


def render_section(job: Job, key: SectionKey, page: int = 1, per_page: int = DEFAULT_PAGE_SIZE) -> Div:
    """One flagged-rows section with server-side pagination (HTMX fragment)."""
    title, description = SECTION_INFO[key]
    rows = job.flagged[key]
    if key == "low_balance":
        description = f"Rows with balance under ${job.low_balance_threshold:,.2f} ({len(rows)} rows)"
    sl = paginate(rows, page, per_page)
    base = f"/job/{job.id}/section/{key}"
    target = {"hx_target": f"#sec-{key}", "hx_swap": "outerHTML"}
    state = f'"page": {sl.page}, "per_page": {sl.per_page}'

    header = Div(H3(title), P(description, cls="muted"))
    if not rows:
        return Div(header, P("No rows found for this criterion.", cls="muted"), id=f"sec-{key}")

    def bulk(label: str, action: BulkAction):
        return button(label, type="button", hx_post=f"{base}/bulk", hx_vals=f'{{"action": "{action}", {state}}}',
                      **target)

    previews = [get_row_preview(job.ws, r) for r in sl.rows]
    table = Table(
        Thead(Tr(Th("Remove"), Th("Row", cls="num"), Th("Company"), Th("Status"), Th("Balance", cls="num"),
                 Th("Customer"), Th("Last Paid"), Th("NSF Date"))),
        Tbody(*[Tr(
            Td(Input(type="checkbox", checked=p["row"] in job.rows_to_remove, hx_post=f"{base}/toggle",
                     hx_vals=f'{{"row": {p["row"]}, {state}}}', hx_trigger="change", **target,
                     aria_label=f"Remove row {p['row']}")),
            Td(p["row"], cls="num"), Td(p["company"]), Td(p["status"]), Td(f"{p['balance']:,.2f}", cls="num"),
            Td(p["customer"]), Td(_fmt_date(p["lastpaid"])), Td(_fmt_date(p["nsfdate"])),
        ) for p in previews]),
        cls="data")
    nav = Div(
        select("per_page", [(str(n), f"{n} / page") for n in PAGE_SIZES], str(sl.per_page),
               hx_get=base, hx_vals='{"page": 1}', hx_trigger="change", **target),
        icon_button("chevron-left", "Previous page", hx_get=base, disabled=sl.page <= 1,
                    hx_vals=f'{{"page": {sl.page - 1}, "per_page": {sl.per_page}}}', **target),
        Span(f"Showing {sl.first}-{sl.last} of {sl.total} · Page {sl.page} of {sl.pages}"),
        icon_button("chevron-right", "Next page", hx_get=base, disabled=sl.page >= sl.pages,
                    hx_vals=f'{{"page": {sl.page + 1}, "per_page": {sl.per_page}}}', **target),
        cls="pager")
    selected_here = len(job.rows_to_remove & frozenset(rows))
    toolbar = Div(bulk("Select page", "select_page"), bulk("Select all", "select_all"),
                  bulk("Clear page", "clear_page"), bulk("Clear all", "clear_all"),
                  Span(f"{selected_here} selected", cls="muted"), Div(cls="grow"), nav, cls="toolbar")
    return Div(header, toolbar, table, id=f"sec-{key}")


def _section_response(job: Job, key: SectionKey, page: int, per_page: int):
    return render_section(job, key, page, per_page), _summary_count(job)


def _progress(job: Job) -> Div:
    if job.state == "failed":
        return Div(P(f"Error: {job.error}", cls="error"),
                   link_button("Back to analysis", f"/job/{job.id}/analysis", "chevron-left"), id="progress")
    if job.state == "done" and job.summary:
        s: RunSummary = job.summary
        return Div(
            P(f"Done: {s.files_created} files from {s.total_rows} rows ({s.rows_removed} rows removed) "
              f"in {s.duration_seconds:.0f}s.", cls="ok"),
            P("Companies: " + ", ".join(s.companies)),
            Details(Summary("Rules applied"), Ul(*[Li(f"{k}: {v}") for k, v in sorted(s.rules_applied.items())]),
                    cls="sum"),
            link_button("Download ZIP", f"/job/{job.id}/download", "download", primary=True),
            P("Files are deleted from the server after download.", cls="muted"),
            id="progress")
    pct = int(job.progress * 100)
    return Div(Progress(value=str(pct), max="100"), P(f"{pct}% · {job.status}"), id="progress",
               hx_get=f"/job/{job.id}/progress", hx_trigger="every 1s", hx_swap="outerHTML")


def register(rt, ctx: AppContext) -> None:

    def load_job(req, job_id: str) -> Job | None:
        return processing.get_job(job_id, current_user(req).id)

    @rt("/", methods=["get"])
    def file_step(error: str = ""):
        return _page(
            "File Selection",
            P(error, cls="error") if error else None,
            Form(Label("Input File", Input(type="file", name="file", accept=".xlsx", required=True)),
                 P("The processed files are downloaded as one ZIP at the end.", cls="muted"),
                 button("Next", "arrow-right", primary=True, type="submit"),
                 method="post", action="/upload", enctype="multipart/form-data", cls="card"),
            active_step=0)

    @rt("/upload", methods=["post"])
    async def upload(req, file: UploadFile):
        name = file.filename or ""
        if not name.lower().endswith(".xlsx"):
            return RedirectResponse("/?error=" + quote("Please choose an .xlsx file."), status_code=303)
        content = await file.read(ctx.config.max_upload_mb * 1024 * 1024 + 1)
        if len(content) > ctx.config.max_upload_mb * 1024 * 1024:
            return RedirectResponse("/?error=" + quote(f"The file is larger than {ctx.config.max_upload_mb} MB."),
                                    status_code=303)
        with ctx.connect() as conn:
            threshold = settings_repo.get_low_balance_threshold(conn)
        try:
            job = processing.create_job(current_user(req).id, name, content, threshold)
        except Exception as error:
            return RedirectResponse("/?error=" + quote(f"Could not open the file: {error}"), status_code=303)
        return RedirectResponse(f"/job/{job.id}/review", status_code=303)

    @rt("/job/{job_id}/review", methods=["get"])
    def review(req, job_id: str):
        job = load_job(req, job_id)
        if job is None:
            return _missing()
        threshold_form = Form(
            Label("Low Balance threshold: $", fr="threshold"),
            Input(type="number", id="threshold", name="threshold", step="0.01", min="0",
                  value=f"{job.low_balance_threshold:g}", cls="narrow"),
            button("Apply", "check", type="submit"),
            hx_post=f"/job/{job.id}/threshold", hx_target="#sec-low_balance", hx_swap="outerHTML",
            cls="inline-form")
        return _page(
            "Review — Flagged Rows",
            P(f"File: {job.filename} · {job.ws.max_row - 1} data rows. Only the rows you select are removed."),
            *[Div(threshold_form if key == "low_balance" else None, render_section(job, key), cls="block")
              for key in SECTION_KEYS],
            Div(_summary_count(job), Div(cls="grow"),
                link_button("Next: Analysis", f"/job/{job.id}/analysis", "arrow-right", primary=True),
                cls="toolbar"),
            active_step=1, job=job)

    @rt("/job/{job_id}/section/{key}", methods=["get"])
    def section(req, job_id: str, key: str, page: int = 1, per_page: int = DEFAULT_PAGE_SIZE):
        job = load_job(req, job_id)
        if job is None or key not in SECTION_KEYS:
            return P("Job not found.")
        return _section_response(job, key, page, per_page)

    @rt("/job/{job_id}/section/{key}/toggle", methods=["post"])
    def section_toggle(req, job_id: str, key: str, row: int, page: int = 1, per_page: int = DEFAULT_PAGE_SIZE):
        job = load_job(req, job_id)
        if job is None or key not in SECTION_KEYS:
            return P("Job not found.")
        if row in job.flagged[key]:
            job.rows_to_remove = toggle(job.rows_to_remove, row, row not in job.rows_to_remove)
        return _section_response(job, key, page, per_page)

    @rt("/job/{job_id}/section/{key}/bulk", methods=["post"])
    def section_bulk(req, job_id: str, key: str, action: str, page: int = 1, per_page: int = DEFAULT_PAGE_SIZE):
        job = load_job(req, job_id)
        if job is None or key not in SECTION_KEYS:
            return P("Job not found.")
        if action in ("select_page", "clear_page", "select_all", "clear_all"):
            rows = job.flagged[key]
            job.rows_to_remove = apply_bulk(job.rows_to_remove, rows, paginate(rows, page, per_page).rows, action)
        return _section_response(job, key, page, per_page)

    @rt("/job/{job_id}/threshold", methods=["post"])
    def set_threshold(req, job_id: str, threshold: float):
        job = load_job(req, job_id)
        if job is None:
            return P("Job not found.")
        if threshold >= 0:
            processing.set_threshold(job, threshold)
            with ctx.connect() as conn:
                settings_repo.set_setting(conn, settings_repo.LOW_BALANCE_KEY, str(threshold))
        return _section_response(job, "low_balance", 1, DEFAULT_PAGE_SIZE)

    @rt("/job/{job_id}/analysis", methods=["get"])
    def analysis(req, job_id: str):
        job = load_job(req, job_id)
        if job is None:
            return _missing()
        with ctx.connect() as conn:
            rules = rules_repo.list_rules(conn)
        result = get_prefix_analysis(job.ws, rules)
        missing = sum(1 for a in result if not a["has_rule"])
        return _page(
            "Analysis — Prefix Review",
            P(f"{len(result)} unique prefixes, {missing} without an enabled rule. "
              f"{len(job.rows_to_remove)} rows marked for removal in Review."),
            Form(
                Table(Thead(Tr(Th("Exclude"), Th("Prefix (col Q)"), Th("Rows", cls="num"), Th("Rule"), Th(""))),
                      Tbody(*[Tr(
                          Td(Input(type="checkbox", name="exclude", value=a["prefix"],
                                   checked=a["prefix"] in job.excluded_prefixes)),
                          Td(a["prefix"]), Td(a["count"], cls="num"),
                          Td(a["rule_prefix"] if a["has_rule"] else Span("No rule", cls="error")),
                          Td(None if a["has_rule"] else A(icon("plus"), " Add rule",
                                                          href=f"/rules/new?prefix={quote(a['prefix'])}"
                                                               f"&back={quote(f'/job/{job.id}/analysis')}")),
                      ) for a in result]), cls="data"),
                Div(link_button("Back", f"/job/{job.id}/review", "chevron-left"), Div(cls="grow"),
                    button("Process File", "process", primary=True, type="submit"), cls="toolbar"),
                method="post", action=f"/job/{job.id}/analysis"),
            active_step=2, job=job)

    @rt("/job/{job_id}/analysis", methods=["post"])
    async def start(req, job_id: str):
        job = load_job(req, job_id)
        if job is None:
            return _missing()
        if job.state == "running":
            return RedirectResponse(f"/job/{job.id}/run", status_code=303)
        form = await req.form()
        job.excluded_prefixes = frozenset(str(p) for p in form.getlist("exclude"))
        user = current_user(req)
        with ctx.connect() as conn:
            password = settings_repo.get_file_password(conn, ctx.cipher)
            sftp = frozenset(settings_repo.list_sftp_companies(conn))
            inputs = ProcessingInputs(
                rules=tuple(rules_repo.list_rules(conn)), tiers=tuple(rules_repo.list_tiers(conn)),
                settings=SettlementSettings(sif_cutoff=settings_repo.get_sif_cutoff(conn)),
                password_for=lambda company: None if company in sftp else password, username=user.username)
        if not password:
            job.state, job.error = "failed", "Set the file password on the Passwords page before processing."
            return RedirectResponse(f"/job/{job.id}/run", status_code=303)

        def save_history(done: Job, summary: RunSummary) -> None:
            with ctx.connect() as conn:
                history_repo.add_entry(conn, HistoryEntry(
                    created_at="", username=user.username, source_file=done.filename, total_rows=summary.total_rows,
                    rows_removed=summary.rows_removed, files_created=summary.files_created,
                    companies=summary.companies, rules_applied=summary.rules_applied,
                    duration_seconds=round(summary.duration_seconds, 1)))

        processing.start_job(job, inputs, save_history)
        return RedirectResponse(f"/job/{job.id}/run", status_code=303)

    @rt("/job/{job_id}/run", methods=["get"])
    def run(req, job_id: str):
        job = load_job(req, job_id)
        if job is None:
            return _missing()
        return _page("Processing", P(f"File: {job.filename}"), _progress(job), active_step=3, job=job)

    @rt("/job/{job_id}/progress", methods=["get"])
    def progress(req, job_id: str):
        job = load_job(req, job_id)
        return _progress(job) if job else Div(P("Job not found."), id="progress")

    @rt("/job/{job_id}/download", methods=["get"])
    def download(req, job_id: str):
        job = load_job(req, job_id)
        if job is None or job.zip_bytes is None:
            return _missing()
        content, name = job.zip_bytes, job.zip_name
        processing.delete_job(job.id)
        return Response(content, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"',
                                 "Cache-Control": "no-store"})
