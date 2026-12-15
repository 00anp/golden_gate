"""Pure settlement functions (no workbook)."""
import pytest

from core.models import PaymentTier, SettlementRule
from core.settlement import (SettlementDecision, amount, decide_settlement, format_reference,
                             payment_terms)

STD = SettlementRule("OLU", 5000, 0.45, 0.40, 0.50, 0.45)


def test_no_rule_copies_sif_to_lump_sum():
    assert decide_settlement(None, 100, 0.3, None, 0.45) == SettlementDecision(lump_sum_pct=0.3)


@pytest.mark.parametrize("balance, expected", [(6000, (0.45, 0.40)), (4000, (0.50, 0.45))])
def test_standard_threshold(balance, expected):
    d = decide_settlement(STD, balance, 0.6, None, 0.45)
    assert (d.sif_pct, d.lump_sum_pct) == expected


def test_review_value_marks_prelit_only():
    rule = SettlementRule("VIL", 5000, 0.45, 0.40, 0.50, 0.45, review_column=32, value_to_review="PRELIT")
    assert decide_settlement(rule, 9000, 0.5, "PRELIT", 0.45) == SettlementDecision(mark_prelit=True)


def test_cutoff_is_a_parameter():
    rule = SettlementRule("FFAM", 5000, 0.45, 0.40, 0.50, 0.45, z_greater_than_threshold=True)
    assert decide_settlement(rule, 9000, 0.5, None, 0.45).sif_pct == 0.45
    assert decide_settlement(rule, 9000, 0.5, None, 0.55).sif_pct is None


def test_amount_rounds_up_without_float_noise():
    assert amount(200, 0.55) == 110
    assert amount(100.01, 0.5) == 51


def test_payment_terms_lpl():
    tiers = [PaymentTier(0, 1000, 50, 6, 12)]
    assert payment_terms(tiers, 500, "LPL1").max_term == 12
    assert payment_terms(tiers, 500, "OLU1").max_term == 6
    assert payment_terms(tiers, 5000, "OLU1") is None


@pytest.mark.parametrize("company, ref, expected", [
    ("NDR", "DS12", "DS-12"), ("BEYOND", "P7", "P-7"), ("ACME", "DS1", "DS1")])
def test_format_reference(company, ref, expected):
    assert format_reference(company, ref) == expected
