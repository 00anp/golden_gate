import math

from core.models import PaymentTier, SettlementRule
from web.services.forms import parse_rule, parse_tier

RULE_FORM = {"prefix": " vil ", "balance_threshold": "20,000", "z_high": "0.45", "ak_high": "0.4", "z_low": "0",
             "ak_low": "0", "review_column": "32", "value_to_review": "PRELIT", "mark_am": "on", "enabled": "on",
             "description": "VIL - High balance"}


def test_parse_rule():
    rule = parse_rule(RULE_FORM)
    assert isinstance(rule, SettlementRule)
    assert (rule.prefix, rule.balance_threshold, rule.review_column, rule.mark_am, rule.mark_aq, rule.enabled) == \
        ("VIL", 20000, 32, True, False, True)


def test_parse_rule_errors():
    assert parse_rule({**RULE_FORM, "prefix": ""}) == "Prefix is required."
    assert "between 0 and 1" in parse_rule({**RULE_FORM, "z_high": "45"})
    assert "column number" in parse_rule({**RULE_FORM, "review_column": "AF"})


def test_parse_tier_no_upper_limit():
    tier = parse_tier({"min_settlement": "25000.01", "max_settlement": "", "min_payment": "250",
                       "max_term_default": "36", "max_term_lpl": "24"})
    assert isinstance(tier, PaymentTier) and math.isinf(tier.max_settlement)


def test_parse_tier_rejects_inverted_range():
    assert "greater" in parse_tier({"min_settlement": "10", "max_settlement": "5", "min_payment": "1",
                                    "max_term_default": "1", "max_term_lpl": "1"})
