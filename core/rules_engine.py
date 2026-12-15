import json
import os
from collections.abc import Sequence
from core.models import SettlementRule, PaymentTier


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES_PATH = os.path.join(BASE_DIR, "data", "rules.json")

DEFAULT_SETTLEMENT_RULES: list[SettlementRule] = [
    SettlementRule("VIL",  5000, 0.45, 0.40, 0.50, 0.45, review_column=32, mark_am=True, value_to_review="PRELIT", enabled=True, description="VIL — threshold $5,000"),
    SettlementRule("CKS",  5000, 0.45, 0.40, 0.50, 0.45, review_column=32, mark_am=True, value_to_review="PRELIT", enabled=True, description="CKS — threshold $5,000"),
    SettlementRule("FFAM", 5000, 0.45, 0.40, 0.50, 0.45, z_greater_than_threshold=True, enabled=True, description="FFAM — only applies if Z > 0.45"),
    SettlementRule("OLU",  5000, 0.45, 0.40, 0.50, 0.45, enabled=True, description="OLU — threshold $5,000"),
    SettlementRule("OLI",  5000, 0.45, 0.40, 0.50, 0.45, enabled=True, description="OLI — threshold $5,000"),
    SettlementRule("CAG",  5000, 0.45, 0.40, 0.50, 0.45, enabled=True, description="CAG — threshold $5,000"),
    SettlementRule("LPL",  0,    0.45, 0.45, 0.45, 0.45, mark_aq=True, enabled=True, description="LPL — fixed rate, mark AQ"),
    SettlementRule("GAM",  1250, 0.45, 0.40, 0.50, 0.45, z_lower_than_threshold=True, enabled=True, description="GAM — threshold $1,250"),
    SettlementRule("SMF",  0,    0.50, 0.45, 0.50, 0.45, z_lower_than_threshold=True, enabled=True, description="SMF — fixed rate Z=0.50"),
    SettlementRule("SCS",  1250, 0.45, 0.40, 0.50, 0.45, enabled=True, description="SCS — threshold $1,250"),
    SettlementRule("RSG",  0,    0.60, 0.55, 0.60, 0.55, mark_am=True, enabled=True, description="RSG — mark AM, Z=0.60"),
    SettlementRule("NDH",  0,    0,    0,    0,    0,    copy_z_to_ak=True, enabled=True, description="NDH — copy Z to AK"),
    SettlementRule("GSG",  0,    0,    0,    0,    0,    copy_z_to_ak=True, enabled=True, description="GSG — copy Z to AK"),
    SettlementRule("CAV",  0,    0,    0,    0,    0,    review_column=19, mark_am=True, value_to_review="7GMC01", copy_z_to_ak=True, enabled=True, description="CAV — mark AM if 7GMC01, else copy Z to AK"),
    SettlementRule("CAQ",  0,    0,    0,    0,    0,    copy_z_to_ak=True, enabled=True, description="CAQ — copy Z to AK"),
    SettlementRule("CSF",  0,    0,    0,    0,    0,    copy_z_to_ak=True, enabled=True, description="CSF — copy Z to AK"),
]

DEFAULT_PAYMENT_TIERS: list[PaymentTier] = [
    PaymentTier(0,        999.99,   50,  6,  12),
    PaymentTier(1000,     2500,     50,  12, 12),
    PaymentTier(2500.01,  5000,     50,  18, 24),
    PaymentTier(5000.01,  7500,     75,  24, 24),
    PaymentTier(7500.01,  10000,    100, 30, 24),
    PaymentTier(10000.01, 15000,    125, 36, 24),
    PaymentTier(15000.01, 25000,    200, 36, 24),
    PaymentTier(25000.01, float("inf"), 250, 36, 24),
]


def _rule_to_dict(rule: SettlementRule) -> dict:
    return {
        "prefix": rule.prefix,
        "balance_threshold": rule.balance_threshold,
        "z_high": rule.z_high,
        "ak_high": rule.ak_high,
        "z_low": rule.z_low,
        "ak_low": rule.ak_low,
        "review_column": rule.review_column,
        "value_to_review": rule.value_to_review,
        "z_greater_than_threshold": rule.z_greater_than_threshold,
        "z_lower_than_threshold": rule.z_lower_than_threshold,
        "mark_am": rule.mark_am,
        "mark_aq": rule.mark_aq,
        "copy_z_to_ak": rule.copy_z_to_ak,
        "enabled": rule.enabled,
        "description": rule.description,
    }


def _dict_to_rule(rule: dict) -> SettlementRule:
    # Older rules.json files didn't save these fields. Fall back to the
    # built-in default for the same prefix so those rules keep their logic.
    default = next((r for r in DEFAULT_SETTLEMENT_RULES if r.prefix == rule["prefix"]), None)

    def fallback(key: str, empty):
        if key in rule:
            return rule[key]
        return getattr(default, key) if default else empty

    return SettlementRule(
        prefix=rule["prefix"],
        balance_threshold=rule["balance_threshold"],
        z_high=rule["z_high"],
        ak_high=rule["ak_high"],
        z_low=rule["z_low"],
        ak_low=rule["ak_low"],
        review_column=fallback("review_column", None),
        value_to_review=fallback("value_to_review", ""),
        z_greater_than_threshold=fallback("z_greater_than_threshold", False),
        z_lower_than_threshold=fallback("z_lower_than_threshold", False),
        mark_am=rule.get("mark_am", False),
        mark_aq=rule.get("mark_aq", False),
        copy_z_to_ak=rule.get("copy_z_to_ak", False),
        enabled=rule.get("enabled", True),
        description=rule.get("description", ""),
    )

def _tier_to_dict(tier: PaymentTier) -> dict:
    return {
        "min_settlement": tier.min_settlement,
        "max_settlement": tier.max_settlement if tier.max_settlement != float("inf") else "inf",
        "min_payment": tier.min_payment,
        "max_term_default": tier.max_term_default,
        "max_term_lpl": tier.max_term_lpl,
    }

def _dict_to_tier(tier: dict) -> PaymentTier:
    max_settlement = float("inf") if tier["max_settlement"] == "inf" else tier["max_settlement"]
    return PaymentTier(
        min_settlement=tier["min_settlement"],
        max_settlement=max_settlement,
        min_payment=tier["min_payment"],
        max_term_default=tier["max_term_default"],
        max_term_lpl=tier["max_term_lpl"],
    )


def load_rules()->tuple[list[SettlementRule], list[PaymentTier]]:
    """Loads rules from JSON. If they don't exist, uses default and saves."""
    if not os.path.exists(RULES_PATH) or os.path.getsize(RULES_PATH) == 0:
        return (list(DEFAULT_SETTLEMENT_RULES), list(DEFAULT_PAYMENT_TIERS))

    try:
        with open(RULES_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            settlement_rules:list = [_dict_to_rule(rule) for rule in data.get("settlement_rules", [])]
            payment_tiers:list = [_dict_to_tier(tier) for tier in data.get("payment_tiers", [])]

            if not settlement_rules:
                settlement_rules = list(DEFAULT_SETTLEMENT_RULES)
            if not payment_tiers:
                payment_tiers = list(DEFAULT_PAYMENT_TIERS)
            
            return(settlement_rules, payment_tiers)
        
    except (json.JSONDecodeError, KeyError):
        
        return (list(DEFAULT_SETTLEMENT_RULES), list(DEFAULT_PAYMENT_TIERS))
    

def save_rules(settlement_rules:list, payment_tiers:list):
    """Saves the current rules in json format"""
    data:dict = {
        "settlement_rules": [_rule_to_dict(rule) for rule in settlement_rules],
        "payment_tiers":    [_tier_to_dict(tier) for tier in payment_tiers],
        }
    os.makedirs(os.path.dirname(RULES_PATH), exist_ok=True)
    with open(RULES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def matching_rules(settlement_rules: Sequence[SettlementRule], prefix: str) -> list[SettlementRule]:
    """Enabled rules whose prefix is the start of `prefix` (col Q),
    in their original order."""
    prefix_upper = prefix.upper()
    return [r for r in settlement_rules if r.enabled and prefix_upper.startswith(r.prefix.upper())]


def get_rule(settlement_rules: Sequence[SettlementRule], prefix: str) -> SettlementRule | None:
    """First enabled rule whose prefix matches. Disabled rules are ignored."""
    matches = matching_rules(settlement_rules, prefix)
    return matches[0] if matches else None


def select_rule(settlement_rules: Sequence[SettlementRule], prefix: str, balance: float) -> SettlementRule | None:
    """Picks the rule for one account.

    Only enabled rules whose prefix matches are considered, and the longest
    (most specific) prefix wins. When several rules share that prefix, e.g.
    VIL with thresholds 5,000 and 20,000, the one with the highest threshold
    that the balance reaches is used; balances below every threshold use
    the rule with the lowest threshold."""
    matches = matching_rules(settlement_rules, prefix)
    if not matches:
        return None
    longest = max(len(r.prefix) for r in matches)
    same_prefix = [r for r in matches if len(r.prefix) == longest]
    if len(same_prefix) == 1:
        return same_prefix[0]
    reached = [r for r in same_prefix if balance >= r.balance_threshold]
    if reached:
        return max(reached, key=lambda r: r.balance_threshold)
    return min(same_prefix, key=lambda r: r.balance_threshold)


def get_payment_tier(payment_tier: Sequence[PaymentTier], settlement: float) -> PaymentTier | None:
    """Returns threshold based on settlement."""
    for tier in payment_tier:
        if tier.min_settlement <= settlement <= tier.max_settlement:
            return tier
    return None
