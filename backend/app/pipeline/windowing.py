"""Non-overlapping inclusive date-window helpers for openFDA pagination."""

from dataclasses import dataclass
from datetime import date, timedelta

# openFDA enforces a practical skip ceiling of 25,000 records per search query.
OPENFDA_MAX_SKIP = 25_000


@dataclass(frozen=True)
class DateWindow:
    """Inclusive date range [start, end] for windowed openFDA extraction."""

    start: date
    end: date

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError(f"DateWindow end ({self.end}) precedes start ({self.start})")

    @property
    def days(self) -> int:
        """Inclusive number of days covered by this window."""
        return (self.end - self.start).days + 1

    def can_split(self) -> bool:
        """True if this window spans more than a single calendar day."""
        return self.end > self.start

    def split_in_half(self) -> tuple["DateWindow", "DateWindow"]:
        """Split this window into two contiguous, non-overlapping inclusive windows."""
        if not self.can_split():
            raise ValueError(f"Cannot split single-day window {self.start}")
        mid_offset = (self.end - self.start).days // 2
        mid = self.start + timedelta(days=mid_offset)
        return DateWindow(self.start, mid), DateWindow(mid + timedelta(days=1), self.end)

    def format_recall_range(self) -> str:
        """Format inclusive openFDA recall range on `event_date_initiated` (YYYY-MM-DD)."""
        return f"event_date_initiated:[{self.start.isoformat()}+TO+{self.end.isoformat()}]"

    def format_event_range(self) -> str:
        """Format inclusive openFDA event range on `date_received` (YYYYMMDD)."""
        return f"date_received:[{self.start.strftime('%Y%m%d')}+TO+{self.end.strftime('%Y%m%d')}]"


def generate_date_windows(start: date, end: date, window_days: int = 30) -> list[DateWindow]:
    """Partition [start, end] into contiguous, non-overlapping inclusive windows."""
    if end < start:
        raise ValueError(f"end ({end}) must be >= start ({start})")
    if window_days < 1:
        raise ValueError(f"window_days ({window_days}) must be >= 1")

    windows: list[DateWindow] = []
    cursor = start
    step = timedelta(days=window_days - 1)
    while cursor <= end:
        window_end = min(cursor + step, end)
        windows.append(DateWindow(start=cursor, end=window_end))
        cursor = window_end + timedelta(days=1)
    return windows


def build_recall_search(product_code: str, window: DateWindow) -> str:
    """Construct openFDA device/recall.json search expression."""
    code = product_code.strip().upper()
    return f"product_code:{code}+AND+{window.format_recall_range()}"


def build_event_search(product_code: str, window: DateWindow) -> str:
    """Construct openFDA device/event.json search expression."""
    code = product_code.strip().upper()
    return f"device.device_report_product_code:{code}+AND+{window.format_event_range()}"
