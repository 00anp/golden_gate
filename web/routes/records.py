"""Records: history of processed files."""
from fasthtml.common import Details, P, Summary, Table, Tbody, Td, Th, Thead, Tr

from web.context import AppContext
from web.repositories import history as history_repo
from web.ui.layout import app_page


def register(rt, ctx: AppContext) -> None:

    @rt("/records", methods=["get"])
    def records():
        with ctx.connect() as conn:
            entries = history_repo.list_entries(conn)
        if not entries:
            return app_page("Records", P("No files processed yet.", cls="muted"), active="/records")
        return app_page(
            "Records",
            Table(Thead(Tr(Th("Date"), Th("User"), Th("File"), Th("Rows", cls="num"), Th("Removed", cls="num"),
                           Th("Files", cls="num"), Th("Seconds", cls="num"), Th("Companies"), Th("Rules applied"))),
                  Tbody(*[Tr(Td(e.created_at), Td(e.username), Td(e.source_file), Td(e.total_rows, cls="num"),
                             Td(e.rows_removed, cls="num"), Td(e.files_created, cls="num"),
                             Td(f"{e.duration_seconds:g}", cls="num"), Td(", ".join(e.companies)),
                             Td(Details(Summary(f"{sum(e.rules_applied.values())} rows"),
                                        ", ".join(f"{k}: {v}" for k, v in sorted(e.rules_applied.items())))))
                          for e in entries]), cls="data"),
            active="/records")
