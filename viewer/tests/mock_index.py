"""MOCK-INDEX.md at the top of the mock data (plan 27 §3c): every special file with its path, case,
what it tests and what LBD should do, from the rows the writers return.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from mock_cases import MockCase


def write(folder: Path, cases: List[MockCase]) -> None:
    """Write MOCK-INDEX.md into `folder`. Being built (plan 27)."""
