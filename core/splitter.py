import io
import os
from collections.abc import Callable
from datetime import datetime

import msoffcrypto
import openpyxl

from core.models import CompanyPassword
from core.helpers import EXPORT_COLUMNS, col_letter_to_index, safe_str
from core.app_settings import load_app_settings


def get_unique_dsc_company(ws) -> list:
    dsc_companies_set:set = set()
    dsc_companies:list = []
    last_row:int = ws.max_row
    for i in range(2, last_row+1):
        company = safe_str(ws.cell(row=i, column=1).value)
        if company not in dsc_companies_set:
            dsc_companies_set.add(company)
            dsc_companies.append(company)
    return dsc_companies


def build_export_workbook(source_ws, company_value:str)-> openpyxl.Workbook:
    new_wb = openpyxl.Workbook()
    new_ws = new_wb.active
    new_ws.title = "Data"

    new_index:list = [col_letter_to_index(col) for col in EXPORT_COLUMNS]

    for out_col, src_col_idx in enumerate(new_index, start=1):
        cell = new_ws.cell(row=1, column=out_col)
        cell.value =source_ws.cell(row=1, column=src_col_idx).value
        cell.font = openpyxl.styles.Font(bold=True)

    out_row = 2
    for src_row in range(2, source_ws.max_row + 1):
        row_company = safe_str(source_ws.cell(row=src_row, column=1).value)
        if row_company ==  company_value:
            for out_col, src_col_idx in enumerate(new_index, start=1):
                new_ws.cell(row=out_row, column=out_col).value = \
                    source_ws.cell(row=src_row, column=src_col_idx).value
            out_row += 1

    return new_wb


def protect_xlsx_with_password(wb, password:str):
    plain_buffer= io.BytesIO()
    wb.save(plain_buffer)
    plain_buffer.seek(0)
    encrypted_buffer = io.BytesIO()
    msoffcrypto.OfficeFile(plain_buffer).encrypt(password, encrypted_buffer)
    encrypted_buffer.seek(0)
    return encrypted_buffer.read()


PasswordFor = Callable[[str], str | None]
"""Given a company (col A), returns the password to protect its file with,
or None to leave the file without a password."""


def workbook_bytes(wb: openpyxl.Workbook, password: str | None) -> bytes:
    """Serialises a workbook, encrypted when a password is given."""
    if password:
        return protect_xlsx_with_password(wb, password)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def company_filename(company: str, timestamp: str) -> str:
    return f"{company}_TLC_{timestamp}.xlsx"


def desktop_password_for(passwords: dict[str, CompanyPassword], default_password: str) -> PasswordFor:
    """Password policy of the desktop app: companies listed in passwords.json
    are protected with their own password or the default one."""
    def password_for(company: str) -> str | None:
        entry = passwords.get(company)
        if entry is None or not entry.requires_password:
            return None
        password = entry.password or default_password
        if not password:
            raise ValueError(f"{company} requires a password but none is set (no default password either).")
        return password
    return password_for


def build_company_files(
    processed_wb: openpyxl.Workbook,
    password_for: PasswordFor,
    timestamp: str | None = None,
    progress_callback: Callable[[float], None] | None = None,
    status_callback: Callable[[str], None] | None = None,
) -> list[tuple[str, bytes]]:
    """Splits the processed workbook per company (col A) and returns the
    files in memory as (filename, bytes), each protected with
    password_for(company)."""
    def update(pct: float, msg: str) -> None:
        if status_callback:
            status_callback(msg)
        if progress_callback:
            progress_callback(pct)

    ws = processed_wb.active
    stamp = timestamp or datetime.now().strftime("%Y_%m_%d_%H_%M")
    companies: list[str] = get_unique_dsc_company(ws)
    if not companies:
        update(0.0, "Warning: Couldn't get companies.")
        return []

    progress: float = 0.88
    update(progress, f"{len(companies)} found and ready to process.")
    step: float = (1.00 - progress) / len(companies)

    files: list[tuple[str, bytes]] = []
    for company in companies:
        company_wb = build_export_workbook(source_ws=ws, company_value=company)
        files.append((company_filename(company, stamp), workbook_bytes(company_wb, password_for(company))))
        progress += step
        update(progress, f"{company} complete")
    update(1.0, "Process complete...")
    return files


def split_and_protect(processed_wb, output_folder, passwords:dict, progress_callback, status_callback):
    timestamp:str = datetime.now().strftime("%Y_%m_%d_%H_%M")
    directory_path:str = f"{output_folder}/{timestamp}"
    os.makedirs(directory_path, exist_ok=True)

    # Load default password from AppSettings
    default_password = load_app_settings().default_password

    files = build_company_files(processed_wb, desktop_password_for(passwords, default_password),
                                timestamp, progress_callback, status_callback)
    created_files = []
    for filename, content in files:
        filepath = os.path.join(directory_path, filename)
        with open(filepath, "wb") as f:
            f.write(content)
        created_files.append(filepath)
    return created_files
