import pytest

from core.helpers import HEADERS, col_letter_to_index
from core.models import SettlementSettings
from core.processor import apply_payment_terms, apply_settlement_rules, process_file
from tests.conftest import cell, make_sheet


def run_rule(rules, **row):
    """Apply settlement rules to a one-row sheet and return (Z, AK, AM, AQ)."""
    _, ws = make_sheet([row])
    apply_settlement_rules(ws, 2, rules, SettlementSettings())
    return cell(ws, 2, "Z"), cell(ws, 2, "AK"), cell(ws, 2, "AM"), cell(ws, 2, "AQ")


# ------------------------------------------------------------------------
# apply_settlement_rules: one case per client prefix / branch.
# Expected tuple is (Z, AK, AM, AQ) after the rule runs.
# ------------------------------------------------------------------------

STANDARD_5000 = ["VIL", "CKS", "OLU", "OLI", "CAG"]


@pytest.mark.parametrize("prefix", STANDARD_5000)
@pytest.mark.parametrize("balance, z, ak", [
    (6000, 0.45, 0.40),   # above threshold -> high
    (5000, 0.45, 0.40),   # exactly threshold counts as high (>=)
    (4999.99, 0.50, 0.45),
])
def test_standard_threshold_5000(default_rules, prefix, balance, z, ak):
    got_z, got_ak, am, aq = run_rule(default_rules, Q=f"{prefix}001", L=balance, Z=0.55)
    assert (got_z, got_ak) == (z, ak)
    assert am == ("X" if prefix in ("VIL", "CKS") else None)
    assert aq is None


@pytest.mark.parametrize("balance, z, ak", [
    (1250, 0.45, 0.40),
    (1249, 0.50, 0.45),
])
def test_scs_threshold_1250(default_rules, balance, z, ak):
    assert run_rule(default_rules, Q="SCS1", L=balance, Z=0.6) == (z, ak, None, None)


@pytest.mark.parametrize("prefix", ["VIL", "CKS"])
def test_prelit_review_marks_am_and_stops(default_rules, prefix):
    # AF == "PRELIT" -> only AM is marked; Z untouched, AK left empty.
    assert run_rule(default_rules, Q=f"{prefix}1", L=9000, Z=0.55, AF="PRELIT") == \
        (0.55, None, "X", None)


@pytest.mark.parametrize("z_in, balance, expected", [
    (0.50, 6000, (0.45, 0.40)),   # Z > 45%, balance above threshold
    (0.50, 5000, (0.50, 0.45)),   # Z > 45%, balance at threshold -> low (<=)
    (0.45, 9000, (0.45, None)),   # Z <= 45% -> rule does nothing, AK stays empty
    (0.30, 9000, (0.30, None)),
])
def test_ffam_only_applies_above_45(default_rules, z_in, balance, expected):
    z, ak, am, aq = run_rule(default_rules, Q="FFAM1", L=balance, Z=z_in)
    assert (z, ak) == expected
    assert (am, aq) == (None, None)


@pytest.mark.parametrize("z_in, balance, expected", [
    (0.30, 9000, (0.30, 0.30)),   # Z < 45% -> AK copies Z
    (0.45, 9000, (0.45, 0.40)),   # Z == 45% with threshold -> AK = ak_high only
    (0.50, 1251, (0.45, 0.40)),   # Z > 45%, above threshold
    (0.50, 1250, (0.50, 0.45)),   # Z > 45%, at threshold -> low
])
def test_gam_z_lower_than_threshold(default_rules, z_in, balance, expected):
    z, ak, _, _ = run_rule(default_rules, Q="GAM1", L=balance, Z=z_in)
    assert (z, ak) == expected


@pytest.mark.parametrize("z_in, balance, expected", [
    (0.30, 500, (0.30, 0.30)),    # Z < 45% -> AK copies Z
    (0.45, 500, (0.50, 0.45)),    # Z == 45%, no threshold -> fixed 50/45
    (0.60, 500, (0.50, 0.45)),
    (0.60, 0,   (0.50, 0.45)),
])
def test_smf_fixed_rate(default_rules, z_in, balance, expected):
    z, ak, _, _ = run_rule(default_rules, Q="SMF1", L=balance, Z=z_in)
    assert (z, ak) == expected


@pytest.mark.parametrize("balance", [0, 100, 50000])
def test_lpl_fixed_rate_marks_aq(default_rules, balance):
    assert run_rule(default_rules, Q="LPL1", L=balance, Z=0.3) == (0.45, 0.45, None, "X")


@pytest.mark.parametrize("balance", [0, 100, 50000])
def test_rsg_fixed_rate_marks_am(default_rules, balance):
    assert run_rule(default_rules, Q="RSG1", L=balance, Z=0.3) == (0.60, 0.55, "X", None)


@pytest.mark.parametrize("prefix", ["NDH", "GSG", "CAQ", "CSF"])
def test_copy_z_to_ak(default_rules, prefix):
    assert run_rule(default_rules, Q=f"{prefix}1", L=4000, Z=0.37) == (0.37, 0.37, None, None)


def test_cav_7gmc01_marks_am(default_rules):
    assert run_rule(default_rules, Q="CAV1", L=4000, Z=0.37, S="7GMC01") == \
        (0.37, None, "X", None)


def test_cav_other_copies_z_to_ak(default_rules):
    assert run_rule(default_rules, Q="CAV1", L=4000, Z=0.37, S="OTHER") == \
        (0.37, 0.37, None, None)


@pytest.mark.parametrize("prefix", ["ZZZ1", "", None, "  "])
def test_unknown_prefix_copies_z_to_ak(default_rules, prefix):
    assert run_rule(default_rules, Q=prefix, L=4000, Z=0.42) == (0.42, 0.42, None, None)


def test_prefix_is_trimmed_and_case_insensitive(default_rules):
    assert run_rule(default_rules, Q="  rsg77 ", L=100, Z=0.3) == (0.60, 0.55, "X", None)


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason="BUG: safe_str calls .strip() on numbers, so a numeric "
                   "cell in column Q (or A) crashes processing")
def test_numeric_prefix_does_not_crash(default_rules):
    assert run_rule(default_rules, Q=12345, L=100, Z=0.4) == (0.4, 0.4, None, None)


# ------------------------------------------------------------------------
# apply_payment_terms
# ------------------------------------------------------------------------

@pytest.mark.parametrize("prefix, settlement, payment, term", [
    ("OLU1", 500,   50,  6),
    ("LPL1", 500,   50,  12),
    ("OLU1", 3000,  50,  18),
    ("LPL1", 3000,  50,  24),
    ("OLU1", 9000,  100, 30),
    ("LPL1", 9000,  100, 24),
    ("OLU1", 30000, 250, 36),
])
def test_payment_terms(default_tiers, prefix, settlement, payment, term):
    _, ws = make_sheet([{"Q": prefix}])
    apply_payment_terms(ws, 2, settlement, default_tiers, SettlementSettings())
    assert (cell(ws, 2, "N"), cell(ws, 2, "O")) == (payment, term)


def test_payment_terms_no_tier_leaves_cells(default_tiers):
    _, ws = make_sheet([{"Q": "OLU1", "N": "keep", "O": "keep"}])
    apply_payment_terms(ws, 2, -5, default_tiers, SettlementSettings())
    assert (cell(ws, 2, "N"), cell(ws, 2, "O")) == ("keep", "keep")


# ------------------------------------------------------------------------
# process_file end to end on a saved sample workbook
# ------------------------------------------------------------------------

SAMPLE_ROWS = [
    # 2: VIL above threshold -> Z .45 / AK .40, AM X
    {"A": "NDR", "B": "DS123", "Q": "VIL001", "L": 10000, "Z": 0.55,
     "R": "cbr-1", "AD": "2020-01-01", "AE": "Prev Co"},
    # 3: LPL -> 45/45, AQ X, LPL payment term
    {"A": "BEYOND", "B": "P789", "Q": "LPL001", "L": 3000, "Z": 0.3},
    # 4: unknown prefix -> AK copies Z
    {"A": "OTHER", "B": "DS999", "Q": "ZZZ1", "L": 999, "Z": 0.4},
    # 5: GAM low pct
    {"A": "LORG", "B": "DS5", "Q": "GAM9", "L": 2000, "Z": 0.3},
    # 6: VIL below threshold
    {"A": "FLLG", "B": "P1", "Q": "VIL002", "L": 1000, "Z": 0.55},
]


@pytest.fixture
def processed(use_default_rules, sample_file):
    path = sample_file(SAMPLE_ROWS)
    wb, applied = process_file(path)
    return wb.active, applied


def test_headers_renamed(processed):
    ws, _ = processed
    for letter, name in HEADERS.items():
        assert ws.cell(row=1, column=col_letter_to_index(letter)).value == name


def test_column_b_reformatted_by_company(processed):
    ws, _ = processed
    assert [cell(ws, r, "B") for r in range(2, 7)] == \
        ["DS-123", "P-789", "DS999", "DS-5", "P-1"]


def test_columns_copied(processed):
    ws, _ = processed
    assert cell(ws, 2, "AP") == "cbr-1"        # R -> AP
    assert cell(ws, 2, "AO") == "2020-01-01"   # AD -> AO
    assert cell(ws, 2, "AN") == "Prev Co"      # AE -> AN


@pytest.mark.parametrize("row, z, ak, settlement, lump, payment, term, am, aq", [
    (2, 0.45, 0.40, 4500, 4000, 50, 18, "X", None),
    (3, 0.45, 0.45, 1350, 1350, 50, 12, None, "X"),
    (4, 0.40, 0.40, 400,  400,  50, 6,  None, None),
    (5, 0.30, 0.30, 600,  600,  50, 6,  None, None),
    (6, 0.50, 0.45, 500,  450,  50, 6,  "X", None),
])
def test_row_results(processed, row, z, ak, settlement, lump, payment, term, am, aq):
    ws, _ = processed
    got = tuple(cell(ws, row, c) for c in ("Z", "AK", "M", "AL", "N", "O", "AM", "AQ"))
    assert got == (z, ak, settlement, lump, payment, term, am, aq)


def test_settlement_rounds_up(use_default_rules, sample_file):
    path = sample_file([{"Q": "OLU1", "L": 1001, "Z": 0.4}])  # 1001*.5 = 500.5
    ws = process_file(path)[0].active
    assert cell(ws, 2, "M") == 501
    assert cell(ws, 2, "AL") == 451                         # 1001*.45 = 450.45


def test_rules_applied_counts(processed):
    _, applied = processed
    assert applied == {"VIL": 2, "LPL": 1, "GAM": 1}


def test_callbacks_reach_completion(use_default_rules, sample_file):
    progress, status = [], []
    process_file(sample_file(SAMPLE_ROWS), progress.append, status.append)
    assert progress[0] == 0.0 and progress[-1] == 0.85
    assert progress == sorted(progress)
    assert status[-1] == "Business logic applied successfully."


@pytest.mark.xfail(strict=True, reason="BUG: float error in ceil(balance * pct); "
                   "200 * 0.55 = 110.00000000000001 rounds up to 111")
def test_lump_sum_no_float_overshoot(use_default_rules, sample_file):
    ws = process_file(sample_file([{"Q": "RSG1", "L": 200, "Z": 0.3}]))[0].active
    assert cell(ws, 2, "AL") == 110
