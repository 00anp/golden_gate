import json
import math

import pytest

from core.models import PaymentTier, SettlementRule
from core.rules_engine import (
    DEFAULT_PAYMENT_TIERS,
    DEFAULT_SETTLEMENT_RULES,
    get_payment_tier,
    get_rule,
    load_rules,
    save_rules,
)


# ---------------------------------------------------------------- get_rule

@pytest.mark.parametrize("prefix", [r.prefix for r in DEFAULT_SETTLEMENT_RULES])
def test_get_rule_finds_every_default_prefix(default_rules, prefix):
    rule = get_rule(default_rules, prefix + "00123")
    assert rule is not None
    assert rule.prefix == prefix


def test_get_rule_is_case_insensitive(default_rules):
    assert get_rule(default_rules, "vil123").prefix == "VIL"


def test_get_rule_matches_start_only(default_rules):
    assert get_rule(default_rules, "XVIL123") is None


def test_get_rule_unknown_prefix(default_rules):
    assert get_rule(default_rules, "ZZZ999") is None
    assert get_rule(default_rules, "") is None


def test_get_rule_first_match_wins():
    rules = [
        SettlementRule("VIL", 5000, 0.45, 0.40, 0.50, 0.45, description="first"),
        SettlementRule("VIL", 20000, 0.45, 0.40, 0, 0, description="second"),
    ]
    assert get_rule(rules, "VIL1").description == "first"


@pytest.mark.xfail(strict=True, reason="BUG: get_rule ignores rule.enabled, so "
                   "unchecking a rule in the Rules tab has no effect")
def test_get_rule_skips_disabled_rules():
    rules = [SettlementRule("OLU", 5000, 0.45, 0.40, 0.50, 0.45, enabled=False)]
    assert get_rule(rules, "OLU1") is None


# -------------------------------------------------------- get_payment_tier

@pytest.mark.parametrize("settlement, expected", [
    # settlement: (min_payment, max_term_default, max_term_lpl)
    (0,      (50, 6, 12)),
    (999,    (50, 6, 12)),
    (1000,   (50, 12, 12)),
    (2500,   (50, 12, 12)),
    (2501,   (50, 18, 24)),
    (5000,   (50, 18, 24)),
    (5001,   (75, 24, 24)),
    (7500,   (75, 24, 24)),
    (7501,   (100, 30, 24)),
    (10000,  (100, 30, 24)),
    (10001,  (125, 36, 24)),
    (15000,  (125, 36, 24)),
    (15001,  (200, 36, 24)),
    (25000,  (200, 36, 24)),
    (25001,  (250, 36, 24)),
    (1_000_000, (250, 36, 24)),
])
def test_payment_tier_boundaries(default_tiers, settlement, expected):
    tier = get_payment_tier(default_tiers, settlement)
    assert (tier.min_payment, tier.max_term_default, tier.max_term_lpl) == expected


def test_payment_tier_negative_settlement(default_tiers):
    assert get_payment_tier(default_tiers, -1) is None


def test_default_tiers_cover_all_whole_dollar_settlements(default_tiers):
    """Settlements are always ceil()'d to whole dollars, so the cent gaps
    between tiers (999.99 -> 1000, 2500 -> 2500.01) never matter."""
    for s in range(0, 30001):
        assert get_payment_tier(default_tiers, s) is not None, s


# ------------------------------------------------------ load / save rules

def test_load_rules_missing_file_returns_defaults(rules_path):
    rules, tiers = load_rules()
    assert rules == DEFAULT_SETTLEMENT_RULES
    assert tiers == DEFAULT_PAYMENT_TIERS


def test_load_rules_empty_file_returns_defaults(rules_path):
    rules_path.parent.mkdir(parents=True)
    rules_path.write_text("")
    assert load_rules() == (DEFAULT_SETTLEMENT_RULES, DEFAULT_PAYMENT_TIERS)


def test_load_rules_corrupt_json_returns_defaults(rules_path):
    rules_path.parent.mkdir(parents=True)
    rules_path.write_text("{not json")
    assert load_rules() == (DEFAULT_SETTLEMENT_RULES, DEFAULT_PAYMENT_TIERS)


def test_load_rules_empty_lists_fall_back_to_defaults(rules_path):
    rules_path.parent.mkdir(parents=True)
    rules_path.write_text(json.dumps({"settlement_rules": [], "payment_tiers": []}))
    assert load_rules() == (DEFAULT_SETTLEMENT_RULES, DEFAULT_PAYMENT_TIERS)


def test_save_then_load_round_trips_core_fields(rules_path):
    rules = [SettlementRule("ABC", 1234, 0.41, 0.36, 0.51, 0.46,
                            mark_am=True, mark_aq=True, copy_z_to_ak=False,
                            enabled=False, description="test")]
    tiers = [PaymentTier(0, 100, 10, 1, 2), PaymentTier(100.01, float("inf"), 20, 3, 4)]
    save_rules(rules, tiers)

    on_disk = json.loads(rules_path.read_text())
    assert on_disk["payment_tiers"][1]["max_settlement"] == "inf"

    loaded_rules, loaded_tiers = load_rules()
    assert loaded_tiers == tiers
    assert math.isinf(loaded_tiers[1].max_settlement)
    r = loaded_rules[0]
    assert (r.prefix, r.balance_threshold, r.z_high, r.ak_high, r.z_low, r.ak_low,
            r.mark_am, r.mark_aq, r.enabled, r.description) == \
           ("ABC", 1234, 0.41, 0.36, 0.51, 0.46, True, True, False, "test")


@pytest.mark.xfail(strict=True, reason="BUG: rules.json drops review_column, "
                   "value_to_review, z_greater_than_threshold and "
                   "z_lower_than_threshold, so FFAM/GAM/SMF/VIL/CKS/CAV lose "
                   "their special logic once rules are saved")
def test_save_then_load_keeps_special_flags(rules_path):
    save_rules(DEFAULT_SETTLEMENT_RULES, DEFAULT_PAYMENT_TIERS)
    loaded, _ = load_rules()
    assert loaded == DEFAULT_SETTLEMENT_RULES
