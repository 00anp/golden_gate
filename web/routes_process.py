"""Process workflow: File -> Review -> Analysis -> Process -> Download."""
import datetime

from fasthtml.common import *  # noqa: F403
from starlette.responses import Response

from core.filter_engine import get_all_flagged_rows, get_row_preview, get_prefix_analysis
from core.filter_settings import load_filter_settings, save_filter_settings
from core.models import FilterSettings
from core.rules_engine import load_rules
from web import jobs
from web.layout import page, steps


def _fmt_date(value):
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.strftime("%Y-%m-%d")
    return "" if value is None else str(value)


def _missing_job():
    return page("Process", P("This job no longer exists (it expires after 1 hour or after download)."),
                A("Upload a file", href="/", role="button"))


def _flagged_section(section_id, title, description, rows, ws, selected):
    previews = [get_row_preview(ws, r) for r in rows]
    table = Table(
        Thead(Tr(Th(""), Th("Row"), Th("Company"), Th("Status"), Th("Balance"), Th("Customer"),
                 Th("Last paid"), Th("NSF date"))),
        Tbody(*[Tr(
            Td(Input(type="checkbox", name="rows", value=str(p["row"]), checked=p["row"] in selected)),
            Td(p["row"]), Td(p["company"]), Td(p["status"]), Td(f"{p['balance']:,.2f}"),
            Td(p["customer"]), Td(_fmt_date(p["lastpaid"])), Td(_fmt_date(p["nsfdate"])),
        ) for p in previews]),
        cls="compact",
    )
    return Article(
        Header(Strong(f"{title} ({len(rows)})"), Br(), Small(description, cls="muted")),
        Div(
            Button("Select all", type="button", cls="outline secondary",
                   onclick=f"toggleSection('{section_id}', true)"),
            Button("Clear", type="button", cls="outline secondary",
                   onclick=f"toggleSection('{section_id}', false)"),
            cls="row-actions",
        ) if rows else None,
        Div(table, cls="scroll") if rows else P("No rows match.", cls="muted"),
        id=section_id,
    )


def _progress_fragment(job):
    if job.done and job.error:
        return Div(P(f"Error: {job.error}", cls="error"),
                   A("Back to analysis", href=f"/job/{job.id}/analysis", role="button"), id="progress")
    if job.done:
        s = job.summary
        return Div(
            P(f"Done: {s['files_created']} files from {s['total_rows']} rows "
              f"({s['rows_removed']} rows removed) in {s['duration']:.0f}s.", cls="ok"),
            P("Companies: " + ", ".join(s["companies"])),
            Details(Summary("Rules applied"),
                    Ul(*[Li(f"{k}: {v}") for k, v in sorted(s["rules_applied"].items())])),
            A("Download ZIP", href=f"/job/{job.id}/download", role="button"),
            P(Small("The files are deleted from the server after download.", cls="muted")),
            id="progress",
        )
    return Div(
        Progress(value=str(int(job.progress * 100)), max="100"),
        P(f"{int(job.progress * 100)}% · {job.status}"),
        id="progress", hx_get=f"/job/{job.id}/progress", hx_trigger="every 1s", hx_swap="outerHTML",
    )


def register(rt, max_upload_mb: int = 50):

    @rt("/", methods=["get"])
    def get(error: str = ""):
        return page(
            "Process file", steps(0),
            P(error, cls="error") if error else None,
            Form(
                Label("Collections export (.xlsx)",
                      Input(type="file", name="file", accept=".xlsx", required=True)),
                Button("Upload and review", type="submit"),
                method="post", action="/upload", enctype="multipart/form-data",
            ),
        )

    @rt("/upload", methods=["post"])
    async def post(file: UploadFile):
        name = file.filename or ""
        if not name.lower().endswith(".xlsx"):
            return RedirectResponse("/?error=Please upload an .xlsx file.", status_code=303)
        content = await file.read()
        if len(content) > max_upload_mb * 1024 * 1024:
            return RedirectResponse(f"/?error=File is larger than {max_upload_mb} MB.", status_code=303)
        try:
            job = jobs.create_job(name, content)
        except Exception as error:
            return RedirectResponse(f"/?error=Could not open the file: {error}", status_code=303)
        return RedirectResponse(f"/job/{job.id}/review", status_code=303)

    @rt("/job/{job_id}/review", methods=["get"])
    def get(job_id: str, threshold: float | None = None):
        job = jobs.get_job(job_id)
        if not job:
            return _missing_job()
        settings = load_filter_settings()
        if threshold is not None and threshold >= 0:
            settings = FilterSettings(low_balance_threshold=threshold)
            save_filter_settings(settings)
        flagged = get_all_flagged_rows(job.ws, settings)
        sel = job.rows_to_remove
        return page(
            "Review flagged rows", steps(1),
            P(f"File: {job.filename} · {job.ws.max_row - 1} data rows. "
              "Check the rows you want to remove before processing."),
            Form(
                Label("Low balance threshold", fr="threshold"),
                Div(Input(type="number", id="threshold", name="threshold", step="0.01", min="0",
                          value=str(settings.low_balance_threshold)),
                    Button("Apply", type="submit", cls="secondary"), cls="row-actions"),
                method="get", action=f"/job/{job.id}/review",
            ),
            Form(
                _flagged_section("pdc", "PDC / PCC", "Status in column M is PDC or PCC.",
                                 flagged["pdc_pcc"], job.ws, sel),
                _flagged_section("prm", "PRM / PPA with recent payment",
                                 "Status PRM/PPA and last paid within 31 days of the NSF date.",
                                 flagged["prm_ppa"], job.ws, sel),
                _flagged_section("lowbal", f"Balance under {settings.low_balance_threshold:,.2f}",
                                 "Balance in column L below the threshold.",
                                 flagged["low_balance"], job.ws, sel),
                Button("Next: analysis", type="submit"),
                method="post", action=f"/job/{job.id}/review",
            ),
        )

    @rt("/job/{job_id}/review", methods=["post"])
    async def post(job_id: str, req):
        job = jobs.get_job(job_id)
        if not job:
            return _missing_job()
        form = await req.form()
        job.rows_to_remove = {int(r) for r in form.getlist("rows") if str(r).isdigit()}
        return RedirectResponse(f"/job/{job.id}/analysis", status_code=303)

    @rt("/job/{job_id}/analysis", methods=["get"])
    def get(job_id: str):
        job = jobs.get_job(job_id)
        if not job:
            return _missing_job()
        settlement_rules, _ = load_rules()
        analysis = get_prefix_analysis(job.ws, settlement_rules)
        missing = sum(1 for a in analysis if not a["has_rule"])
        return page(
            "Analysis: prefix review", steps(2),
            P(f"{len(analysis)} unique prefixes, {missing} without a rule. "
              f"{len(job.rows_to_remove)} rows already marked for removal."),
            Form(
                Div(Table(
                    Thead(Tr(Th("Exclude"), Th("Prefix (col Q)"), Th("Rows"), Th("Rule"), Th(""))),
                    Tbody(*[Tr(
                        Td(Input(type="checkbox", name="exclude", value=a["prefix"],
                                 checked=a["prefix"] in job.excluded_prefixes)),
                        Td(a["prefix"]), Td(a["count"]),
                        Td(a["rule_prefix"] if a["has_rule"] else Span("No rule", cls="error")),
                        Td(None if a["has_rule"] else
                           A("Add rule", href=f"/rules/new?prefix={a['prefix']}&back=/job/{job.id}/analysis")),
                    ) for a in analysis]),
                    cls="compact"), cls="scroll"),
                Div(A("Back", href=f"/job/{job.id}/review", role="button", cls="secondary"),
                    Button("Process file", type="submit"), cls="row-actions"),
                method="post", action=f"/job/{job.id}/analysis",
            ),
        )

    @rt("/job/{job_id}/analysis", methods=["post"])
    async def post(job_id: str, req):
        job = jobs.get_job(job_id)
        if not job:
            return _missing_job()
        if not job.running:
            form = await req.form()
            job.excluded_prefixes = {str(p) for p in form.getlist("exclude")}
            jobs.start_processing(job)
        return RedirectResponse(f"/job/{job.id}/run", status_code=303)

    @rt("/job/{job_id}/run", methods=["get"])
    def get(job_id: str):
        job = jobs.get_job(job_id)
        if not job:
            return _missing_job()
        return page("Processing", steps(3), P(f"File: {job.filename}"), _progress_fragment(job))

    @rt("/job/{job_id}/progress", methods=["get"])
    def get(job_id: str):
        job = jobs.get_job(job_id)
        if not job:
            return Div(P("Job not found."), id="progress")
        return _progress_fragment(job)

    @rt("/job/{job_id}/download", methods=["get"])
    def get(job_id: str):
        job = jobs.get_job(job_id)
        if not job or not job.zip_bytes:
            return _missing_job()
        content, name = job.zip_bytes, job.zip_name
        jobs.delete_job(job_id)
        return Response(content, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})
