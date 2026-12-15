"""Pure helpers for the Review step: flagged sections and pagination."""
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

SectionKey = Literal["pdc_pcc", "prm_ppa", "low_balance"]
SECTION_KEYS: tuple[SectionKey, ...] = ("pdc_pcc", "prm_ppa", "low_balance")
PAGE_SIZES: tuple[int, ...] = (20, 25, 50, 100)
DEFAULT_PAGE_SIZE: int = 25


@dataclass(frozen=True)
class PageSlice:
    rows: tuple[int, ...]   # sheet row numbers on this page
    page: int               # 1-based, clamped to the available pages
    pages: int
    per_page: int
    total: int

    @property
    def first(self) -> int:
        return 0 if self.total == 0 else (self.page - 1) * self.per_page + 1

    @property
    def last(self) -> int:
        return min(self.page * self.per_page, self.total)


def paginate(rows: Sequence[int], page: int, per_page: int) -> PageSlice:
    size = per_page if per_page in PAGE_SIZES else DEFAULT_PAGE_SIZE
    pages = max(1, -(-len(rows) // size))
    current = min(max(1, page), pages)
    start = (current - 1) * size
    return PageSlice(tuple(rows[start:start + size]), current, pages, size, len(rows))


BulkAction = Literal["select_page", "clear_page", "select_all", "clear_all"]


def apply_bulk(selected: frozenset[int], section_rows: Sequence[int], page_rows: Sequence[int],
               action: BulkAction) -> frozenset[int]:
    """New selection after a bulk action on one section."""
    if action == "select_page":
        return selected | frozenset(page_rows)
    if action == "clear_page":
        return selected - frozenset(page_rows)
    if action == "select_all":
        return selected | frozenset(section_rows)
    return selected - frozenset(section_rows)


def toggle(selected: frozenset[int], row: int, checked: bool) -> frozenset[int]:
    return selected | {row} if checked else selected - {row}
