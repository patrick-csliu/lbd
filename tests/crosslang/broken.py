"""Broken files (L2): valid LBD files broken one way at a time, and what every language's reader
must do with each. The spec is the contract; this table is what it means for broken files, so
that every language reads, warns or refuses alike and none returns wrong data without a word.

    python tests/crosslang/broken.py OUTDIR

writes OUTDIR/<case>.lbd for every case (and OUTDIR/<case>.lbd.writing for the files being
written) and OUTDIR/cases.json:

    {"<file name>": {"expect": ..., "words": [...], "save": ..., "recover": ..., "instead": {...},
                     "why": "..."}}

- `expect`, what reading the file (`load`) must do:
  - "read": read it, with no warning;
  - "warn": read it, with a warning that names every one of `words`;
  - "refuse": an error whose message names every one of `words`;
  - "read-or-warn": the spec leaves it open: read it, a warning is allowed.
  Words are compared ignoring upper and lower case.
- `save` (only where the spec says what a save does): a load, then a save to another file:
  - "refuse": the save is refused, naming `save_words`, and everything is kept in a rescue file;
  - "keep-created": the saved file's `created` is the same text as the broken file's.
- `recover` (files being written): `recover` must make a complete `.lbd` holding `recover_values`
  (value name → its data, row-major, as in the file).
- `repair_values` (a finished file with HDF5's mark): `recover` of the file repairs it in place;
  it then holds these values.
- `instead` (rare): a language whose HDF5 can't do better may do this instead, e.g. an HDF5
  library too old for the file's object format.

Every language's tests run this table: Python in languages/python/tests/test_broken.py; MATLAB and
Julia from their own tests, after `python tests/crosslang/broken.py <scratch folder>`.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import struct
import sys
import uuid
from pathlib import Path
from typing import Callable, Dict, List, Optional

import h5py
import numpy as np

VSTR = h5py.string_dtype("utf-8")


# ---- the valid file every case starts from ------------------------------------------------


BASE_ID = "0199dc2a-4b7e-7f30-8a41-5c6d7e8f9a0b"   # valid.lbd's id; every other file has its own


def case_id(name: str) -> str:
    """A UUID version 7 of its own for the file of case `name`, the same every time: the base id's
    time with bits from the name. Each broken file is its own measurement, never a copy of another
    (a Library would show files that share an id as copies of one measurement that differ)."""
    bits = int.from_bytes(hashlib.sha256(name.encode("utf-8")).digest()[:10], "big")       # 80 bits
    millis = int(BASE_ID.replace("-", "")[:12], 16)
    rand_a, rand_b = bits >> 68, bits & ((1 << 62) - 1)
    return str(uuid.UUID(int=millis << 80 | 7 << 76 | rand_a << 64 | 0b10 << 62 | rand_b))


def base(path: Path, libver=None, file_id: str = BASE_ID) -> Path:
    """A valid LBD 2.0 file: fixed axes power (3) and freq (4), a group G (A → B), values S
    (power, freq), h (on the group's level 2) and n (int32, power), metadata and labels. `file_id`: its
    id (default BASE_ID, valid.lbd's)."""
    kw = {} if libver is None else {"libver": libver}
    with h5py.File(path, "w", **kw) as f:
        _root(f, file_id=file_id)
        ax = f.create_group("axes")
        a = ax.create_dataset("power", data=np.arange(3.0))
        a.attrs.create("unit", "dBm", dtype=VSTR)
        a.attrs.create("label", "Power", dtype=VSTR)
        b = ax.create_dataset("freq", data=np.linspace(1, 2, 4))
        b.attrs.create("unit", "Hz", dtype=VSTR)
        b.attrs.create("label", "Freq", dtype=VSTR)
        g = ax.create_group("G")
        g.attrs.create("order", "A,B", dtype=VSTR)
        for name, data in (("A", [1.0, 2.0]), ("B", [10.0, 20.0, 30.0])):
            d = g.create_dataset(name, data=np.array(data))
            d.attrs.create("unit", "", dtype=VSTR)
            d.attrs.create("label", name, dtype=VSTR)
        g.create_dataset("B._parent", data=np.array([0, 1, 1]))
        vals = f.create_group("values")
        _value(vals, "S", np.arange(12.0).reshape(3, 4), "V", "power,freq")
        _value(vals, "h", np.array([5.0, 6.0, 7.0]), "", "A,B")
        _value(vals, "n", np.array([1, 0, 1], dtype=np.int32), "", "power")
        f.create_group("meta").attrs["T"] = 12
        lab = f.create_group("labels")
        lab.attrs.create("users", '["Ana"]', dtype=VSTR)
        lab.attrs.create("tags", '["x"]', dtype=VSTR)
        lab.attrs["star"] = np.int8(1)
    return path


def _root(f, version: str = "2.0", file_id: str = BASE_ID) -> None:
    for k, v in dict(lbd_format="LBD", lbd_version=version, title="t", description="",
                     created="2026-10-13T16:09:00+08:00", writer="broken.py", id=file_id).items():
        f.attrs.create(k, v, dtype=VSTR)


def _value(group, name, data, unit, axes):
    ds = group.create_dataset(name, data=data)
    for k, v in dict(unit=unit, label=name, axes=axes).items():
        ds.attrs.create(k, v, dtype=VSTR)
    return ds


def _attr(f, key: str, value, obj: str = "/") -> None:
    """Set (or with None, remove) an attribute; text as variable-length UTF-8."""
    o = f[obj]
    if key in o.attrs:
        del o.attrs[key]
    if value is not None:
        if isinstance(value, str):
            o.attrs.create(key, value, dtype=VSTR)
        else:
            o.attrs.create(key, value)


def _replace(f, path: str, data, keep_attrs: bool = True):
    old = dict(f[path].attrs)
    del f[path]
    ds = f.create_dataset(path, data=data)
    if keep_attrs:
        for k, v in old.items():
            ds.attrs[k] = v
    return ds


def _texts(items: List[str]):
    return np.array(items, dtype=object).astype(VSTR)


def _plot_spec_bad_json(f) -> None:
    f.require_group("plot")
    _attr(f, "spec", "{kind", "/plot")


def _point_elements_bad_json(f) -> None:
    _attr(f, "lbd_version", "3.0")
    _replace(f, "values/S", np.zeros((3, 4)))
    _attr(f, "axes", "power", "/values/S")
    _attr(f, "point_shape", np.array([4]), "/values/S")
    _attr(f, "point_elements", "[[x", "/values/S")


# ---- the cases ------------------------------------------------------------------------------


class Case:
    def __init__(self, change: Callable, expect: str, words: List[str] = (), why: str = "",
                 save: Optional[str] = None, save_words: List[str] = (), instead: Optional[Dict] = None):
        self.change, self.expect, self.words, self.why = change, expect, list(words), why
        self.save, self.save_words, self.instead = save, list(save_words), instead or {}


CASES: Dict[str, Case] = {
    # the header
    "no_format": Case(lambda f: _attr(f, "lbd_format", None), "refuse", ["lbd_format"]),
    "wrong_format": Case(lambda f: _attr(f, "lbd_format", "XYZ"), "refuse", ["LBD"]),
    "future_major": Case(lambda f: _attr(f, "lbd_version", "4.0"), "refuse", ["4.0", "update"]),
    "newer_minor_3_1": Case(lambda f: _attr(f, "lbd_version", "3.1"), "warn", ["3.1"]),
    "newer_minor_2_3": Case(lambda f: _attr(f, "lbd_version", "2.3"), "warn", ["2.3"]),
    "group_in_1x": Case(lambda f: _attr(f, "lbd_version", "1.2"), "read-or-warn", [],
                        "a 1.2 file can't have a group; readers that know groups may read it"),
    "bad_version_text": Case(lambda f: _attr(f, "lbd_version", "two"), "refuse", ["lbd_version"]),
    "id_not_uuid": Case(lambda f: _attr(f, "id", "hello"), "warn", ["id"]),
    "created_not_iso": Case(lambda f: _attr(f, "created", "yesterday"), "warn", ["created"],
                            "spec §1.1: a created read from a file is written unchanged (plan 23, decision 4)",
                            save="keep-created"),
    # the required groups
    "no_values_group": Case(lambda f: f.__delitem__("values"), "refuse", ["values"], "F-105"),
    "no_axes_group": Case(lambda f: (f.__delitem__("values"), f.create_group("values"), f.__delitem__("axes")),
                          "refuse", ["axes"]),
    "no_meta_group": Case(lambda f: f.__delitem__("meta"), "warn", ["meta"]),
    # axes
    "axis_2d": Case(lambda f: _replace(f, "axes/power", np.zeros((3, 1))), "refuse", ["power"], "F-105"),
    "axis_strings": Case(lambda f: _replace(f, "axes/power", _texts(["a", "b", "c"])), "refuse", ["power"], "F-105"),
    "axis_complex": Case(lambda f: _replace(f, "axes/power", np.arange(3) + 1j), "refuse", ["power"], "F-105"),
    "axis_nan": Case(lambda f: _replace(f, "axes/power", np.array([0.0, np.nan, 2.0])), "warn", ["power"],
                     "spec §1.2: a fixed axis must be finite; read with a warning, never saved (plan 23, decision 4)",
                     save="refuse", save_words=["power"]),
    "elements_count": Case(lambda f: _attr(f, "elements", _texts(["a", "b"]), "/axes/power"), "warn", ["elements"]),
    # values
    "axis_missing": Case(lambda f: _attr(f, "axes", "power,nope", "/values/S"), "refuse", ["nope"]),
    "shape_mismatch": Case(lambda f: _replace(f, "values/S", np.zeros((3, 5))), "refuse", ["S"]),
    "too_many_dims": Case(lambda f: _replace(f, "values/S", np.zeros((3, 4, 2))), "refuse", ["S"]),
    "string_value": Case(lambda f: _replace(f, "values/S", np.array([["a"] * 4] * 3, dtype=object).astype(VSTR)),
                         "refuse", ["S"]),
    "no_unit_on_value": Case(lambda f: _attr(f, "unit", None, "/values/S"), "read-or-warn", [],
                             "unit is a must; a reader may read it as no unit"),
    "no_axes_attr": Case(lambda f: _attr(f, "axes", None, "/values/S"), "refuse", ["S", "axes"]),
    "bool_flag_on_float": Case(lambda f: _attr(f, "lbd_bool", np.int64(1), "/values/S"), "refuse", ["S"],
                               "F-105: reading 0, 1, 2 … as false, true, true … is wrong data"),
    "complex_wrong_members": Case(lambda f: _replace(f, "values/S", np.zeros((3, 4), dtype=[("a", "<f8"), ("b", "<f8")])),
                                  "refuse", ["S"]),
    "complex_swapped_members": Case(lambda f: _replace(f, "values/S", np.zeros((3, 4), dtype=[("i", "<f8"), ("r", "<f8")])),
                                    "refuse", ["S"], "spec §3: members r, i in that order"),
    "categories_ints": Case(lambda f: _attr(f, "categories", np.array([1, 2]), "/values/n"), "warn", ["categories"]),
    "categories_value_out": Case(lambda f: _attr(f, "categories", _texts(["a"]), "/values/n"), "read-or-warn", [],
                                 "spec §1.3: the warning may come when the numbers are shown"),
    "point_shape_mismatch": Case(lambda f: _attr(f, "point_shape", np.array([5]), "/values/S"), "refuse", ["point_shape"]),
    "point_elements_bad_json": Case(_point_elements_bad_json, "warn", ["point_elements"]),
    "value_named_like_axis": Case(lambda f: f.move("values/n", "values/power"), "refuse", ["power"]),
    "bad_value_name": Case(lambda f: f.move("values/n", "values/n m"), "refuse", ["n m"]),
    "unicode_value_name": Case(lambda f: f.move("values/n", "values/ñ"), "refuse", ["ñ"]),
    "zero_d_with_axes": Case(lambda f: _replace(f, "values/n", np.int32(3)), "refuse", ["n"]),
    "value_is_group": Case(lambda f: (f.__delitem__("values/n"), f["values"].create_group("n")), "refuse", ["n"]),
    # axis groups
    "group_no_order": Case(lambda f: _attr(f, "order", None, "/axes/G"), "refuse", ["order"]),
    "group_order_missing_axis": Case(lambda f: _attr(f, "order", "A,B,C", "/axes/G"), "refuse", ["C"]),
    "parent_out_of_range": Case(lambda f: _replace(f, "axes/G/B._parent", np.array([0, 1, 5]), False), "refuse", ["_parent"]),
    "parent_negative": Case(lambda f: _replace(f, "axes/G/B._parent", np.array([0, -1, 1]), False), "refuse", ["_parent"]),
    "parent_length": Case(lambda f: _replace(f, "axes/G/B._parent", np.array([0, 1]), False), "refuse", ["_parent"]),
    "parent_float": Case(lambda f: _replace(f, "axes/G/B._parent", np.array([0.0, 1.0, 1.0]), False), "refuse", ["_parent"],
                         "spec §1.8: _parent is 1-D integer"),
    "group_axis_nan": Case(lambda f: _replace(f, "axes/G/B", np.array([10.0, np.nan, 30.0])), "refuse", ["B"]),
    "group_duplicate_points": Case(lambda f: _replace(f, "axes/G/B", np.array([10.0, 20.0, 20.0])), "warn", ["B"]),
    "inner_axis_alone": Case(lambda f: _attr(f, "axes", "B", "/values/h"), "refuse", ["B"]),
    # masks, labels, saved view, metadata
    "mask_wrong_shape": Case(lambda f: f.create_group("measured").create_dataset("n", data=np.ones(5, np.uint8)),
                             "warn", ["n", "measured"], "F-105: a mask of another shape is ignored, with a warning"),
    "mask_on_float": Case(lambda f: f.create_group("measured").create_dataset("S", data=np.zeros((3, 4), np.uint8)),
                          "read-or-warn", [], "spec §1.7: floats use NaN; a reader may ignore the mask"),
    "labels_users_not_json": Case(lambda f: _attr(f, "users", "Ana, Bo", "/labels"), "warn", ["users"]),
    "labels_star_text": Case(lambda f: _attr(f, "star", "yes", "/labels"), "warn", ["star"]),
    "plot_spec_bad_json": Case(_plot_spec_bad_json, "warn", ["spec"]),
    "meta_null_attr": Case(lambda f: f["meta"].attrs.create("empty", h5py.Empty("f8")), "warn", ["empty"],
                           "an HDF5 attribute without a value: skipped with a warning"),
    "meta_dataset": Case(lambda f: f["meta"].create_dataset("arr", data=np.arange(3)), "warn", ["arr"]),
}

# The HDF5 object format (spec §1, F-112): a finished file uses at most HDF5 1.10's. A file in the
# newest format is still a file a reader should read when its HDF5 can; one whose HDF5 is older
# (MATLAB's) says so.
NEWEST_FORMAT = Case(None, "read", [], "F-112: written with HDF5's newest object format",
                     instead={"matlab": {"expect": "refuse", "words": ["newer HDF5", "save it again"]}})

# Damaged files (F-110): what happened, in words, never raw HDF5 text.
DAMAGED = {
    "truncated_half": (lambda raw: raw[: len(raw) // 2], ["damaged"]),
    "truncated_end": (lambda raw: raw[:-200], ["damaged"]),
    "zeroed_middle": (lambda raw: raw[:2000] + b"\0" * 2000 + raw[4000:], ["damaged"]),
    "empty_file": (lambda raw: b"", ["not an LBD file"]),
    "text_file": (lambda raw: b"time,value\n1,2\n", ["not an LBD file"]),
}

# Files being written (spec §7, F-100): a measurement stopped while its writer finished it, so
# HDF5's superblock still says "open for writing". Reading says what happened and how to repair
# it; `recover` repairs it (clears the flags, as `h5clear -s`) and keeps every value.
STUCK_WRITING = {"expect": "refuse", "words": ["finished", "recover"],
                 "recover_values": {"S": np.arange(12.0).reshape(3, 4).tolist(), "n": [1, 0, 1]}}

# A finished file with the same mark (spec §7.1, plan 24 decision 5): a program stopped while it
# changed the file in place (a label, the saved view). Reading says so and names the repair
# (tests/crosslang/README.md, "File safety"); `recover` repairs it in place and keeps every value
# (`repair_values`: `recover` of the file itself, then a load of it). Every language does this.
MARKED_FINISHED = {"expect": "refuse", "words": ["was being changed when its program stopped", "recover"],
                   "repair_values": STUCK_WRITING["recover_values"]}


# ---- HDF5 superblock flags (what h5clear -s clears) -----------------------------------------


def _rot(x: int, k: int) -> int:
    return ((x << k) | (x >> (32 - k))) & 0xFFFFFFFF


def lookup3(data: bytes, initval: int = 0) -> int:
    """Bob Jenkins' hashlittle (lookup3.c), HDF5's metadata checksum."""
    length = len(data)
    a = b = c = (0xDEADBEEF + length + initval) & 0xFFFFFFFF
    i = 0
    M = 0xFFFFFFFF

    def word(j: int) -> int:
        return data[j] | (data[j + 1] << 8) | (data[j + 2] << 16) | (data[j + 3] << 24)

    while length > 12:
        a, b, c = (a + word(i)) & M, (b + word(i + 4)) & M, (c + word(i + 8)) & M
        a = (a - c) & M; a ^= _rot(c, 4); c = (c + b) & M
        b = (b - a) & M; b ^= _rot(a, 6); a = (a + c) & M
        c = (c - b) & M; c ^= _rot(b, 8); b = (b + a) & M
        a = (a - c) & M; a ^= _rot(c, 16); c = (c + b) & M
        b = (b - a) & M; b ^= _rot(a, 19); a = (a + c) & M
        c = (c - b) & M; c ^= _rot(b, 4); b = (b + a) & M
        length -= 12
        i += 12
    if length == 0:
        return c
    tail = data[i:] + b"\0" * 12
    a = (a + (tail[0] | tail[1] << 8 | tail[2] << 16 | tail[3] << 24)) & M
    if length > 4:
        b = (b + (tail[4] | tail[5] << 8 | tail[6] << 16 | tail[7] << 24)) & M
    if length > 8:
        c = (c + (tail[8] | tail[9] << 8 | tail[10] << 16 | tail[11] << 24)) & M
    c ^= b; c = (c - _rot(b, 14)) & M
    a ^= c; a = (a - _rot(c, 11)) & M
    b ^= a; b = (b - _rot(a, 25)) & M
    c ^= b; c = (c - _rot(b, 16)) & M
    a ^= c; a = (a - _rot(c, 4)) & M
    b ^= a; b = (b - _rot(a, 14)) & M
    c ^= b; c = (c - _rot(b, 24)) & M
    return c


def set_superblock_flags(path: Path, flags: int) -> int:
    """Set the file-consistency flags of an HDF5 file's superblock (version 2 or 3), fixing its
    checksum; returns the flags it had. 0x01: open for writing, 0x04: open for SWMR writing."""
    with open(path, "r+b") as fh:
        head = fh.read(64)
        if head[:8] != b"\x89HDF\r\n\x1a\n" or head[8] not in (2, 3):
            raise ValueError(f"{path}: not an HDF5 file with a version 2 or 3 superblock at offset 0")
        n = 12 + 4 * head[9]                  # signature … flags, 4 addresses of `size of offsets` bytes
        body = bytearray(head[:n])
        if lookup3(bytes(body)) != struct.unpack("<I", head[n:n + 4])[0]:
            raise ValueError(f"{path}: the superblock's checksum doesn't match")
        old = body[11]
        body[11] = flags
        fh.seek(0)
        fh.write(bytes(body) + struct.pack("<I", lookup3(bytes(body))))
    return old


def stuck_writing(path: Path) -> Path:
    """`path` (`name.lbd.writing`): a measurement killed while its writer finished it. A file
    in HDF5 1.10's format (as every Writer makes) whose superblock says "open for writing"."""
    return _marked(path, case_id("stuck_writing"))


def marked_finished(path: Path) -> Path:
    """`path` (`name.lbd`): a finished file (as a Writer makes it, HDF5 1.10's format) whose
    program was killed while it changed the file in place: its superblock says "open for
    writing" (MARKED_FINISHED)."""
    return _marked(path, case_id("marked_finished"))


def _marked(path: Path, file_id: str) -> Path:
    with h5py.File(path, "w", libver=("v110", "v110")) as f:
        _root(f, "1.2", file_id)
        ax = f.create_group("axes")
        for name, data, unit in (("power", np.arange(3.0), "dBm"), ("freq", np.linspace(1, 2, 4), "Hz")):
            a = ax.create_dataset(name, data=data)
            a.attrs.create("unit", unit, dtype=VSTR)
            a.attrs.create("label", name, dtype=VSTR)
        vals = f.create_group("values")
        _value(vals, "S", np.arange(12.0).reshape(3, 4), "V", "power,freq")
        _value(vals, "n", np.array([1, 0, 1], dtype=np.int32), "", "power")
        f.create_group("meta").attrs["T"] = 12
    set_superblock_flags(path, 0x01)
    return path


# ---- making the files, and judging what a reader did -----------------------------------------


def make_all(out: Path) -> Dict[str, dict]:
    """Every case's file in `out`; returns the table written to `out/cases.json`. Each file has an
    id of its own (case_id), except the damaged ones, cut from valid.lbd's bytes."""
    out.mkdir(parents=True, exist_ok=True)
    valid = base(out / "valid.lbd")
    table: Dict[str, dict] = {"valid.lbd": {"expect": "read", "words": []}}
    for name, case in CASES.items():
        p = out / f"{name}.lbd"
        shutil.copyfile(valid, p)
        with h5py.File(p, "r+") as f:
            _attr(f, "id", case_id(name))         # its own measurement; a case about the id changes it next
            case.change(f)
        table[p.name] = _entry(case)
    base(out / "newest_format.lbd", libver="latest", file_id=case_id("newest_format"))
    table["newest_format.lbd"] = _entry(NEWEST_FORMAT)
    raw = valid.read_bytes()
    for name, (cut, words) in DAMAGED.items():
        p = out / f"damaged_{name}.lbd"
        p.write_bytes(cut(raw))
        table[p.name] = {"expect": "refuse", "words": words, "why": "F-110"}
    p = stuck_writing(out / "stuck.lbd.writing")
    table[p.name] = {**STUCK_WRITING, "why": "F-100"}
    p = marked_finished(out / "marked.lbd")
    table[p.name] = {**MARKED_FINISHED, "why": "plan 24, decision 5"}
    (out / "cases.json").write_text(json.dumps(table, indent=1, ensure_ascii=False), encoding="utf-8")
    return table


def _entry(case: Case) -> dict:
    e = {"expect": case.expect, "words": case.words}
    if case.why:
        e["why"] = case.why
    if case.save:
        e["save"] = case.save
        e["save_words"] = case.save_words
    if case.instead:
        e["instead"] = case.instead
    return e


def judge(file: str, entry: dict, error: Optional[str], warnings: List[str],
          language: str = "python") -> Optional[str]:
    """What is wrong with a reader's outcome (None: right). `file`: the case's file name (taken
    out of the messages, so that it never counts as naming a word); `error`: the message the
    reader raised (None if it read the file); `warnings`: the messages it warned.

    A language listed in the case's `instead` *may* do that instead: either outcome is right (a
    MATLAB whose HDF5 reads the newest format reads the file; an older one refuses it, saying so)."""
    if language in entry.get("instead", {}):
        plain = {k: v for k, v in entry.items() if k != "instead"}
        first = judge(file, plain, error, warnings, language)
        return None if first is None else judge(file, {**plain, **entry["instead"][language]}, error, warnings, language)
    expect, words = entry["expect"], entry["words"]
    stem = file.split(".")[0]

    def missing(text: str) -> List[str]:
        text = text.replace(file, "<file>").replace(stem, "<file>").lower()
        return [w for w in words if w.lower() not in text]

    if expect == "refuse":
        if error is None:
            return "read it; it must be refused" + (f" naming {words}" if words else "")
        lost = missing(error)
        return f"refused, but the message doesn't name {lost}: {error}" if lost else None
    if error is not None:
        return f"refused it ({error}); it must be read"
    if expect == "read":
        return f"warned {warnings}; it must read without a warning" if warnings else None
    if expect == "warn":
        if not warnings:
            return f"read without a warning; it must warn naming {words}"
        lost = missing(" ".join(warnings))
        return f"warned without naming {lost}: {warnings}" if lost else None
    return None                                  # read-or-warn


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(len(make_all(Path(sys.argv[1]))), "files")
