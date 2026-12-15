"""Business Rules: Settlement Rules and Payment Tiers tabs."""
from typing import Literal
from urllib.parse import quote

from fasthtml.common import (A, Div, Form, Input, Label, P, RedirectResponse, Span, Table, Tbody, Td, Th, Thead, Tr)

from core.models import PaymentTier, SettlementRule
from web.context import AppContext
from web.repositories import rules as rules_repo, settings as settings_repo
from web.services.forms import parse_rule, parse_tier
from web.ui.components import button, check_mark, icon_button, icon_link, link_button, money, tabs
from web.ui.icons import icon
from web.ui.layout import app_page

TABS = (("/rules", "Settlement Rules"), ("/rules/tiers", "Payment Tiers"))
SortOrder = Literal["asc", "desc"]


def _safe_back(back: str, default: str = "/rules") -> str:
    return back if back.startswith("/") and not back.startswith("//") else default


def filter_and_sort(rules: list[SettlementRule], query: str, order: SortOrder) -> list[SettlementRule]:
    q = query.strip().upper()
    matching = [r for r in rules if q in r.prefix.upper()] if q else rules
    return sorted(matching, key=lambda r: (r.prefix, r.balance_threshold), reverse=order == "desc")


def rules_table(rules: list[SettlementRule], query: str, order: SortOrder) -> Div:
    shown = filter_and_sort(rules, query, order)
    next_order: SortOrder = "desc" if order == "asc" else "asc"
    sort_header = A("Prefix ", icon("arrow-up" if order == "asc" else "arrow-down", 14),
                    hx_get=f"/rules/table?order={next_order}", hx_include="#rule-search", hx_target="#rules-table",
                    hx_swap="outerHTML", href="#", style="text-decoration:none;color:inherit")
    target = {"hx_target": "#rules-table", "hx_swap": "outerHTML", "hx_include": "#rule-search, #rule-order"}
    body = [Tr(
        Td(Input(type="checkbox", checked=r.enabled, hx_post=f"/rules/{r.id}/toggle", hx_trigger="change",
                 aria_label=f"Enable {r.prefix}", **target)),
        Td(r.prefix), Td(f"{r.balance_threshold:g}", cls="num"),
        Td(f"{r.z_high:g}", cls="num"), Td(f"{r.ak_high:g}", cls="num"),
        Td(f"{r.z_low:g}", cls="num"), Td(f"{r.ak_low:g}", cls="num"),
        Td(check_mark(r.mark_am)), Td(check_mark(r.mark_aq)), Td(check_mark(r.copy_z_to_ak)),
        Td(r.description, cls="desc"),
        Td(Div(icon_link("edit", "Edit rule", f"/rules/{r.id}/edit"),
               icon_button("trash", "Delete rule", danger=True, hx_post=f"/rules/{r.id}/delete",
                           hx_confirm=f"Delete rule {r.prefix}?", **target), cls="inline-form",
               style="flex-wrap:nowrap;gap:4px")),
    ) for r in shown]
    return Div(
        Input(type="hidden", id="rule-order", name="order", value=order),
        Div(Table(Thead(Tr(Th("Enabled"), Th(sort_header), Th("Threshold", cls="num"), Th("SIF High", cls="num"),
                       Th("Lump Sum High", cls="num"), Th("SIF Low", cls="num"), Th("Lump Sum Low", cls="num"),
                       Th("Prelit"), Th("Precharge Off"), Th("Copy SIF→Lump Sum"), Th("Description"),
                       Th("Actions"))),
              Tbody(*body) if body else Tbody(Tr(Td("No rules match.", colspan="12", cls="muted"))), cls="data"),
            cls="table-wrap"),
        id="rules-table")


def rule_form(rule: SettlementRule | None, prefix: str, back: str, cutoff: float, error: str = "") -> Form:
    r = rule or SettlementRule(prefix=prefix.upper(), balance_threshold=0, z_high=0.45, ak_high=0.40,
                               z_low=0.50, ak_low=0.45)
    pct = f"{cutoff:.0%}"

    def num(name: str, label: str) -> Label:
        return Label(label, Input(type="number", name=name, step="any", value=f"{getattr(r, name):g}",
                                  required=True))

    def switch(name: str, label: str) -> Label:
        return Label(Input(type="checkbox", name=name, role="switch", checked=getattr(r, name)), label)

    return Form(
        P(error, cls="error") if error else None,
        Input(type="hidden", name="rule_id", value="" if rule is None else str(rule.id)),
        Input(type="hidden", name="back", value=back),
        Div(Label("Prefix (start of col Q)", Input(name="prefix", value=r.prefix, required=True)),
            Label("Description", Input(name="description", value=r.description)), cls="form-grid"),
        Div(num("balance_threshold", "Balance Threshold"), num("z_high", "SIF High"),
            num("ak_high", "Lump Sum High"), num("z_low", "SIF Low"), num("ak_low", "Lump Sum Low"),
            cls="form-grid"),
        Div(Label("Review column number (optional, e.g. 32 = AF)",
                  Input(type="number", name="review_column", min="1",
                        value="" if r.review_column is None else str(r.review_column))),
            Label("Mark Prelit when review column equals", Input(name="value_to_review", value=r.value_to_review)),
            cls="form-grid"),
        Div(switch("z_greater_than_threshold", f"Only apply when SIF > {pct}"),
            switch("z_lower_than_threshold", f"Keep SIF when SIF < {pct} (SIF ≤ {pct} logic)"),
            switch("copy_z_to_ak", "Copy SIF → Lump Sum"),
            switch("mark_am", "Mark Prelit"), switch("mark_aq", "Mark Precharge Off"),
            switch("enabled", "Enabled"), cls="switches"),
        Div(link_button("Cancel", _safe_back(back)), button("Save rule", "save", primary=True, type="submit"),
            cls="toolbar"),
        method="post", action="/rules/save", cls="card")


def tier_form(tier: PaymentTier | None, error: str = "") -> Form:
    t = tier or PaymentTier(0, 0, 0, 0, 0)

    def num(name: str, label: str, value: str) -> Label:
        return Label(label, Input(name=name, value=value, inputmode="decimal", required=name != "max_settlement"))

    upper = "" if t.max_settlement == float("inf") else f"{t.max_settlement:g}"
    return Form(
        P(error, cls="error") if error else None,
        Input(type="hidden", name="tier_id", value="" if tier is None else str(tier.id)),
        Div(num("min_settlement", "Min Settlement", f"{t.min_settlement:g}"),
            num("max_settlement", "Max Settlement (empty = no limit)", upper if tier else ""),
            num("min_payment", "Min Payment", f"{t.min_payment:g}"),
            num("max_term_default", "Max Term", f"{t.max_term_default}"),
            num("max_term_lpl", "Max Term (LPL)", f"{t.max_term_lpl}"), cls="form-grid"),
        Div(link_button("Cancel", "/rules/tiers"), button("Save tier", "save", primary=True, type="submit"),
            cls="toolbar"),
        method="post", action="/rules/tiers/save", cls="card")


def register(rt, ctx: AppContext) -> None:

    def page(*content, tab: str = "/rules", title: str = "Business Rules"):
        return app_page(title, tabs(TABS, tab), *content, active="/rules")

    @rt("/rules", methods=["get"])
    def settlement_tab(q: str = "", order: str = "asc", msg: str = ""):
        sort: SortOrder = "desc" if order == "desc" else "asc"
        with ctx.connect() as conn:
            rules = rules_repo.list_rules(conn)
            cutoff = settings_repo.get_sif_cutoff(conn)
        return page(
            P(msg, cls="ok") if msg else None,
            Div(link_button("Add Rule", "/rules/new", "plus"),
                Form(Label("SIF cutoff", fr="cutoff", style="margin:0"),
                     Input(type="number", id="cutoff", name="cutoff", step="0.01", min="0", max="1",
                           value=f"{cutoff:g}", cls="narrow", style="width:100px !important"),
                     button("Save", "save", type="submit"), method="post", action="/rules/cutoff",
                     cls="inline-form", title="SIF % used by the 'SIF > / SIF <' options"),
                Div(cls="grow"),
                Div(Input(type="search", id="rule-search", name="q", value=q,
                                          placeholder="Search by prefix...", hx_get="/rules/table",
                                          hx_trigger="input changed delay:250ms, search", hx_target="#rules-table",
                                          hx_swap="outerHTML", hx_include="#rule-order"), cls="search"),
                cls="toolbar"),
            rules_table(rules, q, sort))

    @rt("/rules/table", methods=["get"])
    def table(q: str = "", order: str = "asc"):
        with ctx.connect() as conn:
            rules = rules_repo.list_rules(conn)
        return rules_table(rules, q, "desc" if order == "desc" else "asc")

    @rt("/rules/{rule_id}/toggle", methods=["post"])
    def toggle(rule_id: int, q: str = "", order: str = "asc"):
        with ctx.connect() as conn:
            rule = rules_repo.get_rule(conn, rule_id)
            if rule:
                rules_repo.set_rule_enabled(conn, rule_id, not rule.enabled)
            rules = rules_repo.list_rules(conn)
        return rules_table(rules, q, "desc" if order == "desc" else "asc")

    @rt("/rules/{rule_id}/delete", methods=["post"])
    def delete(rule_id: int, q: str = "", order: str = "asc"):
        with ctx.connect() as conn:
            rules_repo.delete_rule(conn, rule_id)
            rules = rules_repo.list_rules(conn)
        return rules_table(rules, q, "desc" if order == "desc" else "asc")

    @rt("/rules/cutoff", methods=["post"])
    def save_cutoff(cutoff: float):
        if 0 <= cutoff <= 1:
            with ctx.connect() as conn:
                settings_repo.set_setting(conn, settings_repo.SIF_CUTOFF_KEY, str(cutoff))
        return RedirectResponse("/rules?msg=" + quote("SIF cutoff saved."), status_code=303)

    @rt("/rules/new", methods=["get"])
    def new_rule(prefix: str = "", back: str = "/rules"):
        with ctx.connect() as conn:
            cutoff = settings_repo.get_sif_cutoff(conn)
        return page(rule_form(None, prefix, _safe_back(back), cutoff), title="Add Rule")

    @rt("/rules/{rule_id}/edit", methods=["get"])
    def edit_rule(rule_id: int):
        with ctx.connect() as conn:
            rule = rules_repo.get_rule(conn, rule_id)
            cutoff = settings_repo.get_sif_cutoff(conn)
        if rule is None:
            return RedirectResponse("/rules", status_code=303)
        return page(rule_form(rule, rule.prefix, "/rules", cutoff), title=f"Edit Rule {rule.prefix}")

    @rt("/rules/save", methods=["post"])
    async def save_rule(req):
        form = {k: str(v) for k, v in (await req.form()).items()}
        parsed = parse_rule(form)
        rule_id = int(form["rule_id"]) if form.get("rule_id", "").isdigit() else None
        back = _safe_back(form.get("back", "/rules"))
        with ctx.connect() as conn:
            if isinstance(parsed, str):
                existing = rules_repo.get_rule(conn, rule_id) if rule_id else None
                return page(rule_form(existing, form.get("prefix", ""), back, settings_repo.get_sif_cutoff(conn),
                                      parsed), title="Edit Rule" if rule_id else "Add Rule")
            if rule_id:
                rules_repo.update_rule(conn, rule_id, parsed)
            else:
                rules_repo.insert_rule(conn, parsed)
        return RedirectResponse(back, status_code=303)

    @rt("/rules/tiers", methods=["get"])
    def tiers_tab():
        with ctx.connect() as conn:
            tiers = rules_repo.list_tiers(conn)
        rows = [Tr(Td(money(t.min_settlement), cls="num"), Td(money(t.max_settlement), cls="num"),
                   Td(money(t.min_payment), cls="num"), Td(t.max_term_default, cls="num"),
                   Td(t.max_term_lpl, cls="num"),
                   Td(Div(icon_link("edit", "Edit tier", f"/rules/tiers/{t.id}/edit"),
                          Form(icon_button("trash", "Delete tier", danger=True, type="submit",
                                           onclick="return confirm('Delete this tier?')"),
                               method="post", action=f"/rules/tiers/{t.id}/delete"),
                          cls="inline-form", style="flex-wrap:nowrap;gap:4px")))
                for t in tiers]
        return page(
            Div(link_button("Add Tier", "/rules/tiers/new", "plus"), cls="toolbar"),
            Table(Thead(Tr(Th("Min Settlement", cls="num"), Th("Max Settlement", cls="num"),
                           Th("Min Payment", cls="num"), Th("Max Term", cls="num"), Th("Max Term (LPL)", cls="num"),
                           Th("Actions"))), Tbody(*rows), cls="data", style="max-width:900px"),
            tab="/rules/tiers")

    @rt("/rules/tiers/new", methods=["get"])
    def new_tier():
        return page(tier_form(None), tab="/rules/tiers", title="Add Tier")

    @rt("/rules/tiers/{tier_id}/edit", methods=["get"])
    def edit_tier(tier_id: int):
        with ctx.connect() as conn:
            tier = rules_repo.get_tier(conn, tier_id)
        if tier is None:
            return RedirectResponse("/rules/tiers", status_code=303)
        return page(tier_form(tier), tab="/rules/tiers", title="Edit Tier")

    @rt("/rules/tiers/save", methods=["post"])
    async def save_tier(req):
        form = {k: str(v) for k, v in (await req.form()).items()}
        parsed = parse_tier(form)
        tier_id = int(form["tier_id"]) if form.get("tier_id", "").isdigit() else None
        with ctx.connect() as conn:
            if isinstance(parsed, str):
                existing = rules_repo.get_tier(conn, tier_id) if tier_id else None
                return page(tier_form(existing, parsed), tab="/rules/tiers", title="Edit Tier")
            if tier_id:
                rules_repo.update_tier(conn, tier_id, parsed)
            else:
                rules_repo.insert_tier(conn, parsed)
        return RedirectResponse("/rules/tiers", status_code=303)

    @rt("/rules/tiers/{tier_id}/delete", methods=["post"])
    def delete_tier(tier_id: int):
        with ctx.connect() as conn:
            rules_repo.delete_tier(conn, tier_id)
        return RedirectResponse("/rules/tiers", status_code=303)
