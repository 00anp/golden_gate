"""Builds excel/dist/Razo_LLC_TLC.xlsm: the sheets, the buttons and the VBA in src/.

Run from the repository root:  python -m excel.build
The starting rules and tiers come from data/rules.json. Excel is not needed."""
import argparse
import io
import math
import re
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import xlsxwriter
from xlsxwriter.format import Format
from xlsxwriter.workbook import Workbook
from xlsxwriter.worksheet import Worksheet

from core.filter_settings import load_filter_settings
from core.models import PaymentTier, SettlementRule
from core.rules_engine import load_rules
from core.settlement_settings import load_settlement_settings
from excel.tools.vba_project import ModuleKind, VbaModule, build_vba_project

HERE: Path = Path(__file__).resolve().parent
OUTPUT: Path = HERE / "dist" / "Razo_LLC_TLC.xlsm"

BLUE, DARK, PALE, LINE, TEXT, MUTED, PAGE = "#2B5C8F", "#1E3F63", "#DCE8F4", "#DCE1E8", "#2B3138", "#6B7480", "#F6F8FC"
FONT: str = "Segoe UI"
CHECKED, EMPTY = "\u2611", "\u2610"
NAV_HEIGHT: int = 46
LAST_TABLE_ROW: int = 100_000

# Code name, tab name, navigation macro
SHEETS: tuple[tuple[str, str, str], ...] = (
    ("wsProcess", "Process", "GoProcess"), ("wsReview", "Review", "GoReview"),
    ("wsAnalysis", "Analysis", "GoAnalysis"), ("wsRules", "Rules", "GoRules"),
    ("wsTiers", "Payment Tiers", "GoTiers"), ("wsSettings", "Settings", "GoSettings"),
    ("wsHistory", "History", "GoHistory"), ("wsHelp", "Help", "GoHelp"),
)
STANDARD_MODULES: tuple[str, ...] = ("modRules", "modPipeline", "modSheets", "modActions")


@dataclass(frozen=True)
class Styles:
    title: Format
    note: Format
    body: Format
    header: Format
    header_num: Format
    text: Format
    number: Format
    pct: Format
    money: Format
    box: Format
    input: Format
    input_money: Format
    step: Format
    step_title: Format
    step_value: Format
    label: Format
    result: Format
    result_text: Format
    section: Format


def make_styles(wb: Workbook) -> Styles:
    def fmt(**props: object) -> Format:
        return wb.add_format({"font_name": FONT, "font_size": 10, "font_color": TEXT, "valign": "vcenter", **props})

    line = {"bottom": 1, "bottom_color": LINE}
    field = {"border": 1, "border_color": "#B8C4D2", "bg_color": "#FFFFFF"}
    card = {"bg_color": PAGE, "top": 1, "bottom": 1, "top_color": LINE, "bottom_color": LINE}
    return Styles(
        title=fmt(font_size=18, bold=True), note=fmt(font_color=MUTED), body=fmt(),
        header=fmt(bold=True, indent=1, bg_color=PALE, font_color=DARK, text_wrap=True, bottom=2, bottom_color=BLUE),
        header_num=fmt(bold=True, bg_color=PALE, font_color=DARK, text_wrap=True, bottom=2, bottom_color=BLUE,
                       align="right"),
        text=fmt(num_format="@", indent=1, **line), number=fmt(num_format="#,##0.##", align="right", **line),
        pct=fmt(num_format="0.00##", align="right", **line), money=fmt(num_format="#,##0.00", align="right", **line),
        box=fmt(font_name="Segoe UI Symbol", font_size=14, font_color=BLUE, align="center", **line),
        input=fmt(**field), input_money=fmt(num_format="#,##0.00", align="right", **field),
        step=fmt(font_size=16, bold=True, font_color=BLUE, align="center", left=5, left_color=BLUE, **card),
        step_title=fmt(font_size=11, bold=True, **card),
        step_value=fmt(text_wrap=True, num_format="@", **card), label=fmt(font_color=MUTED),
        result=fmt(text_wrap=True, align="left"),
        result_text=fmt(text_wrap=True, align="left", num_format="@"), section=fmt(font_size=13, bold=True))


@dataclass(frozen=True)
class Layout:
    """Column widths in pixels, used to place buttons over cells."""
    widths: tuple[int, ...]

    def x(self, column: int) -> int:
        return sum(self.widths[:column])


def button(ws: Worksheet, macro: str, label: str, x: int, y: int, width: int, height: int = 28, *,
           primary: bool = True) -> None:
    """A rounded shape that runs a macro. The macro is stored in the alt text
    and moved to its real place by link_macros()."""
    fill, color = (BLUE, "#FFFFFF") if primary else ("#FFFFFF", BLUE)
    ws.insert_textbox(0, 0, label, {
        "x_offset": x, "y_offset": y, "width": width, "height": height, "object_position": 3,
        "fill": {"color": fill}, "line": {"color": BLUE, "width": 1},
        "font": {"name": FONT, "size": 10, "bold": primary, "color": color},
        "align": {"vertical": "middle", "horizontal": "center"}, "description": f"macro:{macro}|{label}"})


def nav_bar(ws: Worksheet, wb: Workbook, active: str) -> None:
    ws.set_row_pixels(0, NAV_HEIGHT, wb.add_format({"bg_color": DARK}))
    ws.write(0, 1, "Razo LLC", wb.add_format({"font_name": FONT, "font_size": 15, "bold": True, "valign": "vcenter",
                                              "font_color": "#FFFFFF", "bg_color": DARK}))
    x = 140
    for code, name, macro in SHEETS:
        width = 120 if len(name) > 10 else 82
        selected = code == active
        ws.insert_textbox(0, 0, name, {
            "x_offset": x, "y_offset": 8, "width": width, "height": 30, "object_position": 3,
            "fill": {"color": "#FFFFFF" if selected else DARK}, "line": {"none": True},
            "font": {"name": FONT, "size": 10, "bold": selected, "color": DARK if selected else "#FFFFFF"},
            "align": {"vertical": "middle", "horizontal": "center"}, "description": f"macro:{macro}|Go to {name}"})
        x += width + 4


def start_sheet(wb: Workbook, st: Styles, index: int, widths: Sequence[int], title: str, note: str) -> tuple[Worksheet, Layout]:
    code, name, _ = SHEETS[index]
    ws = wb.add_worksheet(name)
    ws.set_vba_name(code)
    ws.hide_gridlines(2)
    ws.set_default_row(17)
    ws.set_tab_color(BLUE)
    ws.set_landscape()
    ws.fit_to_pages(1, 0)
    for i, width in enumerate(widths):
        ws.set_column_pixels(i, i, width, st.body)
    nav_bar(ws, wb, code)
    ws.set_row_pixels(1, 10, st.body)
    ws.set_row_pixels(2, 34, st.body)
    ws.set_row_pixels(3, 20, st.body)
    ws.write(2, 1, title, st.title)
    ws.write(3, 1, note, st.note)
    return ws, Layout(tuple(widths))


def headers(ws: Worksheet, st: Styles, row: int, names: Sequence[str], numeric: frozenset[int] = frozenset()) -> None:
    for i, name in enumerate(names):
        ws.write(row, i + 1, name, st.header_num if i in numeric else st.header)


def process_sheet(wb: Workbook, st: Styles) -> None:
    ws, at = start_sheet(wb, st, 0, (20, 56, 190, 560, 170, 20, 20, 20), "Process File",
                         "Follow the steps in order. If the buttons do nothing, macros are blocked: see the Help sheet.")
    ws.set_column_pixels(7, 7, 20, st.body, {"hidden": True})
    steps = (("Input file", "ChooseInputFile", "Choose file", ""),
             ("Output folder", "ChooseOutputFolder", "Choose folder", ""),
             ("Review flagged rows", "GoReview", "Open review", "Choose the input file first"),
             ("Check prefixes", "GoAnalysis", "Open analysis", "Choose the input file first"),
             ("Create company files", "ProcessFiles", "Process", "Choose the input file first"))
    y = NAV_HEIGHT + 10 + 34 + 20 + 14
    ws.set_row_pixels(4, 14)
    for i, (title, macro, label, value) in enumerate(steps):
        row = 5 + i * 2
        ws.set_row_pixels(row, 50)
        ws.set_row_pixels(row + 1, 8)
        ws.write(row, 1, i + 1, st.step)
        ws.write(row, 2, title, st.step_title)
        ws.write(row, 3, value, st.step_value)
        ws.write_blank(row, 4, None, st.step_value)
        button(ws, macro, label, at.x(4) + 10, y + 10, 145, 30, primary=macro in ("ChooseInputFile", "ProcessFiles"))
        y += 58
    ws.write(15, 1, "Last result", st.section)
    ws.set_row_pixels(15, 32)
    labels = ("Status", "Rows processed", "Rows removed", "Files created", "Companies", "Rules applied", "Time",
              "Folder", "Warnings")
    for i, label in enumerate(labels):
        ws.write(16 + i, 2, label, st.label)
        is_text = label in ("Companies", "Rules applied", "Folder", "Warnings")
        ws.write_blank(16 + i, 3, None, st.result_text if is_text else st.result)
        ws.set_row_pixels(16 + i, 40 if label in ("Companies", "Rules applied", "Warnings") else 22)
    button(ws, "OpenOutputFolder", "Open folder", at.x(4) + 10, y + 32, 145, 30, primary=False)
    button(ws, "StartNewFile", "Start over", at.x(4) + 10, y + 70, 145, 30, primary=False)


def review_sheet(wb: Workbook, st: Styles, threshold: float) -> None:
    widths = (20, 90, 70, 180, 130, 90, 120, 130, 115, 115)
    ws, _ = start_sheet(wb, st, 1, widths, "Review: Flagged Rows", "Choose the input file first")
    for i, style in ((1, st.box), (2, st.number), (3, st.text), (4, st.text), (5, st.text), (6, st.money),
                     (7, st.text), (8, st.text), (9, st.text)):
        ws.set_column_pixels(i, i, widths[i], style)
    for row in (4, 5, 6, 7):
        ws.set_row_pixels(row, (30, 8, 34, 8)[row - 4], st.body)
    ws.write(4, 1, "Low balance threshold: $", st.body)
    ws.write(4, 4, threshold, st.input_money)
    ws.data_validation(4, 4, 4, 4, {"validate": "decimal", "criteria": ">=", "value": 0,
                                    "error_title": "Low balance threshold", "error_message": "Enter a number, 0 or higher."})
    top = NAV_HEIGHT + 10 + 34 + 20
    button(ws, "ApplyThreshold", "Apply", 500, top + 1, 80, 28)
    x = 20
    for macro, label, width in (("MarkPdcPcc", "Mark PDC / PCC", 125), ("MarkPrmPpa", "Mark PRM / PPA", 125),
                                ("MarkLowBalance", "Mark low balance", 130), ("MarkAllRows", "Mark all shown", 120),
                                ("ClearMarks", "Clear all shown", 120)):
        button(ws, macro, label, x, top + 41, width, primary=False)
        x += width + 8
    button(ws, "GoAnalysis", "Next: Analysis", x + 20, top + 41, 130)
    headers(ws, st, 8, ("Remove", "Row", "Reason", "Company", "Status", "Balance", "Customer", "Last Paid", "NSF Date"),
            frozenset({1, 5}))
    ws.set_row_pixels(8, 28)
    ws.autofilter(8, 1, LAST_TABLE_ROW, 9)
    ws.freeze_panes(9, 0)


def analysis_sheet(wb: Workbook, st: Styles) -> None:
    widths = (20, 90, 200, 100, 140, 140, 60, 60, 60)
    ws, _ = start_sheet(wb, st, 2, widths, "Analysis: Prefix Review", "Choose the input file first")
    for i, style in ((1, st.box), (2, st.text), (3, st.number), (4, st.text), (5, st.text)):
        ws.set_column_pixels(i, i, widths[i], style)
    ws.set_row_pixels(4, 34, st.body)
    ws.set_row_pixels(5, 8, st.body)
    top = NAV_HEIGHT + 10 + 34 + 20 + 3
    button(ws, "AddRuleForPrefix", "Add rule for selected prefix", 20, top, 200, primary=False)
    button(ws, "GoProcess", "Next: Process", 240, top, 130)
    headers(ws, st, 6, ("Exclude", "Prefix (col Q)", "Rows", "Rule", "Status"), frozenset({2}))
    ws.set_row_pixels(6, 28)
    ws.conditional_format(7, 5, 5000, 5, {"type": "cell", "criteria": "==", "value": '"No rule"',
                                          "format": wb.add_format({"font_color": "#B3261E", "bold": True})})
    ws.freeze_panes(7, 0)


def rules_sheet(wb: Workbook, st: Styles, rules: Sequence[SettlementRule], cutoff: float) -> None:
    widths = (20, 72, 90, 95, 80, 90, 80, 90, 75, 85, 100, 100, 100, 80, 95, 400)
    ws, _ = start_sheet(wb, st, 3, widths, "Business Rules",
                        "Double-click a box to switch it. Type over any other value to change it. Only rules with Enabled checked are used.")
    styles = (st.box, st.text, st.number, st.pct, st.pct, st.pct, st.pct) + (st.box,) * 5 + (st.text,) * 3
    for i, style in enumerate(styles, start=1):
        ws.set_column_pixels(i, i, widths[i], style)
    ws.set_row_pixels(4, 34, st.body)
    ws.set_row_pixels(5, 8, st.body)
    ws.write(4, 1, "Search by prefix:", st.body)
    ws.write_blank(4, 3, None, st.input)
    top = NAV_HEIGHT + 10 + 34 + 20 + 3
    for macro, label, x, width in (("AddRule", "Add rule", 300, 100), ("DeleteRule", "Delete selected rule", 410, 160),
                                   ("SortRules", "Sort by prefix", 580, 120)):
        button(ws, macro, label, x, top, width, primary=macro == "AddRule")
    headers(ws, st, 6, ("Enabled", "Prefix", "Threshold", "SIF High", "Lump Sum High", "SIF Low", "Lump Sum Low",
                        "Prelit", "Precharge Off", "Copy SIF to Lump Sum", "Only if SIF > cutoff",
                        "Keep SIF if below cutoff", "Review Column", "Prelit if column equals", "Description"),
            frozenset({2, 3, 4, 5, 6}))
    ws.set_row_pixels(6, 52)
    for row, rule in enumerate(sorted(rules, key=lambda r: (r.prefix, r.balance_threshold)), start=7):
        column = "" if rule.review_column is None else xlsxwriter.utility.xl_col_to_name(rule.review_column - 1)
        flags = (rule.mark_am, rule.mark_aq, rule.copy_z_to_ak, rule.z_greater_than_threshold, rule.z_lower_than_threshold)
        values = (CHECKED if rule.enabled else EMPTY, rule.prefix, rule.balance_threshold, rule.z_high, rule.ak_high,
                  rule.z_low, rule.ak_low, *(CHECKED if f else EMPTY for f in flags), column, rule.value_to_review,
                  rule.description.replace("\u2014", "-"))
        for i, value in enumerate(values):
            if value != "":
                ws.write(row, i + 1, value, styles[i])
    last = 1000
    boxes = {"validate": "list", "source": [CHECKED, EMPTY], "error_title": "Box", "error_message": "Double-click the box to switch it."}
    ws.data_validation(7, 1, last, 1, boxes)
    ws.data_validation(7, 8, last, 12, boxes)
    ws.data_validation(7, 4, last, 7, {"validate": "decimal", "criteria": "between", "minimum": 0, "maximum": 1,
                                       "error_title": "Percentage", "error_message": "Enter a number between 0 and 1, for example 0.45."})
    ws.data_validation(7, 3, last, 3, {"validate": "decimal", "criteria": ">=", "value": 0,
                                       "error_title": "Threshold", "error_message": "Enter a number, 0 or higher."})
    ws.freeze_panes(7, 3)


def tiers_sheet(wb: Workbook, st: Styles, tiers: Sequence[PaymentTier]) -> None:
    widths = (20, 130, 130, 120, 110, 130, 60, 60, 60)
    ws, _ = start_sheet(wb, st, 4, widths, "Payment Tiers",
                        "The settlement amount decides the minimum payment and the maximum term. To add a tier, type it in the next empty row.")
    for i in range(1, 6):
        ws.set_column_pixels(i, i, widths[i], st.number)
    ws.set_row_pixels(4, 34, st.body)
    ws.set_row_pixels(5, 8, st.body)
    button(ws, "DeleteTier", "Delete selected tier", 20, NAV_HEIGHT + 10 + 34 + 20 + 3, 160, primary=False)
    headers(ws, st, 6, ("Min Settlement", "Max Settlement (empty = no limit)", "Min Payment", "Max Term", "Max Term (LPL)"),
            frozenset(range(5)))
    ws.set_row_pixels(6, 42)
    for row, tier in enumerate(tiers, start=7):
        upper = None if math.isinf(tier.max_settlement) else tier.max_settlement
        for i, value in enumerate((tier.min_settlement, upper, tier.min_payment, tier.max_term_default, tier.max_term_lpl)):
            if value is not None:
                ws.write_number(row, i + 1, value, st.number)
    ws.data_validation(7, 1, 300, 5, {"validate": "decimal", "criteria": ">=", "value": 0,
                                      "error_title": "Payment tier", "error_message": "Enter a number, 0 or higher."})
    ws.freeze_panes(7, 0)


def settings_sheet(wb: Workbook, st: Styles, cutoff: float, sftp: Sequence[str]) -> None:
    ws, _ = start_sheet(wb, st, 5, (20, 40, 230, 110, 400, 60, 60, 60), "Settings", "Changes are used the next time you process a file.")
    ws.set_row_pixels(5, 28)
    ws.write(5, 2, "SIF cutoff", st.body)
    ws.write(5, 3, cutoff, wb.add_format({"font_name": FONT, "font_size": 10, "num_format": "0.00##", "align": "right",
                                          "valign": "vcenter", "border": 1, "border_color": "#B8C4D2"}))
    ws.write(5, 4, "  Used by the two cutoff options on the Rules sheet.", st.note)
    ws.data_validation(5, 3, 5, 3, {"validate": "decimal", "criteria": "between", "minimum": 0, "maximum": 1,
                                    "error_title": "SIF cutoff", "error_message": "Enter a number between 0 and 1, for example 0.45."})
    ws.write(7, 2, "SFTP companies", st.section)
    ws.write(8, 2, "Files for these companies are created without a password. All other files are protected.", st.note)
    ws.write(9, 2, "Write one company per row, exactly as it appears in column A of the export.", st.note)
    ws.write(11, 2, "Company", st.header)
    names = list(sftp) + [""] * (200 - len(sftp))
    for row, name in enumerate(names, start=12):
        if name:
            ws.write_string(row, 2, name, st.text)
        else:
            ws.write_blank(row, 2, None, st.text)


def history_sheet(wb: Workbook, st: Styles) -> None:
    widths = (20, 130, 140, 230, 80, 80, 70, 320, 420)
    ws, _ = start_sheet(wb, st, 6, widths, "History", "One line for each processed file.")
    for i, style in enumerate((st.text, st.text, st.text, st.number, st.number, st.number, st.text, st.text), start=1):
        ws.set_column_pixels(i, i, widths[i], style)
    headers(ws, st, 6, ("Date", "User", "Input file", "Rows", "Removed", "Files", "Companies", "Rules applied"),
            frozenset({3, 4, 5}))
    ws.set_row_pixels(6, 28)
    ws.freeze_panes(7, 0)


HELP: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("If the buttons do nothing", (
        "Click Enable Content in the yellow bar when you open the workbook.",
        "If Excel shows a red bar saying macros were blocked: close the workbook, right-click the file, choose Properties, check Unblock and click OK.",
        "If there is no Unblock box or it does not help, your company manages macros. Ask your IT team to allow this file.")),
    ("Process a file", (
        "1. On Process, choose the .xlsx export and the folder where the new files will be saved.",
        "2. On Review, click the box of each row you want to remove, or use the Mark buttons. Only marked rows are removed.",
        "3. On Analysis, check that every prefix has a rule. Click a box to leave out all the rows of that prefix.",
        "4. On Process, click Process and type the password for the company files.",
        "Each run creates a new folder with the date and time, and one file per company. The export is never changed.")),
    ("Password", (
        "The password is requested each time and is not saved. Type it carefully: a file cannot be opened without it.",
        "Companies listed as SFTP on the Settings sheet get no password.")),
    ("Data", (
        "Everything runs on this computer. Nothing is sent over the internet.",
        "Account data is removed from this workbook after processing and when you close it.")),
)


def help_sheet(wb: Workbook, st: Styles) -> None:
    ws, _ = start_sheet(wb, st, 7, (20, 900), "Help", "")
    wrap = wb.add_format({"font_name": FONT, "font_size": 10, "font_color": TEXT, "text_wrap": True, "valign": "top"})
    row = 4
    for title, lines in HELP:
        ws.write(row, 1, title, st.section)
        ws.set_row_pixels(row, 28)
        for line in lines:
            row += 1
            ws.write(row, 1, line, wrap)
            ws.set_row_pixels(row, 38 if len(line) > 135 else 21)
        row += 2


def link_macros(content: bytes) -> bytes:
    """Turns the "macro:Name|label" alt texts into real button macros and
    rounds the corners. XlsxWriter cannot assign macros to shapes itself."""
    def fix(match: re.Match[str]) -> str:
        shape = match.group(0)
        found = re.search(r'descr="macro:(\w+)\|([^"]*)"', shape)
        if found is None:
            return shape
        shape = shape.replace(found.group(0), f'descr="{found.group(2)}"')
        shape = shape.replace('macro=""', f'macro="[0]!{found.group(1)}"', 1)
        return shape.replace('prst="rect"', 'prst="roundRect"', 1)

    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(content)) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item)
            if re.fullmatch(r"xl/drawings/drawing\d+\.xml", item.filename):
                data = re.sub(r"<xdr:sp .*?</xdr:sp>", fix, data.decode("utf-8"), flags=re.S).encode("utf-8")
            target.writestr(item, data)
    return out.getvalue()


def load_modules() -> list[VbaModule]:
    def read(name: str, suffix: str, kind: ModuleKind) -> VbaModule:
        return VbaModule(name, kind, (HERE / "src" / f"{name}{suffix}").read_text(encoding="utf-8"))

    return ([read("ThisWorkbook", ".cls", "workbook")] + [read(code, ".cls", "sheet") for code, _, _ in SHEETS]
            + [read(name, ".bas", "standard") for name in STANDARD_MODULES])


def build_workbook(sftp: Sequence[str] = ()) -> bytes:
    rules, tiers = load_rules()
    cutoff = load_settlement_settings().sif_cutoff
    buffer = io.BytesIO()
    wb = xlsxwriter.Workbook(buffer, {"in_memory": True})
    wb.set_properties({"title": "Razo LLC - TLC file processing", "company": "Razo LLC"})
    wb.set_size(2400, 1400)
    wb.add_vba_project(io.BytesIO(build_vba_project(load_modules())), True)
    wb.set_vba_name("ThisWorkbook")
    st = make_styles(wb)
    process_sheet(wb, st)
    review_sheet(wb, st, load_filter_settings().low_balance_threshold)
    analysis_sheet(wb, st)
    rules_sheet(wb, st, rules, cutoff)
    tiers_sheet(wb, st, tiers)
    settings_sheet(wb, st, cutoff, sftp)
    history_sheet(wb, st)
    help_sheet(wb, st)
    wb.close()
    return link_macros(buffer.getvalue())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--sftp", default="", help="companies delivered by SFTP, separated by commas")
    args = parser.parse_args()
    companies = [name.strip().upper() for name in args.sftp.split(",") if name.strip()]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(build_workbook(companies))
    print(args.output)


if __name__ == "__main__":
    main()
