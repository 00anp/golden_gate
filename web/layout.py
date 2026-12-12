from fasthtml.common import *  # noqa: F403

STYLE = Style("""
main.container { max-width: 1200px; }
nav.top { border-bottom: 1px solid var(--pico-muted-border-color); margin-bottom: 1.5rem; }
.error { color: var(--pico-del-color); }
.ok { color: var(--pico-ins-color); }
.muted { color: var(--pico-muted-color); }
.scroll { max-height: 420px; overflow: auto; }
table.compact td, table.compact th { padding: .3rem .5rem; font-size: .9rem; }
.steps { display: flex; gap: 1rem; margin-bottom: 1rem; }
.steps span { opacity: .5; } .steps span.active { opacity: 1; font-weight: bold; }
.row-actions { display: flex; gap: .5rem; align-items: center; flex-wrap: wrap; }
.row-actions > * { width: auto; margin-bottom: 0; }
table.compact input:not([type=checkbox]), table.compact select, table.compact button {
  margin: 0; padding: .25rem .5rem; height: auto; font-size: .9rem; width: auto; }
table.compact input:not([type=checkbox]) { width: 100%; }
table.compact .row-actions { flex-wrap: nowrap; }
""")

SELECT_ALL_JS = Script("""
function toggleSection(id, on) {
  document.querySelectorAll('#' + id + ' input[type=checkbox][name=rows]').forEach(c => c.checked = on);
}
""")


def top_nav():
    return Nav(
        Ul(Li(Strong("Golden Gate"))),
        Ul(Li(A("Process", href="/")), Li(A("Rules", href="/rules")),
           Li(A("Passwords", href="/passwords")), Li(A("History", href="/history")),
           Li(A("Log out", href="/logout"))),
        cls="top",
    )


def page(title, *content, nav=True):
    return Title(f"{title} · Golden Gate"), STYLE, SELECT_ALL_JS, Main(
        top_nav() if nav else None, H2(title), *content, cls="container")


def steps(active: int):
    names = ["1. File", "2. Review", "3. Analysis", "4. Process"]
    return Div(*[Span(n, cls="active" if i == active else "") for i, n in enumerate(names)], cls="steps")


def Grid(*content, **kw):
    """Pico CSS grid row (fasthtml only exports Grid when pico=True)."""
    return Div(*content, cls="grid", **kw)
