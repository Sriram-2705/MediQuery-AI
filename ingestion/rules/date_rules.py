"""
Date Format Normalization Rules.

Parses dates in various formats used by different hospitals and
converts them to ISO 8601 (YYYY-MM-DD) format.
"""

import re
from datetime import datetime
from typing import Optional

# ---------------------------------------------------------------------------
# Known Date Formats (ordered from most specific to least)
# ---------------------------------------------------------------------------
DATE_FORMATS = [
    # Hospital A: MM/DD/YYYY
    "%m/%d/%Y",
    # Hospital B: DD-Mon-YYYY (e.g. 15-Jan-2025)
    "%d-%b-%Y",
    # Hospital B with time: DD-Mon-YYYY HH:MM:SS
    "%d-%b-%Y %H:%M:%S",
    # Hospital C: YYYY/MM/DD HH:MM
    "%Y/%m/%d %H:%M",
    # Hospital C: YYYY/MM/DD
    "%Y/%m/%d",
    # Hospital D: DD.MM.YYYY
    "%d.%m.%Y",
    # ISO 8601 (already canonical)
    "%Y-%m-%d",
    # ISO 8601 with time
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S.%fZ",
    # Common US format
    "%m-%d-%Y",
    # European with slash
    "%d/%m/%Y",
    # Compact
    "%Y%m%d",
    # Textual
    "%B %d, %Y",       # January 15, 2025
    "%b %d, %Y",       # Jan 15, 2025
    "%d %B %Y",         # 15 January 2025
    "%d %b %Y",         # 15 Jan 2025
]


def normalize_date(date_str: Optional[str]) -> Optional[str]:
    """
    Normalize a date string to ISO 8601 (YYYY-MM-DD) format.

    Tries multiple known date formats and returns the first successful
    parse as an ISO date string. Returns None if parsing fails.

    Args:
        date_str: A date string in any supported format.

    Returns:
        ISO 8601 date string (YYYY-MM-DD) or None if unparseable.
    """
    if not date_str or not isinstance(date_str, str):
        return None

    date_str = date_str.strip()

    # Already in ISO format?
    if re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        return date_str

    # Try each known format
    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(date_str, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Try extracting a date from within a longer string
    # Matches patterns like "2024/01/15 14:30" or "15.01.2024"
    date_patterns = [
        (r"(\d{4})[/\-](\d{1,2})[/\-](\d{1,2})", lambda m: f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"),
        (r"(\d{1,2})[./](\d{1,2})[./](\d{4})", lambda m: f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"),
        (r"(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})", lambda m: f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"),
    ]

    for pattern, formatter in date_patterns:
        match = re.search(pattern, date_str)
        if match:
            try:
                result = formatter(match)
                # Validate the result
                datetime.strptime(result, "%Y-%m-%d")
                return result
            except (ValueError, IndexError):
                continue

    return None


def calculate_age(dob_str: Optional[str]) -> Optional[int]:
    """
    Calculate age from a date of birth string.

    Args:
        dob_str: Date of birth in any supported format.

    Returns:
        Age as an integer, or None if DOB cannot be parsed.
    """
    normalized = normalize_date(dob_str)
    if not normalized:
        return None

    try:
        dob = datetime.strptime(normalized, "%Y-%m-%d")
        today = datetime.now()
        age = today.year - dob.year
        if (today.month, today.day) < (dob.month, dob.day):
            age -= 1
        return age if age >= 0 else None
    except ValueError:
        return None
