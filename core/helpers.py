import math
from openpyxl.utils import column_index_from_string

HEADERS:dict = {
    "A": "DSC",
    "B": "DSC_Column1",
    "C": "DSC_Column2",
    "F": "TLC Ref#",
    "G": "FirstName",
    "H": "LastName",
    "I": "SSN",
    "J": "OriginalCreditor",
    "K": "OriginalCreditorAccount#",
    "L": "Balance",
    "M": "Settlement",
    "N": "Min Payment",
    "O": "Max Term",
    "AK": "%",
    "AL": "Lump Sum Offer",
    "AM": "Pre-Litigation",
    "AN": "PreviousCreditor",
    "AO": "OpenDate",
    "AP": "2nd Acct#/CBR#",
    "AQ": "Pre-Charge Off",
}

EXPORT_COLUMNS:list = ["A", "B", "C", "F", "G", "H", "I", "J", "K", "L",
                  "M", "N", "O", "AL", "AM", "AN", "AO", "AP", "AQ"]


def safe_float(value) -> float:
    try:
        if value is None:
            return 0.0
        else:
            return float(value)
    except (ValueError, TypeError):
        return 0.0


def safe_str(value: object) -> str:
    """Cell value as trimmed upper-case text ("" for empty cells).
    Numbers are converted to text instead of crashing."""
    if value is None:
        return ""
    return str(value).strip().upper()


def ceiling(value: float) -> int:
    """Rounds up to the next whole number. The value is first rounded to
    6 decimals so float noise (200 * 0.55 = 110.00000000000001) does not
    push an exact amount up by one."""
    return math.ceil(round(value, 6))


def col_letter_to_index(letter: str) -> int:
    return column_index_from_string(letter)

