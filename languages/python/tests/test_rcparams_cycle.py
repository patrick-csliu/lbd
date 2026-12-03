"""The property cycle as a table of entries (plan 29, item 5): any way of writing
`axes.prop_cycle` that matplotlib takes is read by matplotlib itself into a list of entries
(`cycle_table`), and a table is written back in one plain form (`cycle_text`), checked and read
back equal."""

import pytest

from lbd.plot.rcparams import CYCLE_MOST, cycle_properties, cycle_table, cycle_text
from lbd.plot.style import BUILTIN_RCPARAMS

CREAM = ("cycler('color', ['#D4A373', '#000000', '#000000', '#7F7F7F', '#D4A373', '#7F7F7F']) + "
         "cycler('linestyle', ['-', '-', ':', '--', '--', ':'])")

# every way of writing a cycle (plan 29 item 5's list), and the entries matplotlib makes of it
WAYS = [
    ("cycler('color', ['r', 'g'])", ["color"], [{"color": "r"}, {"color": "g"}]),
    ("cycler(color=['r', 'g'])", ["color"], [{"color": "r"}, {"color": "g"}]),
    ("cycler(color=['r', 'g'], linestyle=['-', ':'])", ["color", "linestyle"],
     [{"color": "r", "linestyle": "-"}, {"color": "g", "linestyle": ":"}]),
    ("cycler('color', 'rgb')", ["color"], [{"color": "r"}, {"color": "g"}, {"color": "b"}]),
    ("cycler('color', ['r', 'g']) + cycler('linestyle', ['-', ':'])", ["color", "linestyle"],
     [{"color": "r", "linestyle": "-"}, {"color": "g", "linestyle": ":"}]),
    ("cycler('color', ['r', 'g']) * cycler('linewidth', [1, 2])", ["color", "linewidth"],
     [{"color": "r", "linewidth": 1}, {"color": "r", "linewidth": 2}, {"color": "g", "linewidth": 1},
      {"color": "g", "linewidth": 2}]),
    ("2 * cycler('color', ['r', 'g'])", ["color"], [{"color": "r"}, {"color": "g"}] * 2),
    ("cycler('color', ['r', 'g']) * 2", ["color"], [{"color": "r"}, {"color": "g"}] * 2),
    ("cycler('color', ['r', 'g', 'b', 'k'])[::2]", ["color"], [{"color": "r"}, {"color": "b"}]),
    ("cycler('color', ['r', 'g', 'b'])[1:]", ["color"], [{"color": "g"}, {"color": "b"}]),
    ("concat(cycler('color', ['r']), cycler('color', ['g', 'b']))", ["color"],
     [{"color": "r"}, {"color": "g"}, {"color": "b"}]),
    ("(cycler('color', ['r', 'g']) + cycler('ls', ['-', ':'])) * cycler(lw=[1, 2])",
     ["color", "linestyle", "linewidth"],
     [{"color": "r", "linestyle": "-", "linewidth": 1}, {"color": "r", "linestyle": "-", "linewidth": 2},
      {"color": "g", "linestyle": ":", "linewidth": 1}, {"color": "g", "linestyle": ":", "linewidth": 2}]),
    ("cycler('color', ['r']) + cycler('linestyle', [(0, (1, 1))])", ["color", "linestyle"],
     [{"color": "r", "linestyle": [0, [1, 1]]}]),
    (CREAM, ["color", "linestyle"],
     [{"color": c, "linestyle": s} for c, s in zip(["#D4A373", "#000000", "#000000", "#7F7F7F", "#D4A373", "#7F7F7F"],
                                                   ["-", "-", ":", "--", "--", ":"])]),
]

# each of the 17 properties, with two values matplotlib takes
PROPERTIES = {
    "color": ["#D4A373", "k"], "facecolor": ["r", "none"], "edgecolor": ["k", [1, 0, 0]],
    "markerfacecolor": ["r", "b"], "markeredgecolor": ["r", "b"], "linestyle": ["-", [0, [1, 1]]],
    "linewidth": [1, 2.5], "dashes": [[1, 2], [3, 1]], "capstyle": ["butt", "round"],
    "joinstyle": ["miter", "bevel"], "marker": ["o", "s"], "markersize": [3, 4], "markeredgewidth": [0.5, 1],
    "fillstyle": ["full", "none"], "markevery": [None, 2], "alpha": [0.5, 1], "hatch": ["/", "xx"],
}
SHORT = {"c": "color", "fc": "facecolor", "ec": "edgecolor", "mfc": "markerfacecolor", "mec": "markeredgecolor",
         "ls": "linestyle", "lw": "linewidth", "ms": "markersize", "mew": "markeredgewidth"}


def _python(v):
    return tuple(_python(x) for x in v) if isinstance(v, list) else v


@pytest.mark.parametrize("text, props, entries", WAYS)
def test_every_way_of_writing_a_cycle_reads_as_its_entries(text, props, entries):
    table = cycle_table(text)
    assert table == {"props": props, "entries": entries, "problem": None}


@pytest.mark.parametrize("text, props, entries", WAYS)
def test_read_write_read_gives_the_same_entries(text, props, entries):
    written = cycle_text(props, entries)
    assert written["problem"] is None
    assert cycle_table(written["text"])["entries"] == entries
    assert " * " not in written["text"] and "concat" not in written["text"]       # the plain form


@pytest.mark.parametrize("prop", sorted(PROPERTIES))
def test_each_property_is_read_and_written(prop):
    values = PROPERTIES[prop]
    table = cycle_table(f"cycler({prop!r}, [{', '.join(repr(_python(v)) for v in values)}])")
    assert table["problem"] is None and table["props"] == [prop]
    written = cycle_text([prop], table["entries"])
    assert written["problem"] is None
    assert cycle_table(written["text"]) == table


@pytest.mark.parametrize("short", sorted(SHORT))
def test_a_short_name_becomes_the_long_one(short):
    value = PROPERTIES[SHORT[short]][0]
    table = cycle_table(f"cycler({short!r}, [{_python(value)!r}])")
    assert table["props"] == [SHORT[short]]
    assert cycle_text([short], [{short: value}])["text"].startswith(f"cycler({SHORT[short]!r}, ")


def test_the_built_in_cycle_is_written_back_unchanged():
    text = BUILTIN_RCPARAMS["axes.prop_cycle"]
    table = cycle_table(text)
    assert cycle_text(table["props"], table["entries"]) == {"text": text, "problem": None, "cell": None}


def test_the_cream_cycle_is_six_entries_and_a_changed_colour_keeps_the_line_styles():
    table = cycle_table(CREAM)
    assert len(table["entries"]) == 6
    table["entries"][0]["color"] = "#112233"
    text = cycle_text(table["props"], table["entries"])["text"]
    assert text == CREAM.replace("'#D4A373', '#000000'", "'#112233', '#000000'", 1)


@pytest.mark.parametrize("text, says", [
    ("cycler('colour', ['r'])", "Unknown artist propert"),
    ("cycler(color=['r'], c=['g'])", "overlapping"),
    ("cycler('color', ['k']) * 101", "1 to 100 times"),
    ("cycler('color', " + repr(["k"] * 60) + ") * cycler('lw', [1, 2])", f"at most {CYCLE_MOST}"),
    ("(cycler('color', " + repr(["k"] * 60) + ") * cycler('lw', [1, 2]))[::2]", f"at most {CYCLE_MOST}"),
    ("print(cycler('color', ['r']))", "only cycler(...) and concat(...)"),
    ("cycler('color', ['r'])[0]", "only with a slice"),
    ("cycler('color', ['r', 'g'])[::0]", "step can't be 0"),
    ("cycler('color', ['C1'])", "cycle reference"),
])
def test_a_cycle_matplotlib_or_lbd_refuses_says_why_and_has_no_entries(text, says):
    table = cycle_table(text)
    assert says in table["problem"] and table["entries"] == [] and table["props"] == []


def test_a_cell_matplotlib_refuses_is_named():
    entries = [{"color": "r", "linewidth": 1}, {"color": "nocolour", "linewidth": 1}]
    out = cycle_text(["color", "linewidth"], entries)
    assert out["text"] is None and out["cell"] == {"entry": 1, "prop": "color"}
    assert out["problem"].startswith("entry 2, color:")
    out = cycle_text(["linewidth"], [{"linewidth": 1e6}])
    assert out["cell"] == {"entry": 0, "prop": "linewidth"} and "from 0 to 50" in out["problem"]
    out = cycle_text(["alpha"], [{"alpha": 2}])
    assert out["cell"] == {"entry": 0, "prop": "alpha"} and "from 0 to 1" in out["problem"]


@pytest.mark.parametrize("props, entries, says", [
    ([], [{}], "at least one property"),
    (["color"], [], "at least one entry"),
    (["colour"], [{"colour": "r"}], "no property 'colour'"),
    (["color", "c"], [{"color": "r", "c": "g"}], "the same property"),
    (["color"], [{"color": "r"}] * (CYCLE_MOST + 1), f"at most {CYCLE_MOST}"),
    (["color", "linestyle"], [{"color": "r"}], "a value for each property"),
])
def test_a_table_that_cant_be_a_cycle_says_why(props, entries, says):
    out = cycle_text(props, entries)
    assert out["text"] is None and says in out["problem"]


def test_every_property_has_an_input_and_a_value_for_a_new_column():
    items = {p["prop"]: p for p in cycle_properties()}
    assert set(PROPERTIES) <= set(items)
    assert items["color"]["kind"] == "color" and items["linestyle"]["kind"] == "linestyle"
    assert items["linewidth"]["bounds"] == [0.0, 50.0] and items["alpha"]["bounds"] == [0.0, 1.0]
    assert items["capstyle"]["choices"] == ["butt", "round", "projecting"]
    assert items["hatch"]["kind"] == items["markevery"]["kind"] == "text"
    for prop, item in items.items():                    # a new column's value is one a cycle takes
        assert cycle_text([prop], [{prop: item["default"]}])["problem"] is None, prop
