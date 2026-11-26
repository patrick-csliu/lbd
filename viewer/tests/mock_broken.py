"""Broken/ of the mock data (plan 27 §3): every kind of failed or odd file LBD knows, each with what
LBD should do with it. format/ and saved-views/ (lane B1); while-measuring/ and limits/ come from
mock_broken_live.py (lane B2). A README.txt in each folder lists its files.

    uv run python viewer/tests/mock_broken.py FOLDER
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from mock_cases import MockCase


def write_all(folder: Path) -> List[MockCase]:
    """Write Broken/ into `folder` (the mock data's top folder); its rows. Being built (plan 27)."""
    return []
