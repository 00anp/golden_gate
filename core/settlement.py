"""Pure settlement logic: no openpyxl, no files, no globals.

Every function here takes plain values and returns new values, so the
rules can be tested and reused (desktop app, web app) without a workbook.
Column names used in the docs: SIF % = col Z, Lump Sum % = col AK,
Prelit = col AM, Precharge Off = col AQ.
"""
import math
from collections.abc import Sequence
from dataclasses import dataclass

from core.helpers import ceiling
from core.models import PaymentTier, SettlementRule
from core.rules_engine import get_payment_tier

CellValue = str | int | float | bool | None


@dataclass(frozen=True)
class SettlementDecision:
    """What a rule decides for one account. None means "leave the cell as is"."""
    sif_pct: float | None = None
    lump_sum_pct: float | None = None
    mark_prelit: bool = False
    mark_precharge_off: bool = False


@dataclass(frozen=True)
class PaymentTerms:
    min_payment: float
    max_term: int


def decide_settlement(
    rule: SettlementRule | None,
    balance: float,
    sif_pct: float,
    review_value: CellValue,
    cutoff: float,
) -> SettlementDecision:
    """Applies one settlement rule to one account.

    rule:         the rule selected for the account (None if no rule matches)
    balance:      account balance (col L)
    sif_pct:      current SIF % (col Z)
    review_value: value of the rule's review column, if it has one
    cutoff:       SIF % cutoff used by the "SIF > / SIF <=" options (0.45)
    """
    if rule is None:
        return SettlementDecision(lump_sum_pct=sif_pct)

    if rule.review_column is not None and review_value == rule.value_to_review:
        return SettlementDecision(mark_prelit=True)

    if rule.copy_z_to_ak:
        return SettlementDecision(lump_sum_pct=sif_pct)

    at_cutoff = math.isclose(sif_pct, cutoff, abs_tol=1e-9)
    above_cutoff = sif_pct > cutoff and not at_cutoff
    high = (rule.z_high, rule.ak_high)
    low = (rule.z_low, rule.ak_low)
    pct: tuple[float | None, float | None] = (None, None)
    handled = False

    if rule.z_greater_than_threshold:
        if above_cutoff:
            pct = high if balance > rule.balance_threshold else low
        handled = True

    if rule.z_lower_than_threshold:
        if at_cutoff:
            pct = (None, rule.ak_high) if rule.balance_threshold > 0 else high
        elif sif_pct < cutoff:
            pct = (None, sif_pct)
        else:
            pct = high if balance > rule.balance_threshold else low
        handled = True

    if not handled:
        pct = high if balance >= rule.balance_threshold else low

    return SettlementDecision(
        sif_pct=pct[0],
        lump_sum_pct=pct[1],
        mark_prelit=rule.mark_am,
        mark_precharge_off=rule.mark_aq,
    )


def amount(balance: float, pct: float) -> int:
    """balance * pct rounded up to whole dollars (Settlement / Lump Sum Offer)."""
    return ceiling(balance * pct)


def payment_terms(tiers: Sequence[PaymentTier], settlement: float, prefix: str) -> PaymentTerms | None:
    """Min payment and max term for a settlement amount. LPL accounts use
    the LPL max term. None when no tier covers the amount."""
    tier = get_payment_tier(tiers, settlement)
    if tier is None:
        return None
    term = tier.max_term_lpl if prefix.startswith("LPL") else tier.max_term_default
    return PaymentTerms(min_payment=tier.min_payment, max_term=term)


def format_reference(company: str, reference: str) -> str:
    """Col B formatting that depends on the company in col A."""
    if company in ("NDR", "LORG"):
        return reference.replace("DS", "DS-")
    if company in ("BEYOND", "FLLG"):
        return reference.replace("P", "P-")
    return reference
