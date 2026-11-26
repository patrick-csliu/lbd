"""Saved views, styles and annotations on files the mock data already has (plan 27 §3b.1–3): every
plot type with a saved view, styles set the three ways the Figure page offers (its Style section,
All style settings, JSON only), and annotations, on about 40 files of Lab library/ and Panels/, not
all. Each file says what it shows (mock_cases.stamp, with mock.style and mock.view).
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from mock_cases import MockCase


def apply(folder: Path) -> List[MockCase]:
    """Give some files of `folder` (the mock data's top folder) a look; their rows. Being built (plan 27)."""
    return []
