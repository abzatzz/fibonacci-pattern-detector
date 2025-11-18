"""
Fiba Tracker - Time Formatting Utilities

Helper functions for formatting timestamps in logs.
"""

from datetime import datetime


def format_bar_time(timestamp_ms: int) -> str:
    """
    Format timestamp for bar logs

    Args:
        timestamp_ms: Timestamp in milliseconds

    Returns:
        Formatted string: "15 ноя 15:00"

    Example:
        >>> format_bar_time(1699200000000)
        "5 ноя 19:46"
    """
    dt = datetime.utcfromtimestamp(timestamp_ms / 1000)

    months_ru = [
        'янв', 'фев', 'мар', 'апр', 'май', 'июн',
        'июл', 'авг', 'сен', 'окт', 'ноя', 'дек'
    ]

    day = dt.day
    month = months_ru[dt.month - 1]
    hour = dt.hour
    minute = dt.minute

    return f"{day} {month} {hour:02d}:{minute:02d}"


def format_bar_time_full(timestamp_ms: int) -> str:
    """
    Format timestamp with full UTC time

    Args:
        timestamp_ms: Timestamp in milliseconds

    Returns:
        Formatted string: "2024-11-05 19:46:40 UTC"
    """
    dt = datetime.utcfromtimestamp(timestamp_ms / 1000)
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")