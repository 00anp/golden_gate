"""Settlement rules and payment tiers stored in SQLite."""
import math
import sqlite3

from core.models import PaymentTier, SettlementRule

_RULE_FIELDS: tuple[str, ...] = (
    "prefix", "balance_threshold", "z_high", "ak_high", "z_low", "ak_low", "review_column",
    "value_to_review", "z_greater_than_threshold", "z_lower_than_threshold", "mark_am", "mark_aq",
    "copy_z_to_ak", "enabled", "description",
)
_BOOL_FIELDS: frozenset[str] = frozenset({
    "z_greater_than_threshold", "z_lower_than_threshold", "mark_am", "mark_aq", "copy_z_to_ak", "enabled"})


def _row_to_rule(row: sqlite3.Row) -> SettlementRule:
    values = {f: (bool(row[f]) if f in _BOOL_FIELDS else row[f]) for f in _RULE_FIELDS}
    return SettlementRule(id=row["id"], **values)


def _rule_values(rule: SettlementRule) -> tuple:
    return tuple(int(getattr(rule, f)) if f in _BOOL_FIELDS else getattr(rule, f) for f in _RULE_FIELDS)


def list_rules(conn: sqlite3.Connection) -> list[SettlementRule]:
    """All rules in creation order (the order matters for rule selection)."""
    return [_row_to_rule(r) for r in conn.execute("SELECT * FROM settlement_rules ORDER BY id")]


def get_rule(conn: sqlite3.Connection, rule_id: int) -> SettlementRule | None:
    row = conn.execute("SELECT * FROM settlement_rules WHERE id = ?", (rule_id,)).fetchone()
    return _row_to_rule(row) if row else None


def insert_rule(conn: sqlite3.Connection, rule: SettlementRule) -> int:
    cols = ", ".join(_RULE_FIELDS)
    marks = ", ".join("?" for _ in _RULE_FIELDS)
    cur = conn.execute(f"INSERT INTO settlement_rules ({cols}) VALUES ({marks})", _rule_values(rule))
    return int(cur.lastrowid)


def update_rule(conn: sqlite3.Connection, rule_id: int, rule: SettlementRule) -> None:
    assignments = ", ".join(f"{f} = ?" for f in _RULE_FIELDS)
    conn.execute(f"UPDATE settlement_rules SET {assignments} WHERE id = ?", (*_rule_values(rule), rule_id))


def set_rule_enabled(conn: sqlite3.Connection, rule_id: int, enabled: bool) -> None:
    conn.execute("UPDATE settlement_rules SET enabled = ? WHERE id = ?", (int(enabled), rule_id))


def delete_rule(conn: sqlite3.Connection, rule_id: int) -> None:
    conn.execute("DELETE FROM settlement_rules WHERE id = ?", (rule_id,))


def _row_to_tier(row: sqlite3.Row) -> PaymentTier:
    return PaymentTier(
        id=row["id"],
        min_settlement=row["min_settlement"],
        max_settlement=math.inf if row["max_settlement"] is None else row["max_settlement"],
        min_payment=row["min_payment"],
        max_term_default=row["max_term_default"],
        max_term_lpl=row["max_term_lpl"],
    )


def _tier_values(tier: PaymentTier) -> tuple:
    upper = None if math.isinf(tier.max_settlement) else tier.max_settlement
    return (tier.min_settlement, upper, tier.min_payment, tier.max_term_default, tier.max_term_lpl)


def list_tiers(conn: sqlite3.Connection) -> list[PaymentTier]:
    return [_row_to_tier(r) for r in conn.execute("SELECT * FROM payment_tiers ORDER BY min_settlement, id")]


def get_tier(conn: sqlite3.Connection, tier_id: int) -> PaymentTier | None:
    row = conn.execute("SELECT * FROM payment_tiers WHERE id = ?", (tier_id,)).fetchone()
    return _row_to_tier(row) if row else None


def insert_tier(conn: sqlite3.Connection, tier: PaymentTier) -> int:
    cur = conn.execute(
        "INSERT INTO payment_tiers (min_settlement, max_settlement, min_payment, max_term_default, max_term_lpl)"
        " VALUES (?, ?, ?, ?, ?)", _tier_values(tier))
    return int(cur.lastrowid)


def update_tier(conn: sqlite3.Connection, tier_id: int, tier: PaymentTier) -> None:
    conn.execute(
        "UPDATE payment_tiers SET min_settlement = ?, max_settlement = ?, min_payment = ?,"
        " max_term_default = ?, max_term_lpl = ? WHERE id = ?", (*_tier_values(tier), tier_id))


def delete_tier(conn: sqlite3.Connection, tier_id: int) -> None:
    conn.execute("DELETE FROM payment_tiers WHERE id = ?", (tier_id,))
