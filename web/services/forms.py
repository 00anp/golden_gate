"""Pure parsing/validation of submitted forms into core models."""
import math
from collections.abc import Mapping

from core.models import PaymentTier, SettlementRule

FormData = Mapping[str, str]


def _float(form: FormData, key: str) -> float:
    raw = str(form.get(key, "")).strip().replace(",", "").replace("$", "")
    if raw == "":
        return 0.0
    value = float(raw)   # ValueError is reported to the user
    if not math.isfinite(value):
        raise ValueError(f"{key} must be a number")
    return value


def _flag(form: FormData, key: str) -> bool:
    return key in form


def parse_rule(form: FormData) -> SettlementRule | str:
    """A SettlementRule from the Add/Edit rule form, or an error message."""
    prefix = str(form.get("prefix", "")).strip().upper()
    if not prefix:
        return "Prefix is required."
    try:
        pcts = {k: _float(form, k) for k in ("z_high", "ak_high", "z_low", "ak_low")}
        threshold = _float(form, "balance_threshold")
    except ValueError:
        return "Threshold and percentages must be numbers."
    if any(not 0 <= v <= 1 for v in pcts.values()):
        return "Percentages must be between 0 and 1 (e.g. 0.45)."
    review_raw = str(form.get("review_column", "")).strip()
    if review_raw and not review_raw.isdigit():
        return "Review column must be a column number (e.g. 32 for AF)."
    return SettlementRule(
        prefix=prefix, balance_threshold=threshold, **pcts,
        review_column=int(review_raw) if review_raw else None,
        value_to_review=str(form.get("value_to_review", "")).strip(),
        z_greater_than_threshold=_flag(form, "z_greater_than_threshold"),
        z_lower_than_threshold=_flag(form, "z_lower_than_threshold"),
        mark_am=_flag(form, "mark_am"), mark_aq=_flag(form, "mark_aq"), copy_z_to_ak=_flag(form, "copy_z_to_ak"),
        enabled=_flag(form, "enabled"), description=str(form.get("description", "")).strip())


def parse_tier(form: FormData) -> PaymentTier | str:
    try:
        max_raw = str(form.get("max_settlement", "")).strip().lower()
        tier = PaymentTier(
            min_settlement=_float(form, "min_settlement"),
            max_settlement=math.inf if max_raw in ("", "inf", "∞") else _float(form, "max_settlement"),
            min_payment=_float(form, "min_payment"),
            max_term_default=int(_float(form, "max_term_default")),
            max_term_lpl=int(_float(form, "max_term_lpl")))
    except ValueError:
        return "All tier values must be numbers (leave Max Settlement empty for no limit)."
    if tier.max_settlement < tier.min_settlement:
        return "Max Settlement must be greater than Min Settlement."
    return tier
