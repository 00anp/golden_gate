import json
import os
from openpyxl.utils import column_index_from_string
from core.models import SettlementSettings, DEFAULT_SETTLEMENT_COLUMNS


BASE_DIR      = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS_PATH = os.path.join(BASE_DIR, "data", "settlement_settings.json")

DEFAULT_SIF_CUTOFF = 0.45


def _to_dict(settings: SettlementSettings) -> dict:
    return {
        "sif_cutoff": settings.sif_cutoff,
        "columns":    dict(settings.columns),
    }


def _from_dict(data: dict) -> SettlementSettings:
    cutoff = float(data.get("sif_cutoff", DEFAULT_SIF_CUTOFF))
    if not 0 <= cutoff <= 1:
        raise ValueError(f"sif_cutoff must be between 0 and 1, got {cutoff}")

    # Start from defaults so a partial "columns" block still works
    columns = dict(DEFAULT_SETTLEMENT_COLUMNS)
    for key, letter in (data.get("columns") or {}).items():
        if key in columns:
            letter = str(letter).strip().upper()
            column_index_from_string(letter)   # raises ValueError if invalid
            columns[key] = letter

    return SettlementSettings(sif_cutoff=cutoff, columns=columns)


def load_settlement_settings() -> SettlementSettings:
    """Loads settlement settings from JSON. Falls back to defaults if the
    file is missing, empty, or invalid."""
    if not os.path.exists(SETTINGS_PATH) or os.path.getsize(SETTINGS_PATH) == 0:
        return SettlementSettings()

    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            return _from_dict(json.load(f))
    except (json.JSONDecodeError, KeyError, ValueError, TypeError):
        return SettlementSettings()


def save_settlement_settings(settings: SettlementSettings) -> None:
    """Persists settlement settings to JSON, creating the data folder if needed."""
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(_to_dict(settings), f, indent=2, ensure_ascii=False)
