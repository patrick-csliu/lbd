"""Every combination of a saved view's style_name, style_base and style (plan 27 §3b.4, S1–S18), with
the presets they name written into the mock data's own config folder (never the user's): `lab` in
three versions, `talk`, `group` (renamed from `lab-2025`) and a style file.

A saved view keeps three style attributes in `/plot` (spec §plot):
- `style_name`: the preset or style file the view was made with;
- `style_base`: the whole style it was drawn with;
- `style`: the file's own changes on top.

The files go into `Styles/` of the mock data, at least two per name, so that the Styles page's
**Files using it…** and **Update files saved with it**, and the Figure page's "preset changed",
show several. They are written as Save view writes them (`lbd.set_plot` with the preset made whole);
only a base that isn't valid JSON (S18), which no LBD call writes, is written with h5py.

    LBD_CONFIG_DIR=<config> lbd-view <folder>     # the Styles page then lists lab, talk, group

`lab` has three versions: the preset in the config folder is the last ("now"); files saved with
the first two have an old base, so the Figure page says the preset changed and **Update files
saved with it** brings them up to date. `lp.plot(path)` says so too ("differs from 'lab' on this
computer"), which is the note those rows hold in `message`.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

import lbd
from mock_cases import MockCase, stamp

FOLDER = "Styles"
STYLE_FILE = "paper.lbd.json"

MM = 1 / 25.4                                          # inches per mm: figure.figsize is in inches

# The three versions of the preset `lab`, oldest first: each changes one more setting. LAB[-1] is
# the preset in the config folder ("now"); the first two are only bases of files saved before.
LAB: List[Dict[str, Any]] = [
    {"description": "Lab figures", "rcparams": {"font.size": 9}},
    {"description": "Lab figures", "rcparams": {"font.size": 9, "lines.linewidth": 1.5}},
    {"description": "Lab figures", "rcparams": {"font.size": 9, "lines.linewidth": 1.5, "axes.grid": True}},
]
# The same settings as lab now under another name: a file saved with it has the same base as one
# saved with lab now (S8). The description isn't part of the look (F-1709).
TALK = {**copy.deepcopy(LAB[-1]), "description": "The look of lab, under another name"}
# `group` was called `lab-2025` before it was renamed: files saved then carry the old name (S12).
GROUP = {"description": "Figures for the group's reports", "rcparams": {"figure.figsize": [120 * MM, 80 * MM]}}
# a preset that was deleted since: only the files saved with it still have its look (S11)
OLD_LAB = {"description": "A lab look before lab", "rcparams": {"axes.spines.top": False, "axes.spines.right": False}}
# a style file in a folder of the mock data, used instead of a preset (S13)
PAPER = {"description": "A style file for a paper",
         "rcparams": {"figure.figsize": [170 * MM, 64 * MM], "font.family": ["serif"], "font.size": 8}}
# a preset of an older LBD (style version 3) left in the config folder: listed apart, not read (S19)
OLDER_PRESET = {"lbd_style": 3, "description": "A look an older LBD saved", "figure": {"font": {"size_pt": 11}}}
# what an older LBD saved in a file: its own changes and its complete style (S19), never read
OLDER_OWN = {"lbd_style": 3, "figure": {"axes": {"grid": {"visible": True}}}}
OLDER_BASE = {"figure": {"width_mm": 120, "font": {"size_pt": 11}}}

DIFFERS = "differs from 'lab' on this computer"      # lp.plot's note on a base older than the preset
NEWER = "a newer LBD may have written them"           # its note on settings it can't use
NOT_JSON = "/plot/style_base is not valid JSON; ignored"
OLDER = "made by an older LBD"                        # the notes on S19's own style and base
WARNS = ("S11", "S16", "S17", "S18", "S19")           # left out by healthy=True

NO_OWN = {"own": "none", "set_with": "none (no own changes)", "settings": "none"}


def _whole(partial: Dict[str, Any]) -> Dict[str, Any]:
    """A style made complete as a file stores it (`style_base`): what Save view writes."""
    from lbd.plot.style import from_dict

    return from_dict(copy.deepcopy(partial)).model_dump(mode="json", exclude={"name"})


def write_presets(config: Path) -> Path:
    """`lab` (now), `talk`, and `group` renamed from `lab-2025`, into `config/styles` as the Styles
    page saves them. Refuses the user's own settings folder."""
    from lbd.plot.presets import PresetStore

    config = Path(config)
    if _is_users_own(config):
        raise ValueError(f"{config} is your own LBD settings folder: the mock data's presets go into a folder "
                         "of their own (make_mock_data.py --config, default FOLDER/_config)")
    store = PresetStore(config / "styles")
    store.save("lab", LAB[-1])
    store.save("talk", TALK)
    for name in ("group", "lab-2025"):              # written again: a rename needs the old name alone
        if store.is_customized(name):
            store.delete(name)
    store.save("lab-2025", GROUP)
    store.rename("lab-2025", "group")               # as Rename… does: `renamed_from: ["lab-2025"]`
    if store.renamed_from("group") != ["lab-2025"]:
        raise RuntimeError(f"{store.dir}: the preset group doesn't say it was renamed from lab-2025")
    # an older LBD's preset file, as it left it: the Styles page lists it as not used (plan 28a, D3)
    (store.dir / "older-look.lbd.json").write_text(json.dumps(OLDER_PRESET, indent=2), encoding="utf-8")
    if store.older_names() != ["older-look"]:
        raise RuntimeError(f"{store.dir}: older-look should be listed as an older LBD's preset")
    return store.dir


def _is_users_own(config: Path) -> bool:
    """Whether `config` is the LBD settings folder of this computer's user (not LBD_CONFIG_DIR's)."""
    import platformdirs

    own = Path(platformdirs.user_config_dir("lbd", appauthor=False, roaming=True))
    return config.resolve() == own.resolve()


def _data(path: Path, seed: int) -> Path:
    """A small file of two curves (so line widths, grid and legend show), titled by its name."""
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 1, 41)
    d = lbd.Dataset(title=path.stem, description="")
    d.add_axis("x", x, unit="s", label="Time")
    d.add_value("a", np.sin(2 * np.pi * x) + rng.normal(0, 0.03, x.size), axes="x", unit="V", label="First")
    d.add_value("b", np.cos(2 * np.pi * x) + rng.normal(0, 0.03, x.size), axes="x", unit="V", label="Second")
    return d.save(path)


def _row(path: Path, case: str, words: str, tests: str, name: str, base: str, own: Optional[Dict[str, str]] = None,
         expect: str = "read", message: Optional[List[str]] = None) -> MockCase:
    style = {"name": name, "base": base, **(own or NO_OWN)}
    return MockCase(path, case, words, tests, expect, "style", list(message or []), style=style)


def write_all(folder: Path, config: Path, healthy: bool = False) -> List[MockCase]:
    """Write the presets into `config` and the S-files into `folder`; their rows. `healthy`: without
    the cases that warn (S11, S16-S18)."""
    from lbd.plot.api import complete_style
    from lbd.plot.presets import PresetStore
    from lbd.plot.style import from_dict

    folder = Path(folder)
    store = PresetStore(write_presets(config))
    out = folder / FOLDER
    out.mkdir(parents=True, exist_ok=True)

    paper = from_dict(copy.deepcopy(PAPER))
    paper.name = "paper"
    style_file = paper.save(out / STYLE_FILE)

    now = {n: store.style(n).model_dump(mode="json", exclude={"name"}) for n in ("default", "lab", "talk", "group")}
    lab = [_whole(v) for v in LAB[:-1]] + [now["lab"]]
    if lab[-1] != _whole(LAB[-1]):
        raise RuntimeError(f"{store.dir}: the preset lab isn't the last of its three versions")

    rows: List[MockCase] = []
    seed = [27_000]

    def file(words: str) -> Path:
        seed[0] += 1
        return _data(out / f"{words}.lbd", seed[0])

    def view(words: str, **plot: Any) -> Path:
        p = file(words)
        lbd.set_plot(p, **plot)
        return p

    # S1: nothing saved
    p = file("no style saved")
    rows.append(_row(p, "S1", "no style saved", "No style name, base or own changes: drawn with the default look.",
                     "none", "none"))
    # S2: own changes on the default
    own2 = {"rcparams": {"font.size": 12, "axes.grid": True}}
    p = view("own changes on the default look", style=own2)
    rows.append(_row(p, "S2", "own changes on the default look",
                     "No style name or base, only the file's own changes: the default look with them on top.",
                     "none", "none", {"own": "font size 12 pt, grid shown", "set_with": "Style section",
                                      "settings": ["rcparams.font.size", "rcparams.axes.grid"]}))
    # S3: the built-in preset, up to date (two files)
    for words in ("the built-in preset", "the built-in preset, second file"):
        p = view(words, style_name="default", style_base=now["default"])
        rows.append(_row(p, "S3", words, "Saved with the built-in preset as it is now: up to date.",
                         "default", "default, as it is now"))
    # S4: lab now
    p = view("lab as it is now", style_name="lab", style_base=lab[2])
    rows.append(_row(p, "S4", "lab as it is now",
                     "Saved with the user preset lab as it is now: up to date; listed under Styles, lab, Files using it.",
                     "lab", "lab, version 3 of 3 (as it is now)"))
    # S5-S7: lab changed since the save
    changed = ("Saved with lab as it was before a change: drawn with the saved look; the Figure page says the "
               "preset changed; listed under Styles, lab, Update files saved with it.")
    p = view("lab before a change", style_name="lab", style_base=lab[0])
    rows.append(_row(p, "S5", "lab before a change", changed, "lab", "lab, version 1 of 3", message=[DIFFERS]))
    p = view("lab before a change, second file", style_name="lab", style_base=lab[0])
    rows.append(_row(p, "S6", "lab before a change, second file",
                     "A second file with the same name and the same old base as S5: both listed for an update.",
                     "lab", "lab, version 1 of 3: the same base as S5", message=[DIFFERS]))
    p = view("lab in between", style_name="lab", style_base=lab[1])
    rows.append(_row(p, "S7", "lab in between",
                     "The same name as S5 with another old base (three versions of lab in all): listed for an update.",
                     "lab", "lab, version 2 of 3", message=[DIFFERS]))
    # S8: another name, the same base as S4 (two files)
    for words in ("talk, the same look as lab", "talk, the same look as lab, second file"):
        p = view(words, style_name="talk", style_base=lab[2])
        rows.append(_row(p, "S8", words, "Saved with talk, whose base is the same as S4's (lab now): "
                         "different names, the same look; up to date.", "talk", "the same base as S4"))
    # S9: lab now with own changes
    own9 = {"rcparams": {"axes.spines.top": False, "axes.spines.right": False, "xtick.direction": "out",
                         "ytick.direction": "out"}}
    p = view("lab as it is now, with own changes", style_name="lab", style_base=lab[2], style=own9)
    rows.append(_row(p, "S9", "lab as it is now, with own changes",
                     "Saved with lab as it is now and own changes on top: up to date, the own changes drawn over it.",
                     "lab", "lab, version 3 of 3 (as it is now)",
                     {"own": "open frame (no top and right lines), ticks pointing out", "set_with": "All style settings",
                      "settings": ["rcparams.axes.spines.top", "rcparams.axes.spines.right",
                                   "rcparams.xtick.direction", "rcparams.ytick.direction"]}))
    # S10: an old base and own changes over what changed
    own10 = {"rcparams": {"lines.linewidth": 2.0, "axes.grid": True, "lines.solid_capstyle": "round"}}
    p = view("lab before a change, with own changes over it", style_name="lab", style_base=lab[0], style=own10)
    rows.append(_row(p, "S10", "lab before a change, with own changes over it",
                     "An old lab base with own changes to the settings lab changed since: drawn with the own changes; "
                     "listed for an update, which keeps them.", "lab", "lab, version 1 of 3",
                     {"own": "line width 2 pt, grid shown, round line ends (lines.solid_capstyle)",
                      "set_with": "All style settings",
                      "settings": ["rcparams.lines.linewidth", "rcparams.axes.grid", "rcparams.lines.solid_capstyle"]},
                     message=[DIFFERS]))
    if not healthy:
        # S11: a deleted preset: the file's own base is drawn
        for words in ("a deleted preset", "a deleted preset, second file"):
            p = view(words, style_name="old-lab", style_base=_whole(OLD_LAB))
            rows.append(_row(p, "S11", words, "Saved with old-lab, a preset deleted since: drawn with the base saved "
                             "in the file; the Figure page names it as the file's saved style.",
                             "old-lab", "old-lab, as it was before it was deleted"))
    # S12: a renamed preset, followed through renamed_from (two files)
    for words in ("a renamed preset", "a renamed preset, second file"):
        p = view(words, style_name="lab-2025", style_base=now["group"])
        rows.append(_row(p, "S12", words, "Saved with lab-2025, renamed to group since: listed under Styles, group, "
                         "Files using it (the preset's renamed_from).", "lab-2025",
                         "group as it is now, saved when it was called lab-2025"))
    # S13: a style file instead of a preset (two files)
    name, base = complete_style(style_file)
    for words in ("a style file", "a style file, second file"):
        p = view(words, style_name=name, style_base=base)
        rows.append(_row(p, "S13", words, f"Saved with the style file {STYLE_FILE} (in this folder) instead of a "
                         "preset: drawn with its base.", name, f"{STYLE_FILE} as it is now"))
    # S14: a base without a name
    p = view("a base without a name", style_base=_whole({"rcparams": {"savefig.dpi": 300,
                                                                       "figure.figsize": [100 * MM, 64 * MM]}}))
    rows.append(_row(p, "S14", "a base without a name",
                     "A base saved without a style name (the file's own style made whole): drawn with it, in no "
                     "preset's lists.", "none", "a base of the file's own: 100 mm wide, 300 dpi, no name"))
    # S15: an older writer: the name alone
    p = view("lab by name only", style_name="lab")
    rows.append(_row(p, "S15", "lab by name only", "An older writer's file: the name lab without a base, so the "
                     "preset lab on this computer chooses the look.", "lab", "none: an older writer saved only the name"))
    if not healthy:
        # S16: keys only a newer LBD knows
        newer = copy.deepcopy(lab[2])
        newer["lbd"]["shadow"] = {"visible": True}
        newer["animation"] = {"frames": 10}
        p = view("lab with settings of a newer LBD", style_name="lab", style_base=newer)
        rows.append(_row(p, "S16", "lab with settings of a newer LBD",
                         "A base with keys only a newer LBD knows: they are kept in the file and left out of the "
                         "drawing, with a note.", "lab", "has keys only a newer LBD knows (on lab now)",
                         expect="warn", message=[NEWER, "lbd.shadow", "animation"]))
        # S17: a bad value
        bad = copy.deepcopy(lab[2])
        bad["rcparams"]["font.size"] = "huge"
        p = view("lab with a bad value", style_name="lab", style_base=bad)
        rows.append(_row(p, "S17", "lab with a bad value",
                         "A base with a value that isn't valid (a font size in words): that value is left out with a "
                         "note, the rest drawn; so it differs from lab here.", "lab",
                         "lab now with a bad value (font.size 'huge')",
                         expect="warn", message=[NEWER, "font.size", DIFFERS]))
        # S18: a base that isn't JSON: written after the stamp (stamp's save would leave it out)
        p = view("lab with a base that isn't JSON", style_name="lab", style_base=lab[2])
        rows.append(_row(p, "S18", "lab with a base that isn't JSON",
                         "A base that isn't valid JSON: it is ignored with a note and the preset lab here is used.",
                         "lab", "not valid JSON", expect="warn", message=[NOT_JSON]))
        # S19: what an older LBD saved (style version 3): its own changes and base are not read
        p = view("lab, saved by an older LBD", style_name="lab", style_base=lab[2])
        rows.append(_row(p, "S19", "lab, saved by an older LBD",
                         "Own changes and a base an older LBD saved (style version 3): neither is read, with a note "
                         "for each when the file is read; the preset lab here is used. They stay in the file until a "
                         "new style replaces them.", "lab", "an older LBD's (no style version), not read",
                         {"own": "an older LBD's (style version 3, grid shown), not read", "set_with": "an older LBD",
                          "settings": ["lbd_style", "figure.axes.grid.visible"]},
                         expect="warn", message=[OLDER, "own style changes", "complete style"]))

    for row in rows:
        stamp(row)
    if not healthy:
        _break_base(next(r.path for r in rows if r.case == "S18"))
        _older_lbd(next(r.path for r in rows if r.case == "S19"))
    return rows


def _older_lbd(path: Path) -> None:
    """/plot/style and style_base as an older LBD wrote them: lbd writes only this LBD's version,
    so they go in with h5py, after the stamp."""
    import h5py

    with h5py.File(path, "r+") as f:
        f["plot"].attrs["style"] = json.dumps(OLDER_OWN)
        f["plot"].attrs["style_base"] = json.dumps(OLDER_BASE)


def _break_base(path: Path) -> None:
    """/plot/style_base as a text that isn't JSON: no LBD call writes one."""
    import h5py

    with h5py.File(path, "r+") as f:
        f["plot"].attrs["style_base"] = '{"rcparams": {"font.size": '
    with h5py.File(path, "r") as f:
        text = f["plot"].attrs["style_base"]
    try:
        json.loads(text)
    except ValueError:
        return
    raise RuntimeError(f"{path}: its style_base should not be valid JSON")  # pragma: no cover
