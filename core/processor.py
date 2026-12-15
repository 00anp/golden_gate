from collections.abc import Callable, Sequence

import openpyxl

from core.helpers import HEADERS, col_letter_to_index, safe_float, safe_str
from core.models import PaymentTier, SettlementRule, SettlementSettings
from core.rules_engine import load_rules, select_rule
from core.settlement import amount, decide_settlement, format_reference, payment_terms
from core.settlement_settings import load_settlement_settings


ProgressFn = Callable[[float], None]
StatusFn = Callable[[str], None]


def apply_settlement_rules(ws, row: int, settlement_rules: Sequence[SettlementRule],
                           settings: SettlementSettings) -> SettlementRule | None:
    """Reads one row, decides with core.settlement.decide_settlement and
    writes the result back. Returns the rule that was used (or None)."""
    c = settings.col
    prefix: str = safe_str(ws.cell(row=row, column=c("customer_prefix")).value)
    balance: float = safe_float(ws.cell(row=row, column=c("balance")).value)
    sif_pct: float = safe_float(ws.cell(row=row, column=c("sif_pct")).value)

    rule = select_rule(settlement_rules, prefix, balance)
    review_value = (ws.cell(row=row, column=rule.review_column).value
                    if rule is not None and rule.review_column is not None else None)
    decision = decide_settlement(rule, balance, sif_pct, review_value, settings.sif_cutoff)

    if decision.sif_pct is not None:
        ws.cell(row=row, column=c("sif_pct")).value = decision.sif_pct
    if decision.lump_sum_pct is not None:
        ws.cell(row=row, column=c("lump_sum_pct")).value = decision.lump_sum_pct
    if decision.mark_prelit:
        ws.cell(row=row, column=c("prelit")).value = "X"
    if decision.mark_precharge_off:
        ws.cell(row=row, column=c("precharge_off")).value = "X"
    return rule


def apply_payment_terms(ws, row: int, settlement: float, payment_tiers: Sequence[PaymentTier],
                        settings: SettlementSettings) -> None:
    c = settings.col
    prefix: str = safe_str(ws.cell(row=row, column=c("customer_prefix")).value)
    terms = payment_terms(payment_tiers, settlement, prefix)
    if terms is None:
        return
    ws.cell(row=row, column=c("min_payment")).value = terms.min_payment
    ws.cell(row=row, column=c("max_term")).value = terms.max_term


def process_file(input_path: str, progress_callback: ProgressFn | None = None,
                 status_callback: StatusFn | None = None) -> tuple[openpyxl.Workbook, dict[str, int]]:
    if status_callback:
        status_callback("Opening file...")
    if progress_callback:
        progress_callback(0.0)
    wb = openpyxl.load_workbook(input_path)
    return process_workbook(wb, progress_callback, status_callback)


def process_workbook(
    wb: openpyxl.Workbook,
    progress_callback: ProgressFn | None = None,
    status_callback: StatusFn | None = None,
    *,
    rules: Sequence[SettlementRule] | None = None,
    tiers: Sequence[PaymentTier] | None = None,
    settings: SettlementSettings | None = None,
) -> tuple[openpyxl.Workbook, dict[str, int]]:
    """Applies the business rules to an already-loaded workbook (in place).

    rules / tiers / settings are passed in by the web app (stored in SQLite).
    When omitted they are loaded from data/*.json (desktop app)."""

    def update(pct: float, msg: str) -> None:
        if status_callback:
            status_callback(msg)
        if progress_callback:
            progress_callback(pct)

    if rules is None or tiers is None:
        json_rules, json_tiers = load_rules()
        rules = json_rules if rules is None else rules
        tiers = json_tiers if tiers is None else tiers
    settlement_rules, payment_tiers = rules, tiers
    settings = settings if settings is not None else load_settlement_settings()
    c = settings.col
    ws = wb.active

    rules_applied: dict[str, int] = {}

    update(0.05, "Renaming headers...")
    for col_letter, name in HEADERS.items():
        ws.cell(row=1, column=col_letter_to_index(col_letter)).value = name
    
    last_row = ws.max_row
    total_rows = max(last_row - 1, 1)

    update(0.10, f"Processing {total_rows} data rows...")

    for i in range(2, last_row + 1):
        col_a = safe_str(ws.cell(row=i, column=1).value)
        col_b = str(ws.cell(row=i, column=2).value or "")
        # Format col B according to col A
        formatted = format_reference(col_a, col_b)
        if formatted != col_b:
            ws.cell(row=i, column=2).value = formatted
        #Copy col R to col AP
        ws.cell(row=i, column=42).value = ws.cell(row=i, column=18).value
        # Copy col AD to col AO
        ws.cell(row=i, column=41).value = ws.cell(row=i, column=30).value

        rule = apply_settlement_rules(ws, i, settlement_rules, settings)
        if rule is not None:
            rules_applied[rule.prefix] = rules_applied.get(rule.prefix, 0) + 1

        z_val  = safe_float(ws.cell(row=i, column=c("sif_pct")).value)
        ak_val = safe_float(ws.cell(row=i, column=c("lump_sum_pct")).value)
        balance = safe_float(ws.cell(row=i, column=c("balance")).value)

        settlement = amount(balance, z_val)
        ws.cell(row=i, column=c("settlement")).value = settlement

        lump_sum = amount(balance, ak_val)
        ws.cell(row=i, column=c("lump_sum")).value = lump_sum

        apply_payment_terms(ws, i, settlement, payment_tiers, settings)
        # Copy col AE to col AN
        ws.cell(row=i, column=40).value = ws.cell(row=i, column=31).value

        progress_pct = 0.10 + (0.70 * (i - 1) / total_rows)
        if i % 50 == 0 or i == last_row:
            update(progress_pct, f"Processing row {i} of {last_row}...")
    
    update(0.85, "Business logic applied successfully.")
    return wb, rules_applied
