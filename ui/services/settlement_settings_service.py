from core.settlement_settings import load_settlement_settings, save_settlement_settings
from core.models import SettlementSettings


def get_settlement_settings() -> SettlementSettings:
    """Returns the persisted settlement settings (or defaults if none saved)."""
    return load_settlement_settings()


def update_sif_cutoff(new_cutoff: float) -> None:
    """Updates only the SIF cutoff, keeping the column mapping as saved."""
    settings = load_settlement_settings()
    settings.sif_cutoff = new_cutoff
    save_settlement_settings(settings)
