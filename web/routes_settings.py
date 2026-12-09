"""Rules, Passwords and History pages."""
from urllib.parse import quote

from fasthtml.common import *  # noqa: F403

from core.models import (SettlementRule, PaymentTier, CompanyPassword, AppSettings,
                         DELIVERY_REQUIRES_PASSWORD, DELIVERY_SFTP, DELIVERY_SFTP_WITH_PASSWORD)
from core.app_settings import load_app_settings, save_app_settings
from ui.services import rules_service
from ui.services.password_service import load_passwords, save_passwords
from ui.services.history_service import load_history
from web.layout import page, Grid

DELIVERY_LABELS = {
    DELIVERY_REQUIRES_PASSWORD: "Email with password",
    DELIVERY_SFTP: "SFTP (no password)",
    DELIVERY_SFTP_WITH_PASSWORD: "SFTP with password",
}


def _num(value, default=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_back(back: str) -> str:
    return back if back.startswith("/") and not back.startswith("//") else "/rules"


def _rule_form(rule: SettlementRule | None, prefix: str = "", back: str = "/rules"):
    r = rule or SettlementRule(prefix=prefix.upper(), balance_threshold=0, z_high=0.45, ak_high=0.40,
                               z_low=0.50, ak_low=0.45)
    def num(name, label, step="0.01"):
        return Label(label, Input(type="number", name=name, step=step, value=str(getattr(r, name)), required=True))
    def chk(name, label):
        return Label(Input(type="checkbox", name=name, role="switch", checked=getattr(r, name)), label)
    return Form(
        Input(type="hidden", name="original", value=rule.prefix if rule else ""),
        Input(type="hidden", name="back", value=back),
        Grid(Label("Prefix (start of col Q)", Input(name="prefix", value=r.prefix, required=True)),
             Label("Description", Input(name="description", value=r.description))),
        Grid(num("balance_threshold", "Balance threshold"), num("z_high", "Z high"), num("ak_high", "AK high"),
             num("z_low", "Z low"), num("ak_low", "AK low")),
        Grid(Label("Review column (number, optional)",
                   Input(type="number", name="review_column", value="" if r.review_column is None else str(r.review_column))),
             Label("Value to review", Input(name="value_to_review", value=r.value_to_review))),
        Fieldset(chk("z_greater_than_threshold", "Only if Z > 45%"), chk("z_lower_than_threshold", "Handle Z <= 45%"),
                 chk("copy_z_to_ak", "Copy Z to AK"), chk("mark_am", "Mark AM (pre-litigation)"),
                 chk("mark_aq", "Mark AQ (pre-charge off)"), chk("enabled", "Enabled")),
        Div(A("Cancel", href=_safe_back(back), role="button", cls="secondary"),
            Button("Save rule", type="submit"), cls="row-actions"),
        method="post", action="/rules/save",
    )


def register(rt):

    # ---------- Rules ----------
    @rt("/rules", methods=["get"])
    def get():
        rules, tiers = rules_service.load_rules()
        return page(
            "Rules",
            H3("Settlement rules"),
            A("New rule", href="/rules/new", role="button"),
            Div(Table(
                Thead(Tr(Th("Prefix"), Th("Threshold"), Th("Z high / AK high"), Th("Z low / AK low"),
                         Th("Flags"), Th("Enabled"), Th("Description"), Th(""))),
                Tbody(*[Tr(
                    Td(r.prefix), Td(f"{r.balance_threshold:,.0f}"), Td(f"{r.z_high} / {r.ak_high}"),
                    Td(f"{r.z_low} / {r.ak_low}"),
                    Td(", ".join(n for n, on in [("Z>45", r.z_greater_than_threshold), ("Z<=45", r.z_lower_than_threshold),
                                                  ("Z→AK", r.copy_z_to_ak), ("AM", r.mark_am), ("AQ", r.mark_aq)] if on)),
                    Td("Yes" if r.enabled else "No"), Td(r.description),
                    Td(A("Edit", href=f"/rules/edit?prefix={quote(r.prefix)}"), " · ",
                       Form(Input(type="hidden", name="prefix", value=r.prefix),
                            Button("Delete", type="submit", cls="outline secondary",
                                   onclick="return confirm('Delete this rule?')"),
                            method="post", action="/rules/delete", style="display:inline")),
                ) for r in rules]), cls="compact")),
            H3("Payment tiers"),
            # One <form> per tier; inputs point to it with form=... because a
            # <form> can't wrap a table row.
            *[Form(Input(type="hidden", name="index", value=str(i)), method="post",
                   action="/tiers/save", id=f"tier{i}") for i in range(len(tiers))],
            Table(
                Thead(Tr(Th("Min settlement"), Th("Max settlement"), Th("Min payment"),
                         Th("Max term"), Th("Max term LPL"), Th(""))),
                Tbody(*[Tr(
                    Td(Input(type="number", step="0.01", name="min_settlement", value=str(t.min_settlement), form=f"tier{i}")),
                    Td(Input(name="max_settlement", value="inf" if t.max_settlement == float("inf") else str(t.max_settlement),
                             form=f"tier{i}")),
                    Td(Input(type="number", step="0.01", name="min_payment", value=str(t.min_payment), form=f"tier{i}")),
                    Td(Input(type="number", name="max_term_default", value=str(t.max_term_default), form=f"tier{i}")),
                    Td(Input(type="number", name="max_term_lpl", value=str(t.max_term_lpl), form=f"tier{i}")),
                    Td(Div(Button("Save", type="submit", name="action", value="save", form=f"tier{i}"),
                           Button("Delete", type="submit", name="action", value="delete", cls="outline secondary",
                                  form=f"tier{i}", onclick="return confirm('Delete this tier?')"),
                           cls="row-actions")),
                ) for i, t in enumerate(tiers)]),
                cls="compact"),
            Form(Input(type="hidden", name="index", value="-1"),
                 Grid(Input(type="number", step="0.01", name="min_settlement", placeholder="Min settlement", required=True),
                      Input(name="max_settlement", placeholder="Max settlement (or inf)", required=True),
                      Input(type="number", step="0.01", name="min_payment", placeholder="Min payment", required=True),
                      Input(type="number", name="max_term_default", placeholder="Max term", required=True),
                      Input(type="number", name="max_term_lpl", placeholder="Max term LPL", required=True),
                      Button("Add tier", type="submit", name="action", value="save")),
                 method="post", action="/tiers/save"),
        )

    @rt("/rules/new", methods=["get"])
    def get(prefix: str = "", back: str = "/rules"):
        return page("New rule", _rule_form(None, prefix, back))

    @rt("/rules/edit", methods=["get"])
    def get(prefix: str):
        rule = next((r for r in rules_service.get_settlement_rules() if r.prefix == prefix), None)
        if rule is None:
            return RedirectResponse("/rules", status_code=303)
        return page(f"Edit rule {prefix}", _rule_form(rule))

    @rt("/rules/save", methods=["post"])
    async def post(req):
        f = await req.form()
        prefix = str(f.get("prefix", "")).strip().upper()
        if not prefix:
            return RedirectResponse("/rules", status_code=303)
        review_column = str(f.get("review_column", "")).strip()
        rule = SettlementRule(
            prefix=prefix,
            balance_threshold=_num(f.get("balance_threshold")),
            z_high=_num(f.get("z_high")), ak_high=_num(f.get("ak_high")),
            z_low=_num(f.get("z_low")), ak_low=_num(f.get("ak_low")),
            review_column=int(review_column) if review_column.isdigit() else None,
            value_to_review=str(f.get("value_to_review", "")).strip(),
            z_greater_than_threshold="z_greater_than_threshold" in f,
            z_lower_than_threshold="z_lower_than_threshold" in f,
            copy_z_to_ak="copy_z_to_ak" in f, mark_am="mark_am" in f, mark_aq="mark_aq" in f,
            enabled="enabled" in f,
            description=str(f.get("description", "")).strip(),
        )
        original = str(f.get("original", ""))
        rules, tiers = rules_service.load_rules()
        if original:
            rules = [rule if r.prefix == original else r for r in rules]
        elif any(r.prefix == prefix for r in rules):
            rules = [rule if r.prefix == prefix else r for r in rules]
        else:
            rules.append(rule)
        rules_service.save_rules(rules, tiers)
        return RedirectResponse(_safe_back(str(f.get("back", "/rules"))), status_code=303)

    @rt("/rules/delete", methods=["post"])
    def post(prefix: str):
        rules_service.delete_settlement_rule(prefix)
        return RedirectResponse("/rules", status_code=303)

    @rt("/tiers/save", methods=["post"])
    async def post(req):
        f = await req.form()
        index = int(_num(f.get("index"), -1))
        if f.get("action") == "delete":
            rules_service.delete_payment_tier(index)
            return RedirectResponse("/rules", status_code=303)
        max_raw = str(f.get("max_settlement", "")).strip().lower()
        tier = PaymentTier(
            min_settlement=_num(f.get("min_settlement")),
            max_settlement=float("inf") if max_raw in ("inf", "") else _num(max_raw),
            min_payment=_num(f.get("min_payment")),
            max_term_default=int(_num(f.get("max_term_default"))),
            max_term_lpl=int(_num(f.get("max_term_lpl"))),
        )
        if index >= 0:
            rules_service.update_payment_tier(index, tier)
        else:
            rules_service.add_payment_tier(tier)
        return RedirectResponse("/rules", status_code=303)

    # ---------- Passwords ----------
    @rt("/passwords", methods=["get"])
    def get(saved: str = ""):
        entries = load_passwords()
        settings = load_app_settings()
        def delivery_select(value):
            return Select(*[Option(label, value=k, selected=k == value) for k, label in DELIVERY_LABELS.items()],
                          name="delivery_method")
        return page(
            "Passwords",
            P("Saved.", cls="ok") if saved else None,
            P(Small("Stored in data/passwords.json on this computer (ignored by git). "
                    "Companies not listed here are exported without a password.", cls="muted")),
            Form(
                Table(
                    Thead(Tr(Th("Company (col A)"), Th("Delivery"), Th("Password (blank = default)"), Th("Delete"))),
                    Tbody(*[Tr(
                        Td(Input(name="company", value=cp.company, readonly=True)),
                        Td(delivery_select(cp.delivery_method)),
                        Td(Input(type="password", name="password", value=cp.password, autocomplete="off")),
                        Td(Input(type="checkbox", name="delete", value=cp.company)),
                    ) for cp in entries],
                    Tr(Td(Input(name="company", placeholder="New company")),
                       Td(delivery_select(DELIVERY_REQUIRES_PASSWORD)),
                       Td(Input(type="password", name="password", autocomplete="off")), Td(""))),
                    cls="compact"),
                Button("Save passwords", type="submit"),
                method="post", action="/passwords",
            ),
            H3("Default password"),
            Form(
                Grid(Input(type="password", name="default_password", value=settings.default_password,
                           autocomplete="off", placeholder="Default password"),
                     Button("Save default", type="submit")),
                method="post", action="/passwords/default",
            ),
        )

    @rt("/passwords", methods=["post"])
    async def post(req):
        f = await req.form()
        companies, methods, pwds = f.getlist("company"), f.getlist("delivery_method"), f.getlist("password")
        to_delete = set(f.getlist("delete"))
        result: list[CompanyPassword] = []
        seen = set()
        for company, method, pwd in zip(companies, methods, pwds):
            company = str(company).strip().upper()
            if not company or company in to_delete or company in seen:
                continue
            seen.add(company)
            method = method if method in DELIVERY_LABELS else DELIVERY_REQUIRES_PASSWORD
            result.append(CompanyPassword(
                company=company, password=str(pwd).strip(),
                # Same as the desktop app: every listed company is protected
                # (SFTP entries fall back to the default password).
                requires_password=True, delivery_method=method))
        save_passwords(result)
        return RedirectResponse("/passwords?saved=1", status_code=303)

    @rt("/passwords/default", methods=["post"])
    def post(default_password: str = ""):
        save_app_settings(AppSettings(default_password=default_password))
        return RedirectResponse("/passwords?saved=1", status_code=303)

    # ---------- History ----------
    @rt("/history", methods=["get"])
    def get():
        entries = load_history()
        return page(
            "History",
            P("No runs yet.", cls="muted") if not entries else Table(
                Thead(Tr(Th("Date"), Th("Files"), Th("Duration (s)"), Th("Companies"), Th("Rules applied"))),
                Tbody(*[Tr(
                    Td(e.get("timestamp", "")), Td(e.get("files_created", 0)), Td(e.get("duration_seconds", 0)),
                    Td(", ".join(e.get("companies_found", []))),
                    Td(", ".join(f"{k}: {v}" for k, v in (e.get("rules_applied") or {}).items())),
                ) for e in entries]),
                cls="compact"),
        )
