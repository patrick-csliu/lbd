"""Named style presets, shared by LBD Viewer and Python scripts.

Presets live in the LBD settings folder (LBD_CONFIG_DIR overrides it):
    Windows  %APPDATA%\\lbd\\styles\\<name>.lbd.json
    Linux    ~/.config/lbd/styles/<name>.lbd.json
A preset file stores only the settings that differ from LBD's built-in style, with
`"lbd_style": 4`. A preset file of an older LBD (style version 3 or before) is not read: it is
listed by `older_names()`, to delete or make again (plan 28a, D3); nothing is converted.
"""

from __future__ import annotations

import copy
import fnmatch
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple, Union

from lbd import _durable
from lbd.io import THE_COMPUTER, YOUR_FILE, _warn

from .style import (STYLE_SUFFIX, STYLE_VERSION, OlderStyleError, Style, StyleError,
                    StyleWarning, deep_merge, from_dict, is_older, older_style_text, split_unusable)

# The built-in presets: their settings over LBD's built-in style (style.BUILTIN_RCPARAMS …)
BUILTIN_PRESETS: Dict[str, Dict[str, Any]] = {
    "default": {},   # the built-in style itself, its description too (Style.description)
}

# Presets a plugin brings (plan 30, 3c; choice A20), "<plugin id>.<name>": given as the built-in ones
# are (changed here, they are a file; Reset goes back). Filled by lbd.plot.plugin_parts from the
# manifests of the plugins in use, with the plugin's name for each and the title its manifest gives
# it (shown in place of the name, plan 35 §16); empty without plugins.
PLUGIN_PRESETS: Dict[str, Dict[str, Any]] = {}
PLUGIN_PRESET_OF: Dict[str, str] = {}
PLUGIN_PRESET_TITLE: Dict[str, str] = {}


def _given() -> Dict[str, Dict[str, Any]]:
    """The presets there without a file: LBD's built-in ones, and those of plugins in use."""
    return {**PLUGIN_PRESETS, **BUILTIN_PRESETS} if PLUGIN_PRESETS else BUILTIN_PRESETS

# A preset file's list of the names the preset had before (Rename), beside "name": not a style setting.
RENAMED_FROM = "renamed_from"

# A preset file changed less than this many seconds ago is read each time (PresetStore._stored): some
# file systems keep times only to 2 s, so two changes in a row could look like one.
SETTLED_AFTER = 2.5

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}$")
# File names Windows reserves (also with an extension), so no preset may be called that.
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def config_dir() -> Path:
    """The LBD settings folder: `$LBD_CONFIG_DIR`, else `%APPDATA%\\lbd` / `~/.config/lbd`.

    Presets are in its `styles` subfolder; LBD Viewer keeps `settings.json` there.
    """
    env = os.environ.get("LBD_CONFIG_DIR")
    if env:
        return Path(env)
    try:
        import platformdirs
    except ImportError:  # pragma: no cover - depends on the environment
        raise ImportError('lbd.plot needs platformdirs. Install it with:  pip install "lbd[plot]"') from None
    return Path(platformdirs.user_config_dir("lbd", appauthor=False, roaming=True))


def check_name(name: Any) -> str:
    """Raise StyleError unless `name` can be a preset name (and a file name on every system)."""
    if not isinstance(name, str):
        raise StyleError(f"a style name must be text, not {type(name).__name__}")
    if not _NAME_RE.match(name) or name.endswith((".", " ")):
        raise StyleError(f"invalid style name {name!r}: use letters, digits, space, '_', '.', '-' "
                         "(at most 64; starting with a letter or digit, not ending with '.' or space)")
    if name.split(".")[0].strip().lower() in _RESERVED:
        raise StyleError(f"{name!r} can't be a style name (it is a reserved file name on Windows)")
    return name


class StyleConflict(StyleError):
    """A save refused because the preset changed, or was made, meanwhile (another tab or program)."""


def _reconcile(partial: Mapping[str, Any], kept: Mapping[str, Any]) -> "tuple[Dict[str, Any], Dict[str, Any]]":
    """`partial` (settings sent to save) and `kept` (what the stored preset holds that this LBD
    can't use), made to agree: a kept value sent back unchanged is taken out of `partial` (it comes
    back from `kept`, unchecked); a value sent for a kept setting replaces it (and is checked)."""
    partial, kept = copy.deepcopy(dict(partial)), copy.deepcopy(dict(kept))

    def walk(p: Dict[str, Any], k: Dict[str, Any]) -> None:
        for key in list(k):
            if key not in p:
                continue
            if isinstance(k[key], dict) and isinstance(p[key], dict):
                walk(p[key], k[key])
                if not p[key]:
                    del p[key]
                if not k[key]:
                    del k[key]
            elif p[key] == k[key]:
                del p[key]
            else:
                del k[key]

    walk(partial, kept)
    return partial, kept


class PresetStore:
    """The style presets on this computer: the same list LBD Viewer's Styles page shows.

    A **preset** is a named style, e.g. `thesis`. Presets are stored as `<name>.lbd.json` in
    `<settings folder>/styles`, holding only the settings that differ from the built-in
    defaults. The built-in preset is `default` (the journal style for APS and AIP); you can
    change it too (and reset it by deleting).

    **When do you need this class?** For everyday plotting, no: pass a preset name to
    `lp.use("thesis")`, `lp.plot(..., style="thesis")` or `lp.load_style("thesis")`. Use a
    `PresetStore` to *manage* presets from code: create or update one (`save`), list them
    (`names`), remove one (`delete`), rename one (`rename`), add a style file as a preset
    (`import_file`), or put a preset and a file's own changes together (`resolve`).

    How a figure's style is put together (each layer overrides the one before):

    ```
    built-in defaults  <-  preset  <-  the file's own style  <-  unsaved changes
    ```

    A file saved with its style whole (`style_base`) starts from that saved style instead of
    the preset of that name here.

    Parameters
    ----------
    directory : path, optional
        The styles folder. Default: the LBD settings folder (`%APPDATA%\\lbd\\styles` on
        Windows, `~/.config/lbd/styles` on Linux, or `$LBD_CONFIG_DIR/styles`). Pass a folder
        to keep presets elsewhere, e.g. in a test.

    Examples
    --------
    >>> store = lp.PresetStore()
    >>> store.save("paper", {"rcparams": {"figure.figsize": [90 / 25.4, 64 / 25.4], "font.size": 9}})
    >>> lp.load_style("paper").rc("font.size")
    9.0
    """

    def __init__(self, directory: Union[str, Path, None] = None):
        if directory is not None and not isinstance(directory, (str, os.PathLike)):
            raise TypeError(f"directory must be a path, not {type(directory).__name__}")
        if directory is not None and str(directory) == "":
            raise ValueError("directory must not be empty; pass None for the LBD settings folder")
        self.dir = Path(directory) if directory is not None else config_dir() / "styles"
        self._lock = threading.RLock()
        # what `_stored` found, until a preset file changes: (every file's name, time and size,
        # {name: made by an older LBD}, the files that aren't presets)
        self._seen: Optional[Tuple[Any, Dict[str, bool], List[str]]] = None

    # -- files

    def _path(self, name: str) -> Path:
        return self.dir / f"{name}{STYLE_SUFFIX}"

    def _existing(self, name: str) -> Optional[Path]:
        p = self._path(name)
        return p if p.is_file() else None

    def _canonical(self, name: str) -> Optional[str]:
        """The stored spelling of a name that matches `name` ignoring case, if any."""
        for n in self.names():
            if n.lower() == name.lower():
                return n
        return None

    # -- queries

    def names(self) -> List[str]:
        """Names of all presets: `default` first, then the others alphabetically.

        Use it to show the choices, e.g. in an error message or a notebook widget.
        `lp.list_styles()` is the same list.

        Returns
        -------
        list of str

        Warns
        -----
        StyleWarning
            The styles folder has `.json` files that aren't presets (not `<name>.lbd.json`, or
            a name that can't be a preset name); they are not listed.
        """
        names = set(_given())
        names.update(n for n, older in self._stored().items() if not older)
        return sorted(names, key=lambda n: (n != "default", n.lower()))

    def older_names(self) -> List[str]:
        """Names of the preset files made by an older LBD (style version 3 or before): they are not
        read and not converted (plan 28a, D3). LBD Viewer's Styles page lists them as "made by an
        older LBD, not used", to delete or make again. A built-in name among them draws as built in."""
        return sorted((n for n, older in self._stored().items() if older), key=str.lower)

    def is_older(self, name: str) -> bool:
        """Whether the preset file of `name` was made by an older LBD (so it is not read)."""
        return self._stored().get(check_name(name), False)

    def _stored(self) -> Dict[str, bool]:
        """Each preset file's name → whether it was made by an older LBD. The files are read again
        only when one of them changed (its time or size), came or went: the names are asked for
        on almost every request of LBD Viewer (plan 41, A4)."""
        files = []
        try:
            with os.scandir(self.dir) as entries:
                for e in entries:
                    if fnmatch.fnmatch(e.name, "*.json") and e.is_file():
                        st = e.stat()
                        files.append((e.name, st.st_mtime_ns, st.st_size))
        except OSError:                              # no styles folder (yet): no preset files
            files = []
        key = sorted(files)
        with self._lock:
            seen = self._seen
        if seen is None or seen[0] != key:
            found: Dict[str, bool] = {}
            skipped = []
            keep = all(time.time() - mtime / 1e9 > SETTLED_AFTER for _, mtime, _ in key)
            for file_name, _, _ in key:
                if not file_name.endswith(STYLE_SUFFIX):
                    skipped.append(file_name)
                    continue
                try:
                    name = check_name(file_name[: -len(STYLE_SUFFIX)])
                except StyleError:
                    skipped.append(file_name)
                    continue
                older = _read_older(self.dir / file_name)
                keep = keep and older is not None     # held by another program now: read again next time
                found[name] = bool(older)
            seen = (key, found, skipped)
            with self._lock:
                self._seen = seen if keep else None
        found, skipped = dict(seen[1]), seen[2]
        if skipped:
            _warn(f"{self.dir}: these files are not listed as presets (a preset file is <name>{STYLE_SUFFIX} "
                  f"with a valid name): {', '.join(sorted(skipped))}", StyleWarning, cause=THE_COMPUTER)
        return found

    def is_builtin(self, name: str) -> bool:
        """Whether `name` is a built-in preset (`default`, or one a plugin in use brings: see
        `plugin_of`)."""
        return check_name(name) in _given()

    def plugin_of(self, name: str) -> Optional[str]:
        """The name of the plugin that brings the preset `name`, or None."""
        return PLUGIN_PRESET_OF.get(check_name(name))

    def title_of(self, name: str) -> Optional[str]:
        """The title a plugin gives its preset `name`, or None (LBD's and yours: the name)."""
        return PLUGIN_PRESET_TITLE.get(check_name(name))

    def is_customized(self, name: str) -> bool:
        """Whether a preset file exists for `name`: a user preset, or a built-in one that was changed.

        `delete` on a customized built-in preset resets it; on an unchanged built-in it fails.
        """
        return self._existing(check_name(name)) is not None

    def preset(self, name: str) -> Dict[str, Any]:
        """The preset's own settings, as stored: only what differs from the defaults.

        Use it to see or copy what a preset changes. For the complete style use
        [`style`][lbd.plot.PresetStore.style] or `lp.load_style(name)`.

        Returns
        -------
        dict
            Partial settings, e.g. `{"lbd_style": 4, "rcparams": {"font.size": 9}}`.

        Raises
        ------
        KeyError
            No preset with that name.
        OlderStyleError
            The preset file was made by an older LBD (it is not read).
        StyleError
            Invalid name, or the preset file can't be read or isn't a JSON object.
        """
        check_name(name)
        path = self._existing(name)
        if path and _older_file(path):
            if name in _given():
                _warn(f"{older_style_text(_file_version(path), path.name)}; the built-in {name!r} is used (delete "
                      "the file to stop this note)", StyleWarning, cause=THE_COMPUTER)
                return {"lbd_style": STYLE_VERSION, **copy.deepcopy(_given()[name])}
            raise OlderStyleError(older_style_text(_file_version(path), path.name))
        if path:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                raise StyleError(f"preset file {path} is not valid JSON: {e}") from None
            except OSError as e:
                raise StyleError(f"can't read the preset file {path}: {e.strerror or e}") from None
            if not isinstance(data, dict):
                raise StyleError(f"preset file {path} must contain a JSON object, not {type(data).__name__}")
            data.pop("name", None)
            data.pop(RENAMED_FROM, None)        # the preset's old names: about the preset, not a setting
            return data
        if name in _given():
            return {"lbd_style": STYLE_VERSION, **copy.deepcopy(_given()[name])}
        raise KeyError(f"no style preset named {name!r}; available: {', '.join(self.names())}")

    def style(self, name: str) -> Style:
        """The complete `Style` of a preset (defaults with the preset's settings merged in).

        The same as `lp.load_style(name)` for a preset name.

        Raises
        ------
        KeyError
            No preset with that name.
        StyleError
            Invalid name or unreadable preset.

        Warns
        -----
        StyleWarning
            The preset file has settings this version doesn't know; they are ignored.
        """
        path = self._existing(check_name(name))
        s = from_dict(self.preset(name), unknown="warn", where=path.name if path else name)
        s.name = name
        return s

    # -- changes

    def save(self, name: str, data: Mapping[str, Any], *, if_version: Optional[str] = None,
             new: bool = False) -> Dict[str, Any]:
        """Create or update a preset, as the viewer's Styles page does.

        The preset is available at once in the viewer (after a refresh) and in every Python
        session. Saving under a built-in name changes that built-in preset.

        Parameters
        ----------
        name : str
            Letters, digits, space, `_`, `.`, `-` (at most 64). Names are not case-sensitive:
            saving `Paper` when `paper` exists is refused.
        data : dict
            Settings, partial is fine. Only the differences
            from the defaults are written. What the stored preset holds that this LBD can't use
            ([`kept`][lbd.plot.PresetStore.kept]) is written back unchanged; a value given here for
            such a setting replaces it.
        if_version : str, optional
            Save only if the preset is still at this [`version`][lbd.plot.PresetStore.version]
            (checked under the store's lock, so of two saves from the same copy only one wins).
        new : bool
            Save only if no preset of that name exists (a new preset, a copy).

        Returns
        -------
        dict
            What was stored: `{"lbd_style": 4, "name": ..., <changed settings>}`.

        Raises
        ------
        StyleError
            Invalid name, a name that differs from an existing one only in case, an unknown
            setting, or an invalid value (the message names it).
        StyleConflict
            `if_version` or `new` doesn't hold: changed or made meanwhile (another tab or program).

        Examples
        --------
        >>> lp.PresetStore().save("paper", {"rcparams": {"font.size": 9}})
        """
        check_name(name)
        if not isinstance(data, Mapping):
            raise StyleError(f"a style must be a dict (JSON object), not {type(data).__name__}")
        if "lbd_style" in data and is_older(data):
            raise OlderStyleError(older_style_text(data.get("lbd_style"), f"the style {name!r}"))
        partial = {k: v for k, v in data.items() if k not in ("name", RENAMED_FROM, "lbd_style")}
        with self._lock:
            existing = self._canonical(name)
            if new and existing is not None:
                raise StyleConflict(f"a style named {existing!r} already exists (just made in another tab or "
                                    "program?); choose another name")
            if existing is not None and existing != name:
                raise StyleError(f"a style named {existing!r} already exists; names are not case-sensitive")
            if if_version is not None and self.version(name) != if_version:
                raise StyleConflict(f"the style {name!r} was changed since this page loaded it (in another tab or "
                                    "program); reload it to see those changes, or overwrite them")
            # what the stored preset holds that this LBD can't use (a newer LBD, or another computer,
            # wrote it): kept, so saving here never removes it (plan 20.21 bug 2; plan 23 F-700).
            # Sent back unchanged, it is not checked again; a value set here replaces it.
            partial, kept = _reconcile(partial, self.kept(name))
            full = from_dict(partial)   # raises on unknown keys and bad values
            stored = {"lbd_style": STYLE_VERSION, "name": name, **full.diff()}
            if kept:
                stored = deep_merge(kept, stored)
            old_names = self.renamed_from(name)
            if old_names:
                stored[RENAMED_FROM] = old_names
            self._write(name, stored)
        return stored

    def renamed_from(self, name: str) -> List[str]:
        """The names this preset had before (oldest first), from **Rename…** or
        [`rename`][lbd.plot.PresetStore.rename]: files saved with an old name are its users too."""
        path = self._existing(check_name(name))
        if path is None:
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        old = data.get(RENAMED_FROM) if isinstance(data, dict) else None
        return [n for n in old if isinstance(n, str)] if isinstance(old, list) else []

    def rename(self, old: str, new: str, on_written: Optional[Callable[[], None]] = None) -> None:
        """Give a preset another name: the preset is written under `new` whole (settings this LBD
        can't use included), then `old` is removed. The preset remembers its old names
        ([`renamed_from`][lbd.plot.PresetStore.renamed_from]).

        `on_written` is called after the new file is written and before the old one is removed
        (LBD Viewer moves its default style there). Built-in presets can't be renamed.

        Raises
        ------
        KeyError
            No preset named `old`.
        StyleError
            Invalid name, `old` is built in, or a preset named `new` exists (ignoring case).
        """
        check_name(old)
        check_name(new)
        if old in _given():
            raise StyleError(f"'{old}' is built in and can't be renamed; duplicate it instead")
        with self._lock:
            path = self._existing(old)
            if path is None:
                raise KeyError(f"no style preset named {old!r}")
            existing = self._canonical(new)
            if existing is not None and existing.lower() != old.lower():
                raise StyleError(f"a style named {existing!r} already exists")
            if new in _given():
                raise StyleError(f"{new!r} is a built-in preset's name")
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                raise StyleError(f"can't read the preset file {path}: {e}") from None
            if not isinstance(data, dict):
                raise StyleError(f"preset file {path} must contain a JSON object")
            names = [n for n in self.renamed_from(old) + [old] if n != new]
            data["name"] = new
            data[RENAMED_FROM] = list(dict.fromkeys(names))
            if old.lower() == new.lower():           # only the case: one file, renamed
                self._write(old, data)
                _durable.replace(path, self._path(new))
                self._seen = None
                if on_written:
                    on_written()
                return
            self._write(new, data)
            if on_written:
                on_written()
            path.unlink()
            self._seen = None

    def _write(self, name: str, stored: Dict[str, Any]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self._path(name).with_name(f"{name}{STYLE_SUFFIX}.tmp-{os.getpid()}-{threading.get_ident()}")
        tmp.write_text(json.dumps(stored, indent=2, ensure_ascii=False), encoding="utf-8")
        _durable.replace(tmp, self._path(name))
        self._seen = None

    def version(self, name: str) -> Optional[str]:
        """A text that changes whenever the preset's file changes (None: not stored, e.g. an
        unchanged built-in). LBD Viewer sends it back when saving, so a save made from an outdated
        copy (another tab saved meanwhile) is noticed (plan 20.21, bug 3)."""
        path = self._existing(check_name(name))
        if path is None:
            return None
        try:
            st = path.stat()
        except OSError:
            return None
        return f"{st.st_mtime_ns}-{st.st_size}"

    def kept(self, name: str) -> Dict[str, Any]:
        """What the stored preset holds that this version of LBD can't use: settings it doesn't
        know, values of known settings it can't take, `rcparams` entries this computer's
        matplotlib doesn't have (a newer LBD or matplotlib, maybe on another computer, wrote them).

        They are left out of the preset's `style` (with a warning), and kept unchanged by `save`;
        LBD Viewer shows them read-only and puts them into an export. `{}` when there are none, or
        for a preset that isn't stored.
        """
        check_name(name)
        path = self._existing(name)
        if path is None or _older_file(path):     # an older preset is not read: nothing of it is kept
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        data.pop("name", None)
        data.pop("lbd_style", None)
        data.pop(RENAMED_FROM, None)
        try:
            return split_unusable(data)[1]
        except StyleError:
            return {}                              # values that don't fit together: the style itself says so

    def delete(self, name: str) -> None:
        """Delete a user preset, or reset a changed built-in preset to its original settings.

        Raises
        ------
        StyleError
            Invalid name, or an unchanged built-in preset (nothing to delete).
        KeyError
            No preset with that name.
        """
        check_name(name)
        path = self._existing(name)
        if path is None:
            if name in _given():
                raise StyleError(f"'{name}' is built in and unchanged; there is nothing to delete")
            raise KeyError(f"no style preset named {name!r}")
        with self._lock:
            path.unlink()
            self._seen = None

    def import_file(self, name: str, data: Mapping[str, Any], overwrite: bool = False) -> Dict[str, Any]:
        """Add a style (e.g. the content of a `.lbd.json` file) as a preset.

        Like [`save`][lbd.plot.PresetStore.save], but refuses to replace an existing preset
        unless `overwrite=True`, and the replaced preset is replaced whole. This is the viewer's
        *Import…* button. A style file from a newer LBD imports: what this version can't use is
        kept in the preset unchanged (see [`kept`][lbd.plot.PresetStore.kept]), with a warning.

        Raises
        ------
        OlderStyleError
            The style was made by an older LBD (no `lbd_style` 4): it is not read.
        StyleError
            A preset with that name exists (ignoring case) and `overwrite` is false, or the
            settings are invalid.

        Warns
        -----
        StyleWarning
            Settings this version doesn't know or can't use (kept in the preset).

        Examples
        --------
        >>> import json
        >>> lp.PresetStore().import_file("paper2", json.load(open("figs/thesis.lbd.json")))
        """
        check_name(name)
        if not isinstance(overwrite, bool):
            raise TypeError("overwrite must be True or False")
        if not isinstance(data, Mapping):
            raise StyleError(f"a style must be a dict (JSON object), not {type(data).__name__}")
        if is_older(data):
            raise OlderStyleError(older_style_text(data.get("lbd_style"), "the imported style"))
        with self._lock:
            existing = self._canonical(name)
            if existing is not None and not overwrite:
                raise StyleError(f"a style named {existing!r} already exists")
            name = existing or name
            partial = {k: v for k, v in data.items() if k not in ("name", RENAMED_FROM)}
            full = from_dict(partial, unknown="warn", where="the imported style")
            stored = {"lbd_style": STYLE_VERSION, "name": name, **full.diff()}
            kept = split_unusable(partial)[1]
            if kept:
                stored = deep_merge(kept, stored)
            self._write(name, stored)
        return stored

    # -- resolution

    def resolve(self, name: str, file_style: Optional[Mapping[str, Any]] = None,
                override: Optional[Mapping[str, Any]] = None) -> Style:
        """The complete style of a preset with a file's own changes on top, as LBD Viewer puts
        it together for a file that carries no saved style.

        The layers, each overriding the one before:

        ```
        built-in defaults  <-  preset `name`  <-  file_style  <-  override
        ```

        A file saved with a style whole (`d.style_base`, written by Save view, `d.set_style` or
        `lp.restyle`) is drawn by the viewer and by `lp.plot` from that saved style instead of
        the preset of that name here, with `d.style` on top: so it looks the same on every
        computer. `resolve` doesn't read `style_base`; for such a file use `lp.plot(d)`, or
        build the style from `d.style_base` (`lp.style_differences(d)` lists how it differs
        from the preset here).

        **When to use it:** to put a preset and a file's own changes together in Python, e.g.
        for a figure of your own that matches a file without a saved style, or to see what a
        file would look like with this computer's preset. For a plain preset use
        `lp.load_style(name)`; for plotting a file `lp.plot(path)` does the right thing for you.

        Parameters
        ----------
        name : str
            The preset to start from: e.g. the file's `style_name` (for a file without a saved
            style, the viewer uses that preset if it exists here, else the default preset).
        file_style : dict, optional
            Style changes saved in an `.lbd` file (`d.style`). Settings this version doesn't
            know are ignored with a warning, because the file may come from a newer LBD; changes
            made by an older LBD (no `lbd_style` 4) are not read, with a warning.
        override : dict, optional
            Further changes on top (in the viewer: unsaved edits). Unknown settings are errors.

        Returns
        -------
        Style
            The complete style; its `name` is `name`.

        Raises
        ------
        StyleError
            Unknown or invalid preset name, unknown settings in `override`, or invalid values.

        Warns
        -----
        StyleWarning
            Unknown settings in `file_style` (ignored).

        Examples
        --------
        >>> d = lbd.load("sweep.lbd")            # a file without a saved style (no d.style_base)
        >>> store = lp.PresetStore()
        >>> s = store.resolve(d.style_name or "default", file_style=d.style)
        >>> with lp.use(s):                      # your own figure, with the file's look
        ...     fig, ax = plt.subplots()
        """
        try:
            preset = self.preset(name)
        except KeyError:
            raise StyleError(f"no style preset named {name!r}; available: {', '.join(self.names())}") from None
        base = from_dict(preset, unknown="warn", where=f"preset {name!r}").model_dump(mode="json")
        if file_style is not None and is_older(file_style):
            _warn(older_style_text(file_style.get("lbd_style"), "the file's own style changes") + "; drawn without them",
                  StyleWarning, cause=YOUR_FILE, rule="1.5")
        elif file_style is not None:
            base = from_dict(file_style, base=base, unknown="warn", where="the file's own style").model_dump(mode="json")
        s = from_dict(override, base=base)
        s.name = name
        return s


def default_preset_name(config: Optional[Path] = None) -> str:
    """The default preset chosen on the viewer's Styles page (`"default"` if none was chosen).

    Warns (StyleWarning) when the settings file is broken or names a preset that no longer
    exists; `"default"` is used then.
    """
    folder = config or config_dir()
    path = folder / "settings.json"
    if not path.is_file():
        return "default"
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        _warn(f"can't read {path} ({e}); using the 'default' style", StyleWarning, cause=THE_COMPUTER)
        return "default"
    if not isinstance(settings, dict):
        _warn(f"{path} is not a JSON object; using the 'default' style", StyleWarning, cause=THE_COMPUTER)
        return "default"
    name = settings.get("default_style") or "default"
    if not isinstance(name, str):
        _warn(f"{path}: default_style must be text; using the 'default' style", StyleWarning, cause=THE_COMPUTER)
        return "default"
    store = PresetStore(folder / "styles")
    if name not in store.names():
        if name in store.older_names():
            _warn(f"the default style {name!r} (chosen on the Styles page) was made by an older LBD and is not read; "
                  "using 'default'. Make it again on the Styles page", StyleWarning, cause=THE_COMPUTER)
        else:
            _warn(f"the default style {name!r} (chosen on the Styles page) no longer exists; using 'default'",
                  StyleWarning, cause=THE_COMPUTER)
        return "default"
    return name


def _file_version(path: Path) -> Any:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data.get("lbd_style") if isinstance(data, dict) else None


def _older_file(path: Path) -> bool:
    """Whether a preset file was made by an older LBD (style version 3 or before). A file that
    can't be read isn't older: reading it says what is wrong."""
    return bool(_read_older(path))


def _read_older(path: Path) -> Optional[bool]:
    """`_older_file`, or None when the file can't be opened now (another program holds it)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        return None
    except ValueError:
        return False
    return isinstance(data, dict) and is_older(data)
