"""Runs the Excel macro on made-up data and compares every output cell with
the Python pipeline used by the web app."""
import datetime
import io
import random
import shutil
from collections.abc import Iterator
from pathlib import Path

import msoffcrypto
import openpyxl
import pytest

from core.filter_engine import get_all_flagged_rows, remove_rows
from core.filter_settings import load_filter_settings
from core.helpers import safe_str
from core.processor import process_workbook
from core.rules_engine import load_rules
from core.splitter import build_company_files

pytest.importorskip("uno", reason="needs the LibreOffice Python bridge")
pytest.importorskip("xlsxwriter")
if shutil.which("soffice") is None:
    pytest.skip("needs LibreOffice", allow_module_level=True)

from excel.build import build_workbook   # noqa: E402
from tests.excel.libreoffice import Macro   # noqa: E402

PASSWORD: str = "Test-pass 1!"
SFTP: str = "SFTPCO"
CHECKED: str = "\u2611"


def make_export(path: Path, seed: int, rows: int = 400) -> None:
    rng = random.Random(seed)
    wb = openpyxl.Workbook()
    ws = wb.active
    for col in range(1, 44):
        ws.cell(1, col).value = f"tlc_{col}"
    prefixes = [r.prefix for r in load_rules()[0]] + ["ZZZ", "AB", "vil", "LPLX"]
    day = datetime.datetime
    for r in range(2, rows + 2):
        values: dict[int, object] = {
            1: rng.choice(["NDR", "LORG", "BEYOND", "FLLG", "ACME", "acme ", "A/B CO", SFTP, 123]),
            2: rng.choice(["DS123", "P77", "DSP9", 55, None]), 3: f"c{r}", 6: 100000 + r, 7: 'Jos\u00e9 "\u00d1"', 8: "O'Neil",
            9: f"{rng.randrange(10 ** 7):09d}", 10: "Bank",
            11: rng.choice(["0000123456789012345", "4111111111111111", 777, "1-2", "1E5"]),
            12: rng.choice([round(rng.uniform(0, 30000), 2), 200, 1250, 5000, 20000, round(rng.uniform(0, 300), 2), 0, None,
                            "1200.50", "abc"]),
            13: rng.choice(["ACT", "PDC", "pcc ", "PRM", "PPA", None]),
            17: rng.choice(prefixes) + rng.choice(["", "1", "001"]), 18: rng.choice(["00012", 9, None]),
            19: rng.choice(["7GMC01", "X", None]),
            20: rng.choice([None, day(2026, 11, 20), day(2026, 10, 1, 5, 30), "n/a"]),
            24: rng.choice([None, day(2026, 12, 1), day(2026, 12, 21)]),
            26: rng.choice([0.45, 0.5, 0.4, 0.3, 0.6, 0.55, None, "0.45", 1]),
            30: rng.choice([day(2020, 1, rng.randint(1, 28)), None, "20200101"]), 31: "Prev",
            32: rng.choice(["PRELIT", "prelit", None]), 37: rng.choice([None, 0.2]), 39: rng.choice([None, "k"]),
            43: rng.choice([None, "k"]),
        }
        for col, value in values.items():
            ws.cell(r, col).value = value
    wb.save(path)


@pytest.fixture
def macro(tmp_path: Path) -> Iterator[Macro]:
    workbook = tmp_path / "macro.xlsm"
    workbook.write_bytes(build_workbook([SFTP]))
    session = Macro(workbook, tmp_path / "profile")
    yield session
    session.close()


def rows_of(marks: str) -> set[int]:
    return {int(n) for n in marks.strip("|").split("|") if n}


def expected_files(export: Path, removed: set[int]) -> dict[str, bytes]:
    wb = openpyxl.load_workbook(export)
    remove_rows(wb.active, removed)
    rules, tiers = load_rules()
    process_workbook(wb, rules=rules, tiers=tiers)
    files = build_company_files(wb, lambda company: None, timestamp="T")
    return {name.split("_TLC_")[0].replace("/", "_"): content for name, content in files}


def read_cells(content: bytes) -> list[tuple[object, ...]]:
    ws = openpyxl.load_workbook(io.BytesIO(content)).active
    assert ws.title == "Data"
    return list(ws.iter_rows(values_only=True))


def read_output(path: Path) -> tuple[bool, list[tuple[object, ...]]]:
    content = path.read_bytes()
    office = msoffcrypto.OfficeFile(io.BytesIO(content))
    if not office.is_encrypted():
        return False, read_cells(content)
    plain = io.BytesIO()
    office.load_key(password=PASSWORD)
    office.decrypt(plain)
    return True, read_cells(plain.getvalue())


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_same_files_as_the_web_app(macro: Macro, tmp_path: Path, seed: int) -> None:
    export, out = tmp_path / "export.xlsx", tmp_path / "out"
    out.mkdir()
    make_export(export, seed)
    before = export.read_bytes()
    assert macro.call("TestLoad", str(export)) == "ok"

    # Review: the same rows are flagged and marked
    source = openpyxl.load_workbook(export).active
    flagged = get_all_flagged_rows(source, load_filter_settings())
    macro.call("TestMark", "PDC / PCC")
    assert rows_of(macro.call("TestMark", "PRM / PPA")) == set(flagged["pdc_pcc"]) | set(flagged["prm_ppa"])
    removed = set(flagged["pdc_pcc"]) | set(flagged["prm_ppa"])
    if seed > 1:
        assert rows_of(macro.call("TestMark", "Low balance")) == removed | set(flagged["low_balance"])
        removed |= set(flagged["low_balance"])

    # Analysis: leave out one prefix
    excluded = macro.cell("Analysis", "C9").String
    macro.call("TestClick", "Analysis", "B9")
    removed |= {r for r in range(2, source.max_row + 1) if safe_str(source.cell(r, 17).value) == excluded}

    assert macro.call("TestRun", str(out), PASSWORD) == "ok"
    outputs = {p.name.split("_TLC_")[0]: read_output(p) for p in out.glob("*/*.xlsx")}
    expected = expected_files(export, removed)
    assert outputs.keys() == expected.keys()
    for company, content in expected.items():
        encrypted, cells = outputs[company]
        assert encrypted == (company != SFTP)
        wanted = read_cells(content)
        assert cells == wanted
        assert [[isinstance(v, str) for v in row] for row in cells] == [[isinstance(v, str) for v in row] for row in wanted]

    assert export.read_bytes() == before
    assert macro.cell("Process", "D19").Value == len(removed)
    assert ("not a number" in macro.cell("Process", "D25").String) == (seed == 1)
    # No account data is left in the workbook
    assert macro.cell("Review", "C10").String == "" and macro.cell("Analysis", "C8").String == ""
    assert macro.cell("Process", "D6").String == ""
    assert macro.cell("History", "D8").String == "export.xlsx"


def test_messages_and_rule_changes(macro: Macro, tmp_path: Path) -> None:
    export, out = tmp_path / "export.xlsx", tmp_path / "out"
    out.mkdir()
    make_export(export, 4, rows=60)
    assert "input file" in macro.call("TestRun", str(out), PASSWORD)
    assert "not found" in macro.call("TestLoad", str(tmp_path / "missing.xlsx"))
    assert macro.call("TestLoad", str(export)) == "ok"
    assert "Enter a password" in macro.call("TestRun", str(out), "")
    assert list(out.iterdir()) == []

    # The marks are row numbers, so a changed export must be reviewed again
    make_export(export, 5, rows=61)
    assert "changed" in macro.call("TestRun", str(out), PASSWORD)
    assert macro.call("TestLoad", str(export)) == "ok"

    # A new rule removes its prefix from the "No rule" list
    prefix = macro.cell("Analysis", "C8").String
    assert macro.cell("Analysis", "F8").String == "No rule"
    assert macro.call("TestRules") == "17"
    macro.call("TestNewRule", prefix)
    assert macro.call("TestRules") == "18"
    assert macro.cell("Analysis", "F8").String == "Has rule"
    assert macro.cell("Analysis", "E8").String == prefix

    # A bad value names the cell
    macro.cell("Rules", "E9").Value = 45
    assert "E9" in macro.call("TestRules")
