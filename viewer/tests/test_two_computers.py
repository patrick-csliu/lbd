"""Two computers that share a folder through a sync tool (plan 39 §9): two Libraries with their own settings and folder, and the sync
done by hand as Synology Drive and others do it: a file changed on one side goes to the other; one changed on both is kept twice,
the later one under a conflict name. No label, view or measurement is lost, and both sides end up with the same labels."""

import random
import shutil
from pathlib import Path

import lbd
import numpy as np
import pytest

from lbd_viewer import labels, library_labels as ll
from lbd_viewer.library import LibraryIndex

NAMES = ("one.lbd", "two.lbd", "three.lbd")


class Computer:
    def __init__(self, tmp: Path, name: str):
        self.name, self.folder, self.bin = name, tmp / name / "Lab data", tmp / name / "bin"
        self.folder.mkdir(parents=True), self.bin.mkdir()
        self.ix = LibraryIndex(tmp / name / "db", lambda: [str(self.folder)], lambda: True)
        self.ix.trash = self.trash

    def trash(self, p):
        shutil.move(str(p), self.bin / f"{len(list(self.bin.iterdir()))} {Path(p).name}")

    def files(self):
        return {str(p.relative_to(self.folder)): p.read_bytes() for p in self.folder.rglob("*") if p.is_file()}

    def labels(self):
        return {r["name"]: (r["project"], sorted(r["tags"]), r["star"]) for r in self.ix.list(limit=100)["rows"] if r["name"] in NAMES}


class Sync:
    def __init__(self, a, b):
        self.a, self.b, self.last = a, b, {}
        self.conflicts = 0

    def run(self):
        a, b = self.a.files(), self.b.files()
        for name in sorted({*a, *b, *self.last}):
            x, y, was = a.get(name), b.get(name), self.last.get(name)
            if x == y:
                continue
            if x != was and y != was and x is not None and y is not None:      # changed on both: A's keeps the name
                self.conflicts += 1
                p = Path(name)
                other = f"{p.stem}_B_Dec-14-120000-2026_Conflict{self.conflicts}{p.suffix}"
                (self.b.folder / name).write_bytes(x)
                for c in (self.a, self.b):
                    (c.folder / other).write_bytes(y)
            else:
                new, to = (x, self.b) if x != was else (y, self.a)
                if new is None:
                    (to.folder / name).unlink(missing_ok=True)
                else:
                    (to.folder / name).write_bytes(new)
        self.last = self.a.files()


@pytest.fixture
def both(tmp_path):
    a, b = Computer(tmp_path, "A"), Computer(tmp_path, "B")
    for k, name in enumerate(NAMES):
        d = lbd.Dataset(title=name)
        d.add_axis("x", np.arange(20.0))
        d.add_value("y", np.arange(20.0) * (k + 1), axes="x")
        d.save(a.folder / name)
    sync = Sync(a, b)
    sync.run()
    a.ix.scan(), b.ix.scan()
    return a, b, sync


def settled(a, b, sync):
    for _ in range(4):
        sync.run()
        a.ix.scan(), b.ix.scan()


def test_labels_set_on_both_at_once_are_all_kept_on_both(both):
    a, b, sync = both
    ll.set_labels(a.ix, [str(a.folder / "one.lbd")], {"add_tags": ["from A"]})
    ll.set_labels(b.ix, [str(b.folder / "two.lbd")], {"add_tags": ["from B"], "star": True})
    ll.set_labels(b.ix, [str(b.folder / "one.lbd")], {"project": "B's"})
    settled(a, b, sync)
    assert a.labels() == b.labels()
    got = a.labels()
    assert got["one.lbd"][:2] == ("B's", ["from A"]) and got["two.lbd"][1:] == (["from B"], True)


@pytest.mark.parametrize("seed", range(6))
def test_random_changes_on_both_lose_nothing(both, seed):
    a, b, sync = both
    r, set_on = random.Random(seed), {}
    for step in range(12):
        c, name = r.choice([a, b]), r.choice(NAMES)
        tag = f"t{step}"
        ll.set_labels(c.ix, [str(c.folder / name)], {"add_tags": [tag]})
        set_on.setdefault(name, set()).add(tag)
        if r.random() < 0.4:
            sync.run()
            r.choice([a, b]).ix.scan()
    settled(a, b, sync)
    assert a.labels() == b.labels(), seed
    for name, tags in set_on.items():
        assert tags <= set(a.labels()[name][1]), (seed, name)
    for c in (a, b):
        for k, name in enumerate(NAMES):
            assert np.array_equal(lbd.load(c.folder / name).values["y"].data, np.arange(20.0) * (k + 1))
        assert (c.folder / labels.SIDECAR).is_file()
