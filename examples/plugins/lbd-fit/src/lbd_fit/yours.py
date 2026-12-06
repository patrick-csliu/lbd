"""Your own fit scripts (the plugin's setting `scripts`: a list of Python files) and the plugin's
status item. A script that can't be used is said, with its file and line, and written in the
plugin's log; the others are offered beside the built-in models. Running a script runs its code,
with the plugin's rights."""

from pathlib import Path
from typing import List, Tuple

from lbd.plugins import log

from .models import MODELS, Model
from .scripts import ScriptError, load_script


# --8<-- [start:your_models]
def your_models(ctx) -> Tuple[List[Model], List[ScriptError]]:
    """The models of the scripts in the plugin's settings, and the scripts that can't be used
    (each also written in the plugin's log)."""
    found, broken = [], []
    for path in ctx.settings.get("scripts", []) if ctx is not None else []:
        try:
            found.append(load_script(path))
        except ScriptError as e:
            log.warning("%s", e)
            broken.append(e)
    return found, broken
# --8<-- [end:your_models]


def describe(m: Model) -> str:
    what = {1: "curves", 2: "maps"}.get(m.dimensions, f"{m.dimensions} coordinates")
    return f"{m.title} ({Path(m.source).name}): {what}; parameters {', '.join(m.parameters)}"


def check_scripts(ctx=None):
    """A command (☰ → Tools → Fit): each of your fit scripts, with its model or what is wrong."""
    found, broken = your_models(ctx)
    if not found and not broken:
        return ("Fit: you have no fit scripts. Add them in Settings → Plugins → Fit → Your fit scripts "
                "(a Python file with a function model(x, a, b, …)).")
    lines = [f"Fit: {len(found)} of {len(found) + len(broken)} fit scripts can be used."]
    lines += [f"- {describe(m)}" for m in found]
    lines += [f"- can't be used: {e}" for e in broken]
    return "\n".join(lines)


# --8<-- [start:status]
def status(ctx=None):
    """The status item's box: what the plugin offers (its text rows). Its counts are the
    manifest's: LBD counts the files, the plugin never sees them."""
    found, broken = your_models(ctx)
    yours = f"{len(found)}" + (f" ({len(broken)} can't be used: ☰ → Tools → Fit → Check your fit scripts)" if broken else "")
    return [("Built-in models", len(MODELS)), ("Your fit scripts", yours)]
# --8<-- [end:status]
