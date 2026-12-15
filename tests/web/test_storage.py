import math

from core.models import PaymentTier, SettlementRule
from web.repositories import history as history_repo, rules as rules_repo, settings as settings_repo
from web.repositories.history import HistoryEntry


def test_first_run_imports_rules_and_tiers(connect):
    with connect() as conn:
        assert len(rules_repo.list_rules(conn)) > 0
        assert math.isinf(rules_repo.list_tiers(conn)[-1].max_settlement)


def test_rule_round_trip_keeps_every_field(connect):
    rule = SettlementRule("TST", 1250, 0.45, 0.4, 0.5, 0.45, review_column=19, value_to_review="7GMC01",
                          z_greater_than_threshold=True, z_lower_than_threshold=True, mark_am=True, mark_aq=True,
                          copy_z_to_ak=True, enabled=False, description="test")
    with connect() as conn:
        rule_id = rules_repo.insert_rule(conn, rule)
        saved = rules_repo.get_rule(conn, rule_id)
    assert saved == SettlementRule(**{**rule.__dict__, "id": rule_id})


def test_toggle_and_delete_rule(connect):
    with connect() as conn:
        rule_id = rules_repo.list_rules(conn)[0].id
        rules_repo.set_rule_enabled(conn, rule_id, False)
        assert rules_repo.get_rule(conn, rule_id).enabled is False
        rules_repo.delete_rule(conn, rule_id)
        assert rules_repo.get_rule(conn, rule_id) is None


def test_tier_round_trip(connect):
    with connect() as conn:
        tier_id = rules_repo.insert_tier(conn, PaymentTier(1, math.inf, 2, 3, 4))
        assert math.isinf(rules_repo.get_tier(conn, tier_id).max_settlement)


def test_file_password_is_stored_encrypted(connect, cipher):
    with connect() as conn:
        assert settings_repo.get_file_password(conn, cipher) is None
        settings_repo.set_file_password(conn, cipher, "Secret-123")
        raw = settings_repo.get_setting(conn, settings_repo.FILE_PASSWORD_KEY)
        assert "Secret-123" not in raw
        assert settings_repo.get_file_password(conn, cipher) == "Secret-123"


def test_sftp_companies_upper_case_and_unique(connect):
    with connect() as conn:
        settings_repo.add_sftp_company(conn, " acme ")
        settings_repo.add_sftp_company(conn, "ACME")
        assert settings_repo.list_sftp_companies(conn) == ["ACME"]
        settings_repo.remove_sftp_company(conn, "ACME")
        assert settings_repo.list_sftp_companies(conn) == []


def test_history(connect):
    entry = HistoryEntry("", "maria", "in.xlsx", 10, 2, 3, ("NDR",), {"VIL": 4}, 1.5)
    with connect() as conn:
        history_repo.add_entry(conn, entry)
        saved = history_repo.list_entries(conn)[0]
    assert (saved.username, saved.companies, saved.rules_applied) == ("maria", ("NDR",), {"VIL": 4})
