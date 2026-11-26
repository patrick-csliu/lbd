"""Every combination of a saved view's style_name, style_base and style (plan 27 §3b.4, S1–S18), with
the presets they name written into the mock data's own config folder (never the user's): `lab` in
three versions, `talk`, `group` (renamed from `lab-2025`) and a style file.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from mock_cases import MockCase


def write_all(folder: Path, config: Path, healthy: bool = False) -> List[MockCase]:
    """Write the presets into `config` and the S-files into `folder`; their rows. `healthy`: without
    the cases that warn (S11, S16-S18). Being built (plan 27)."""
    return []
