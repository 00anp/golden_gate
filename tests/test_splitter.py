import io

import msoffcrypto
import openpyxl

from core.models import CompanyPassword
from core.splitter import build_company_files, desktop_password_for
from tests.conftest import make_sheet


def _open(data: bytes, password: str | None = None) -> openpyxl.Workbook:
    if password is None:
        return openpyxl.load_workbook(io.BytesIO(data))
    office = msoffcrypto.OfficeFile(io.BytesIO(data))
    office.load_key(password=password)
    out = io.BytesIO()
    office.decrypt(out)
    return openpyxl.load_workbook(out)


def test_split_per_company_with_password_function():
    wb, _ = make_sheet([{"A": "NDR", "L": 1}, {"A": "ACME", "L": 2}, {"A": "NDR", "L": 3}])
    files = dict(build_company_files(wb, lambda c: None if c == "ACME" else "pw", timestamp="T"))
    assert set(files) == {"NDR_TLC_T.xlsx", "ACME_TLC_T.xlsx"}
    assert _open(files["NDR_TLC_T.xlsx"], "pw").active.max_row == 3
    assert _open(files["ACME_TLC_T.xlsx"]).active.max_row == 2


def test_desktop_password_policy():
    policy = desktop_password_for({"NDR": CompanyPassword("NDR", ""), "SF": CompanyPassword("SF", requires_password=False)},
                                  "default")
    assert (policy("NDR"), policy("SF"), policy("OTHER")) == ("default", None, None)
