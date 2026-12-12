"""Shared fixtures: small sample workbooks built in memory with openpyxl.

Column map used by core/processor.py (1-based):
  A=1 company, B=2 ref, L=12 balance, M=13 settlement, N=14 min payment,
  O=15 max term, Q=17 client prefix, R=18, S=19 (CAV review), Z=26 SIF %,
  AD=30, AE=31, AF=32 (VIL/CKS review), AK=37 lump-sum %, AL=38 lump sum,
  AM=39 pre-litigation, AN=40, AO=41, AP=42, AQ=43 pre-charge-off.
"""
import copy

import openpyxl
import pytest

from core import rules_engine
from core.rules_engine import DEFAULT_PAYMENT_TIERS, DEFAULT_SETTLEMENT_RULES

COL = {
    "A": 1, "B": 2, "L": 12, "M": 13, "N": 14, "O": 15, "Q": 17, "R": 18,
    "S": 19, "Z": 26, "AD": 30, "AE": 31, "AF": 32, "AK": 37, "AL": 38,
    "AM": 39, "AN": 40, "AO": 41, "AP": 42, "AQ": 43,
}


def make_sheet(rows):
    """Build a workbook whose active sheet has a header row plus `rows`.

    Each row is a dict of column letter -> value, e.g.
    {"Q": "VIL123", "L": 6000, "Z": 0.5}.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    for letter, idx in COL.items():
        ws.cell(row=1, column=idx).value = f"orig_{letter}"
    for r, data in enumerate(rows, start=2):
        for letter, value in data.items():
            ws.cell(row=r, column=COL[letter]).value = value
    return wb, ws


def cell(ws, row, letter):
    return ws.cell(row=row, column=COL[letter]).value


@pytest.fixture
def default_rules():
    return copy.deepcopy(DEFAULT_SETTLEMENT_RULES)


@pytest.fixture
def default_tiers():
    return copy.deepcopy(DEFAULT_PAYMENT_TIERS)


@pytest.fixture
def use_default_rules(monkeypatch, default_rules, default_tiers):
    """Make process_file use the in-code defaults instead of data/rules.json."""
    monkeypatch.setattr(
        "core.processor.load_rules", lambda: (default_rules, default_tiers)
    )


@pytest.fixture
def rules_path(tmp_path, monkeypatch):
    """Point rules_engine at a temp rules.json so tests never touch data/."""
    path = tmp_path / "data" / "rules.json"
    monkeypatch.setattr(rules_engine, "RULES_PATH", str(path))
    return path


@pytest.fixture
def sample_file(tmp_path):
    """Save a sample workbook to disk and return its path."""
    def _save(rows, name="sample.xlsx"):
        wb, _ = make_sheet(rows)
        path = tmp_path / name
        wb.save(path)
        return str(path)
    return _save
