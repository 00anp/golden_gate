from dataclasses import dataclass, field
from openpyxl.utils import column_index_from_string


DELIVERY_REQUIRES_PASSWORD = "requires_password"
DELIVERY_SFTP = "sftp"
DELIVERY_SFTP_WITH_PASSWORD = "sftp_with_password"

@dataclass
class SettlementRule:
    prefix: str
    balance_threshold: float
    z_high: float
    ak_high: float
    z_low: float
    ak_low: float
    review_column: int | None = None
    z_greater_than_threshold: bool = False
    z_lower_than_threshold: bool = False
    mark_am: bool = False
    mark_aq: bool = False
    copy_z_to_ak: bool = False
    value_to_review: str = ""
    enabled: bool = True
    description: str = ""
    id: int | None = None   # database id (web app); None for JSON-backed rules


@dataclass
class PaymentTier:
    min_settlement: float
    max_settlement: float
    min_payment: float
    max_term_default: int
    max_term_lpl: int
    id: int | None = None   # database id (web app)


@dataclass
class CompanyPassword:
    company: str
    password: str = ""
    requires_password: bool = True
    delivery_method: str = "requires_password"
    # Valid values: "requires_password" | "sftp" | "sftp_with_password"


@dataclass
class FilterSettings:
    """Configurable thresholds used by the Review tab.
    Extend this dataclass to add more user-configurable filter parameters
    in the future (e.g. recent_payment_days)."""
    low_balance_threshold: float = 100.0


DEFAULT_SETTLEMENT_COLUMNS: dict[str, str] = {
    "customer_prefix": "Q",   # tlc_customer — rule prefix lookup
    "balance":         "L",   # tlc_current0
    "sif_pct":         "Z",   # SIF %
    "settlement":      "M",   # Settlement amount (balance * SIF %)
    "min_payment":     "N",
    "max_term":        "O",
    "lump_sum_pct":    "AK",  # Lump Sum %
    "lump_sum":        "AL",  # Lump Sum Offer (balance * Lump Sum %)
    "prelit":          "AM",  # Pre-Litigation mark
    "precharge_off":   "AQ",  # Pre-Charge Off mark
}


@dataclass
class SettlementSettings:
    """Global settings for the settlement logic, persisted to
    data/settlement_settings.json.
    sif_cutoff: SIF % compared against by rules with
        "SIF > threshold" / "SIF < threshold" enabled (was hard-coded 0.45).
    columns: column letters the settlement logic reads and writes."""
    sif_cutoff: float = 0.45
    columns: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_SETTLEMENT_COLUMNS))

    def col(self, key: str) -> int:
        """1-based column index for a named settlement column."""
        return column_index_from_string(self.columns[key])


@dataclass
class AppSettings:
    """Application-wide settings persisted to app_settings.json."""
    default_password: str = "Glass2025!"


@dataclass
class ProcessResult:
    success: bool
    total_rows: int = 0
    files_created: int = 0
    companies_found: list = field(default_factory=list)
    created_files: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    duration_seconds: float =  0.0
    rules_applied: dict[str, int] = field(default_factory=dict)