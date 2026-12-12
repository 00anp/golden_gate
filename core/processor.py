import math
import openpyxl
from core.models import SettlementSettings
from core.settlement_settings import load_settlement_settings
from core.rules_engine import load_rules, get_rule, get_payment_tier
from core.helpers import safe_float, safe_str, ceiling, col_letter_to_index, HEADERS


def apply_settlement_rules(ws, row:int, settlement_rules, settings: SettlementSettings):
    c = settings.col
    cutoff:float = settings.sif_cutoff
    tlc_customer_prefix:str = safe_str(ws.cell(row=row, column=c("customer_prefix")).value)
    balance:float = safe_float(ws.cell(row=row, column=c("balance")).value)
    current_pct:float = safe_float(ws.cell(row=row, column=c("sif_pct")).value)
    at_cutoff:bool = math.isclose(current_pct, cutoff, abs_tol=1e-9)

    rule = get_rule(settlement_rules, tlc_customer_prefix)
    handled:bool = False

    if rule is None:
        ws.cell(row=row, column=c("lump_sum_pct")).value = current_pct
        return
    
    if rule.review_column is not None:
        column = ws.cell(row=row, column=rule.review_column).value
        if column == rule.value_to_review:
            ws.cell(row=row, column=c("prelit")).value = "X"
            return
        
    if rule.copy_z_to_ak:
        ws.cell(row=row, column=c("lump_sum_pct")).value = current_pct
        return
    
    if rule.z_greater_than_threshold:
        if current_pct > cutoff and not at_cutoff and balance > rule.balance_threshold:
            ws.cell(row=row, column=c("sif_pct")).value = rule.z_high
            ws.cell(row=row, column=c("lump_sum_pct")).value = rule.ak_high
        elif current_pct > cutoff and not at_cutoff and balance <= rule.balance_threshold:
            ws.cell(row=row, column=c("sif_pct")).value = rule.z_low
            ws.cell(row=row, column=c("lump_sum_pct")).value = rule.ak_low
        handled = True

    if rule.z_lower_than_threshold:
        if at_cutoff:
            if rule.balance_threshold > 0:
                ws.cell(row=row, column=c("lump_sum_pct")).value = rule.ak_high
            else:
                ws.cell(row=row, column=c("sif_pct")).value = rule.z_high
                ws.cell(row=row, column=c("lump_sum_pct")).value = rule.ak_high
        elif current_pct < cutoff:
            ws.cell(row=row, column=c("lump_sum_pct")).value = current_pct
        elif balance > rule.balance_threshold:
            ws.cell(row=row, column=c("sif_pct")).value = rule.z_high
            ws.cell(row=row, column=c("lump_sum_pct")).value = rule.ak_high
        else:
            ws.cell(row=row, column=c("sif_pct")).value = rule.z_low
            ws.cell(row=row, column=c("lump_sum_pct")).value = rule.ak_low
        handled = True

    if not handled:
        if balance >= rule.balance_threshold:
            ws.cell(row=row, column=c("sif_pct")).value = rule.z_high
            ws.cell(row=row, column=c("lump_sum_pct")).value = rule.ak_high
        else:
            ws.cell(row=row, column=c("sif_pct")).value = rule.z_low
            ws.cell(row=row, column=c("lump_sum_pct")).value = rule.ak_low
    
    if rule.mark_am:
        ws.cell(row=row, column=c("prelit")).value = "X"
    
    if rule.mark_aq:
        ws.cell(row=row, column=c("precharge_off")).value = "X"


def apply_payment_terms(ws, row:int, settlement, payment_tiers, settings: SettlementSettings):
    c = settings.col
    tlc_customer_prefix:str = safe_str(ws.cell(row=row, column=c("customer_prefix")).value)
    tier = get_payment_tier(payment_tiers, settlement) 

    if tier is None:
        return

    ws.cell(row=row, column=c("min_payment")).value = tier.min_payment
    if tlc_customer_prefix.startswith("LPL"):
        ws.cell(row=row, column=c("max_term")).value = tier.max_term_lpl
    else:
        ws.cell(row=row, column=c("max_term")).value = tier.max_term_default


def process_file(input_path:str, progress_callback=None, status_callback=None)-> tuple[openpyxl.Workbook, dict[str, int]]:
    if status_callback:
        status_callback("Opening file...")
    if progress_callback:
        progress_callback(0.0)
    wb = openpyxl.load_workbook(input_path)
    return process_workbook(wb, progress_callback, status_callback)


def process_workbook(wb:openpyxl.Workbook, progress_callback=None, status_callback=None)-> tuple[openpyxl.Workbook, dict[str, int]]:
    """Applies the business rules to an already-loaded workbook (in place).
    Used by process_file (desktop) and by the web app, which loads the
    workbook from an upload and may remove rows before processing."""

    def update(pct: float, msg: str):
        if status_callback:
            status_callback(msg)
        if progress_callback:
            progress_callback(pct)

    settlement_rules, payment_tiers = load_rules()
    settings = load_settlement_settings()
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
        #Replace in col B according to col A
        if col_a in ("NDR", "LORG"):
            ws.cell(row=i, column=2).value = col_b.replace("DS", "DS-")
        elif col_a in ("BEYOND", "FLLG"):
            ws.cell(row=i, column=2).value = col_b.replace("P", "P-")
        #Copy col R to col AP
        ws.cell(row=i, column=42).value = ws.cell(row=i, column=18).value
        # Copy col AD to col AO
        ws.cell(row=i, column=41).value = ws.cell(row=i, column=30).value

        tlc_prefix = safe_str(ws.cell(row=i, column=c("customer_prefix")).value)
        rule = get_rule(settlement_rules, tlc_prefix)
        
        if rule is not None:
            rules_applied[rule.prefix] = rules_applied.get(rule.prefix, 0) + 1

        apply_settlement_rules(ws, i, settlement_rules, settings)

        z_val  = safe_float(ws.cell(row=i, column=c("sif_pct")).value)
        ak_val = safe_float(ws.cell(row=i, column=c("lump_sum_pct")).value)
        balance = safe_float(ws.cell(row=i, column=c("balance")).value)

        settlement = ceiling(balance * z_val)
        ws.cell(row=i, column=c("settlement")).value = settlement

        lump_sum = ceiling(balance * ak_val)
        ws.cell(row=i, column=c("lump_sum")).value = lump_sum

        apply_payment_terms(ws, i, settlement, payment_tiers, settings)
        # Copy col AE to col AN
        ws.cell(row=i, column=40).value = ws.cell(row=i, column=31).value

        progress_pct = 0.10 + (0.70 * (i - 1) / total_rows)
        if i % 50 == 0 or i == last_row:
            update(progress_pct, f"Processing row {i} of {last_row}...")
    
    update(0.85, "Business logic applied successfully.")
    return wb, rules_applied
