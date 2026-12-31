"""The Library's search syntax (search.py, plan 22.1/22.2/22.4/22.8): every rule, every field,
GitHub's own examples translated, the mistakes with their positions, and text -> tree -> text."""

import random
from datetime import datetime, timezone

import pytest

from lbd_viewer import search
from lbd_viewer.search import And, Not, Or, Term, parse, to_text


def term(q):
    """The only term of a query (unwrapping one NOT)."""
    tree = parse(q).tree
    assert isinstance(tree, (Term, Not)), tree
    return tree


def problems(q):
    return [(p.start, p.end, p.message, p.as_text) for p in parse(q).problems]


def chips(q):
    return [p["chip"] for p in search.parts(parse(q))]


# ---- 22.1 the rules ----------------------------------------------------------------------------

def test_words_are_joined_by_and():
    tree = parse("rabi 2026").tree
    assert isinstance(tree, And) and [t.values for t in tree.items] == [["rabi"], ["2026"]]
    assert all(t.field is None and not t.quoted[0] for t in tree.items)


def test_a_quoted_phrase_with_an_escaped_quote():
    t = term('"cool down"')
    assert t.values == ["cool down"] and t.quoted == [True] and t.field is None
    assert term(r'"say \"hi\""').values == ['say "hi"']
    assert term(r'"a\\b"').values == ["a\\b"]


def test_without_by_minus_or_not_also_for_fields():
    for q in ("-word", "NOT word"):
        t = term(q)
        assert isinstance(t, Not) and t.item.values == ["word"] and t.start == 0
    t = term("-tag:paper")
    assert isinstance(t, Not) and t.item.field == "tag"
    assert isinstance(term("NOT tag:paper"), Not)
    assert isinstance(parse("--a").tree.item, Not)          # twice: the same as a


def test_or_is_uppercase_only():
    tree = parse("rabi OR ramsey").tree
    assert isinstance(tree, Or) and len(tree.items) == 2
    assert isinstance(parse("rabi or ramsey").tree, And)    # `or` is a word
    assert isinstance(parse("rabi and ramsey").tree, And) and len(parse("rabi and ramsey").tree.items) == 3
    assert len(parse("rabi AND ramsey").tree.items) == 2    # AND joins, like a space
    assert isinstance(parse("ORANGE").tree, Term)           # only the word alone


def test_and_binds_tighter_than_or():
    tree = parse("a b OR c").tree
    assert isinstance(tree, Or) and isinstance(tree.items[0], And) and tree.items[1].values == ["c"]


def test_brackets_group_up_to_five_levels():
    tree = parse("a (b OR c)").tree
    assert isinstance(tree, And) and isinstance(tree.items[1], Or) and tree.items[1].brackets
    five = "((((( x )))))"
    assert not parse(five).problems
    six = "(((((( x ))))))"
    (p,) = parse(six).problems
    assert p.start == 5 and "more than 5 levels" in p.message and p.as_text is False
    assert isinstance(term("-(a b)"), Not)


def test_a_field_with_a_quoted_value():
    t = term('tag:"to check"')
    assert (t.field, t.values, t.quoted) == ("tag", ["to check"], [True])


def test_commas_mean_any_and_repeating_means_all():
    t = term("tag:paper,draft")
    assert t.values == ["paper", "draft"]
    tree = parse("tag:paper tag:draft").tree
    assert isinstance(tree, And) and [i.values for i in tree.items] == [["paper"], ["draft"]]
    assert term('tag:"to check",paper').values == ["to check", "paper"]


@pytest.mark.parametrize("q, op, values", [
    ("points:>1000", ">", ["1000"]), ("points:>=5", ">=", ["5"]), ("points:<10000", "<", ["10000"]),
    ("points:<=50", "<=", ["50"]), ("points:10..50", "..", ["10", "50"]), ("points:10..*", "..", ["10", "*"]),
    ("points:*..50", "..", ["*", "50"]), ("points:42", ":", ["42"]),
])
def test_numbers_compare(q, op, values):
    t = term(q)
    assert (t.op, t.values) == (op, values) and not parse(q).problems


@pytest.mark.parametrize("q", ["date:2026", "date:2026-03", "date:2026-03-14", "date:>=2026-01-15",
                               "date:2026-01-01..2026-03-01", "date:<2012-07-05T13:00:00+07:00",
                               "date:2026-03-14T09:30", "date:2026-03-14T09:30:00Z"])
def test_dates(q):
    assert not parse(q).problems and term(q).field == "date"


def test_date_values_are_stretches_of_time():
    assert (search.parse_date("2026").day_start, search.parse_date("2026").day_end) == ("2026", "2027")
    m = search.parse_date("2026-12")
    assert (m.day_start, m.day_end) == ("2026-12", "2027-01")
    d = search.parse_date("2026-02-28")
    assert (d.day_start, d.day_end) == ("2026-02-28", "2026-03-01")
    t = search.parse_date("2012-07-05T13:00:00+07:00")
    assert t.time_start == datetime(2012, 7, 5, 6, tzinfo=timezone.utc).timestamp() and t.time_end == t.time_start + 1
    assert search.parse_date("2026-03-14T09:30Z").time_end - search.parse_date("2026-03-14T09:30Z").time_start == 60
    assert search.parse_date("2026-13") is None and search.parse_date("2026-02-30") is None


def test_case_does_not_matter_for_field_names():
    assert term("TAG:paper").field == "tag" and term("Name:x").field == "name"


def test_patterns():
    t = term("/sparse.*index/")
    assert t.regex and t.field is None and t.values == ["sparse.*index"]
    t = term(r"name:/(^|\/)README\.md$/")
    assert t.regex and t.field == "name" and t.values == [r"(^|/)README\.md$"]
    t = term("/a b) c/")                                      # spaces and brackets inside
    assert t.values == ["a b) c"]
    assert isinstance(term("-name:/snapshot/"), Not)
    assert term("meta.sample:/^A1[0-9]$/").regex
    assert search.compile_pattern("(?-i)True").search("True") and not search.compile_pattern("(?-i)True").search("true")
    assert search.compile_pattern("true").search("TRUE")


# ---- 22.2 the fields ---------------------------------------------------------------------------

@pytest.mark.parametrize("q, field", [
    ("name:run42", "name"), ('title:"T1 vs time"', "title"), ("description:cool", "description"),
    ("desc:cool", "description"), ("folder:2026/resonator", "folder"), ('in:"D:/Data/2026"', "in"),
    ("value:power", "value"), ("axis:time", "axis"), ("unit:dBm", "unit"), ("meta:sample", "meta"),
    ("project:A", "project"), ("user:alex", "user"), ("tag:paper", "tag"), ("comment:check", "comment"),
    ("id:0192d4e2", "id"), ("from:0192d4e2", "from"), ("date:2026-03", "date"), ("points:>1000", "points"),
    ("size:>100MB", "size"), ("is:starred", "is"), ("has:view", "has"), ("no:tag", "no"),
])
def test_every_field(q, field):
    assert not parse(q).problems, parse(q).problems
    t = term(q)
    assert t.field == field


@pytest.mark.parametrize("word", list(search.IS_WORDS))
def test_is_words(word):
    assert not parse(f"is:{word}").problems


@pytest.mark.parametrize("word", list(search.HAS_WORDS))
def test_has_and_no_words(word):
    assert not parse(f"has:{word}").problems and not parse(f"no:{word}").problems


def test_in_takes_a_whole_path_even_with_commas_and_slashes():
    assert term('in:"D:/Data/2026, old"').values == ["D:/Data/2026, old"]
    assert term("in:/home/me/data").values == ["/home/me/data"] and not term("in:/home/me/data").regex
    assert term(r'in:"C:\Data\x"').values == [r"C:\Data\x"]


def test_sizes():
    assert search.parse_size("100MB") == 100 * 1024 ** 2 and search.parse_size("2.5 gb") == 2.5 * 1024 ** 3
    assert search.parse_size("512") == 512 and search.parse_size("3 parsecs") is None
    assert problems("size:>3parsecs")[0][2].startswith("size: takes a size")


# ---- meta.<key> (decision 1 of plan 22) --------------------------------------------------------

@pytest.mark.parametrize("q, key", [
    ("meta.sample:A12", ["sample"]), ("meta.fridge.T_mxc:<20mK", ["fridge", "T_mxc"]),
    ('meta."run id":42', ["run id"]), ('meta."run.id":42', ["run.id"]), ('meta."a:b":1', ["a:b"]),
    ('meta.fridge."T mxc":<20mK', ["fridge", "T mxc"]), (r'meta."say \"x\"":1', ['say "x"']),
    ("META.Sample:x", ["Sample"]),
])
def test_meta_keys(q, key):
    t = term(q)
    assert t.field == "meta" and t.key == key, t
    assert parse(to_text(parse(q).tree)).tree == parse(q).tree


def test_meta_values_compare_with_units():
    t = term("meta.fridge.T_mxc:<20mK")
    assert (t.op, t.values) == ("<", ["20mK"]) and not parse("meta.fridge.T_mxc:<20mK").problems
    assert search.term_numbers(term("meta.p:10..20dBm")) == [(10, "dBm"), (20, "dBm")]
    assert search.term_numbers(term("meta.f:>=2.5GHz")) == [(2.5, "GHz")]
    assert not parse("meta.when:>2026-01-01").problems


def test_a_number_without_a_unit_on_metadata_says_how_it_compares():
    (p,) = parse("meta.T:<50").problems
    assert p.as_text is False and "compared as plain numbers" in p.message
    assert not parse("meta.T:<50mK").problems and not parse("meta.sample:A12").problems


def test_units_split_after_lbd_s_prefixes():
    assert search.unit_base("mK") == (-3, "K") and search.unit_base("K") == (0, "K")
    assert search.unit_base("GHz") == (9, "Hz") and search.unit_base("µs") == (-6, "s")
    assert search.unit_base("us") == (-6, "s") and search.unit_base("dBm") == (0, "dBm")
    assert search.unit_base("mbar") == (0, "mbar") and search.unit_base("dam") == (1, "m")
    assert search.scaled(50, -3) == 0.05 and search.scaled(2.5, 9) == 2.5e9


def test_numbers_with_units():
    assert search.parse_number("50mK") == (50, "mK") and search.parse_number("2.5 GHz") == (2.5, "GHz")
    assert search.parse_number("-30 dBm") == (-30, "dBm") and search.parse_number("1e3") == (1000, "")
    assert search.parse_number("12 µs") == (12, "µs") and search.parse_number("5%") == (5, "%")
    for text in ("A12", "2026-01-15", "12:30", "", "inf", "nan"):
        assert search.parse_number(text) is None, text


# ---- 22.4 mistakes: said, with the place, and searched as text ---------------------------------

def test_the_contract_example():
    out = search.answer("tag:paper,draft -user:alex valu:power")
    assert out["parts"][:2] == [
        {"text": "tag:paper,draft", "start": 0, "end": 15, "field": "tag", "op": ":", "values": ["paper", "draft"],
         "negated": False, "regex": False, "top": True, "chip": "tag: paper or draft"},
        {"text": "-user:alex", "start": 16, "end": 26, "field": "user", "op": ":", "values": ["alex"],
         "negated": True, "regex": False, "top": True, "chip": "without user: alex"}]
    assert out["problems"] == [{"start": 27, "end": 37, "message": "no field 'valu' — did you mean value:?", "as_text": True}]
    assert out["parts"][2]["field"] is None and out["parts"][2]["values"] == ["valu:power"]


@pytest.mark.parametrize("q, where, says", [
    ('"cool down', (0, 10), "a quote isn't closed"),
    ("a (b c", (2, 3), "a bracket isn't closed"),
    ("a b)", (3, 4), "a ')' without its '('"),
    ("/run_0", (0, 6), "a pattern isn't closed"),
    ("name:/^run_0[3-/", (0, 16), "the pattern /^run_0[3-/ can't be used: unterminated character set"),
    ("valu:power", (0, 10), "no field 'valu' — did you mean value:?"),
    ("points:many", (0, 11), "points: takes a number"),
    ("points:>5mK", (0, 11), "points: takes a number without a unit"),
    ("date:yesterday", (0, 14), "date: takes a date"),
    ("is:stared", (0, 9), "no is: word 'stared' — did you mean starred?"),
    ("has:colour", (0, 10), "no has: word 'colour'"),
    ("a OR", (2, 4), "OR at the end"),
    ("OR a", (0, 2), "OR at the start"),
    ("a NOT", (2, 5), "NOT at the end"),
    ("tag:", (0, 4), "tag: has no value"),
    ("name:>5", (0, 7), "name: can't be compared"),
    ("points:/5/", (0, 10), "points: takes no pattern"),
    ("meta.x:>abc", (0, 11), "meta.x: > needs a number or a date"),
])
def test_mistakes_are_said_where_they_are(q, where, says):
    found = parse(q).problems
    assert found, q
    p = found[0]
    assert (p.start, p.end) == where and p.message.startswith(says), (p, q)


@pytest.mark.parametrize("q, where, words", [
    ('a" b c', (1, 2), ['a"', "b", "c"]),
    ('abc" tag:x', (3, 4), ['abc"', "tag:x"]),
    ('(x OR y" z)', (7, 8), ["x", 'y"', "z"]),
    ('name:ab"c d', (7, 9), ['name:ab"c', "d"]),
])
def test_an_unclosed_quote_inside_a_word_is_said_and_the_rest_read_as_words(q, where, words):
    """F-504: the quote is read as a plain character; the words after it stay words (and a ')'
    after it closes its bracket)."""
    found = [p for p in parse(q).problems]
    assert [(p.start, p.end) for p in found] == [where], found
    assert found[0].message == "a quote isn't closed: it is read as a plain character" and not found[0].as_text
    assert [p["text"] for p in search.parts(parse(q))] == words


def test_a_mistake_is_searched_as_text():
    t = term("valu:power")
    assert t.field is None and t.values == ["valu:power"]
    assert term("points:many").field is None
    tree = parse("a OR").tree
    assert isinstance(tree, And) and tree.items[1].values == ["OR"]


def test_text_with_a_colon_but_no_field_name_is_plain_text_without_a_note():
    for q in ("12:30", "http://example.org", "a: b", "T1:5"):
        assert not parse(q).problems, q
    assert term("12:30").values == ["12:30"] and term("12:30").field is None


def test_a_field_word_alone_is_text_a_filter_only_with_its_colon_straight_after():
    """Plan 32.3: no word is reserved: `is`, `unreadable`, `tag` alone are searched as text; a
    space before the colon makes them text too; quotes search text that looks like a filter."""
    for word in list(search.FIELDS) + ["IS"]:
        assert term(word).field is None and term(word).values == [word], word
    tree = parse("is unreadable").tree
    assert isinstance(tree, And) and [(t.field, t.values) for t in tree.items] == [(None, ["is"]), (None, ["unreadable"])]
    assert parse("is :starred").tree.items[0].field is None
    assert term("is:starred").field == "is"
    t = term('"is:x"')
    assert t.field is None and t.values == ["is:x"] and t.quoted == [True] and not parse('"is:x"').problems


def test_an_unknown_field_far_from_any_gets_no_guess():
    (p,) = parse("zzzz:1").problems
    assert p.message == "no field 'zzzz'"


def test_a_part_after_a_mistake_still_counts():
    tree = parse("valu:power rabi").tree
    assert isinstance(tree, And) and tree.items[1].values == ["rabi"]


# ---- parts and chips (the contract of GET /api/library/parse) ----------------------------------

def test_top_parts_are_joined_by_and_at_the_top_level():
    top = {p["text"]: p["top"] for p in search.parts(parse("tag:a -tag:b (c d) e OR f"))}
    assert top == {"tag:a": False, "-tag:b": False, "c": False, "d": False, "e": False, "f": False}
    top = {p["text"]: p["top"] for p in search.parts(parse("tag:a -tag:b (c OR d) NOT e"))}
    assert top == {"tag:a": True, "-tag:b": True, "c": False, "d": False, "NOT e": True}
    assert [p["top"] for p in search.parts(parse("-(a b)"))] == [False, False]


def test_an_or_of_plain_terms_at_the_top_level_is_one_group():
    """A filter list writes several entries as one OR (`in:"A" OR in:"B"`, plan 28 item 8): each of
    its terms says where the whole OR is (its brackets included), so the list can show and replace it."""
    def groups(q):
        return [(p["text"], p.get("group")) for p in search.parts(parse(q))]

    assert groups('in:"A" OR in:"B"') == [('in:"A"', {"start": 0, "end": 16}), ('in:"B"', {"start": 0, "end": 16})]
    q = 'x (in:"A" OR in:"B") y'
    g = groups(q)
    assert g[0] == ("x", None) and g[3] == ("y", None)
    assert q[g[1][1]["start"]:g[1][1]["end"]] == '(in:"A" OR in:"B")' and g[2][1] == g[1][1]
    # not an OR of plain terms joined by AND at the top: no group
    for q in ["(a OR b) OR c", "-(a OR b)", "a OR (b c)", "x (y (a OR b))", "a OR -b"]:
        assert all(group is None for _, group in groups(q)), q


def test_without_leaves_out_an_or_of_the_fields_terms():
    """A box's counts leave out its own field, also written as an OR (`date:a OR date:b`)."""
    def left(q):
        return search.to_text(search.without(parse(q).tree, lambda t: t.field == "date"))

    assert left("rabi (date:2026-03-03 OR date:2026-03-05)") == "rabi"
    assert left("date:2026-03-03 OR date:2026-03-05") == ""
    assert left("rabi (date:2026-03-03 OR tag:a)") == "rabi (date:2026-03-03 OR tag:a)"


def test_chips():
    assert chips("points:>1000") == ["points > 1000"]
    assert chips("points:>=10 points:<=20 points:10..20 points:10..* points:*..20") == [
        "points ≥ 10", "points ≤ 20", "points: 10 to 20", "points ≥ 10", "points ≤ 20"]
    assert chips('tag:"to check",paper') == ['tag: "to check" or paper']
    assert chips("is:starred -is:measuring has:view no:tag -has:tag") == [
        "starred", "not measuring", "has view", "no tag", "no tag"]
    assert chips("rabi -rabi /x$/ name:/^run/") == ["rabi", "without rabi", "/x$/", "name matches /^run/"]
    assert chips('meta."run id":42') == ['meta."run id": 42']


def test_parts_positions_point_into_the_text():
    q = '  tag:paper   -"cool down"  meta.fridge."T mxc":<20mK ( a OR /x\\/y/ )'
    for p in search.parts(parse(q)):
        assert q[p["start"]:p["end"]] == p["text"]
    assert [p["text"] for p in search.parts(parse(q))] == [
        "tag:paper", '-"cool down"', 'meta.fridge."T mxc":<20mK', "a", "/x\\/y/"]
    assert [p.get("key") for p in search.parts(parse(q))][2] == ["fridge", "T mxc"]
    assert search.parts(parse(q))[4]["values"] == ["x/y"]


# ---- GitHub's examples, translated (Understanding the search syntax) ---------------------------

@pytest.mark.parametrize("github, lbd_text, check", [
    ("cats stars:>1000", "rabi points:>1000", lambda t: t.items[1].op == ">"),
    ("cats topics:>=5", "rabi points:>=5", lambda t: t.items[1].op == ">="),
    ("cats stars:10..50", "rabi points:10..50", lambda t: t.items[1].values == ["10", "50"]),
    ("cats stars:10..*", "rabi points:10..*", lambda t: t.items[1].values == ["10", "*"]),
    ("cats created:>2016-04-29", "rabi date:>2016-04-29", lambda t: t.items[1].op == ">"),
    ("cats created:2017-01-01..2017-03-01", "rabi date:2017-01-01..2017-03-01", lambda t: t.items[1].op == ".."),
    ("cats pushed:<2012-07-05T13:00:00+07:00", "rabi date:<2012-07-05T13:00:00+07:00", lambda t: t.items[1].op == "<"),
    ("hello NOT world", "hello NOT world", lambda t: isinstance(t.items[1], Not)),
    ("cats -stars:>10", "rabi -points:>10", lambda t: isinstance(t.items[1], Not)),
    ('"cats and dogs"', '"rabi and ramsey"', lambda t: t.quoted == [True]),
    (r'"\"monkey\""', r'"\"monkey\""', lambda t: t.values == ['"monkey"']),
    ("label:bug,wip", "tag:bug,wip", lambda t: t.values == ["bug", "wip"]),
    ("label:bug label:wip", "tag:bug tag:wip", lambda t: len(t.items) == 2),
    ("is:open -label:bug", "is:starred -tag:bug", lambda t: t.items[0].field == "is"),
    ("no:label", "no:tag", lambda t: t.field == "no"),
    ("(type:issue AND is:open) OR author:me", "(tag:a AND is:starred) OR user:me", lambda t: isinstance(t, Or)),
    ("field.priority:>=5", "meta.priority:>=5", lambda t: t.key == ["priority"]),
    ('field."due date":>2026-01-01', 'meta."due date":>2026-01-01', lambda t: t.key == ["due date"]),
])
def test_github_examples(github, lbd_text, check):
    q = parse(lbd_text)
    assert check(q.tree), (github, q.tree)
    assert not [p for p in q.problems if p.as_text], q.problems


# ---- text -> tree -> text --------------------------------------------------------------------

ROUND_TRIP = [
    "rabi 2026", '"cool down"', r'"say \"hi\""', "-word", "NOT word", "a OR b", "a b OR c", "(a OR b) c",
    "-(a b)", "tag:paper,draft -user:alex", 'tag:"to check"', 'in:"D:/Data/2026"', "points:>1000",
    "points:10..*", "date:>=2026-01-15", "size:<10MB", 'meta.fridge."T mxc":<20mK', 'meta."run.id":42',
    "name:/^run_0[3-5]/", r"/a\/b/", "is:starred -has:view no:tag", "((((( x )))))", "a (b OR (c -d))",
]


@pytest.mark.parametrize("q", ROUND_TRIP)
def test_round_trip(q):
    tree = parse(q).tree
    again = parse(to_text(tree))
    assert again.tree is not None and _shape(again.tree) == _shape(tree), (to_text(tree), again.tree)
    assert [p.message for p in again.problems] == [p.message for p in parse(q).problems]
    assert not [p for p in again.problems if p.as_text]


def _shape(node):
    """A tree without positions."""
    if isinstance(node, Term):
        return ("term", node.field, node.op, tuple(node.values), tuple(node.quoted), node.regex,
                tuple(node.key) if node.key else None)
    if isinstance(node, Not):
        return ("not", _shape(node.item))
    return (type(node).__name__, node.brackets, tuple(_shape(i) for i in node.items))


def test_random_trees_round_trip():
    """Random trees over the fields, written as text and read back: the same tree, no mistakes."""
    rng = random.Random(22)
    for _ in range(400):
        tree = _random_tree(rng, 0)
        text = to_text(tree)
        q = parse(text)
        if any("levels of brackets" in p.message for p in q.problems):
            continue                                          # deeper than allowed: said, tested above
        assert not [p for p in q.problems if p.as_text], (text, q.problems)
        assert _shape(parse(to_text(q.tree)).tree) == _shape(q.tree), text


WORDS = ["rabi", "res", "cool down", "a,b", 'say "x"', "x)y", "-dash", "OR", "μs", "50 mK", "dir\\x"]


def _random_term(rng):
    kind = rng.choice(["word", "phrase", "regex", "text", "label", "number", "date", "meta", "state", "in", "size"])
    if kind == "word":
        return Term(0, 0, None, ":", [rng.choice(["rabi", "res", "2026", "x_1", "12:30"])], [False])
    if kind == "phrase":
        return Term(0, 0, None, ":", [rng.choice(WORDS)], [True])
    if kind == "regex":
        return Term(0, 0, rng.choice([None, "name", "value"]), ":", [rng.choice(["^run", "a/b", r"\d+$", "x y"])], [False],
                    regex=True)
    if kind in ("text", "label"):
        field = rng.choice(["name", "title", "folder", "unit"] if kind == "text" else ["tag", "user", "project"])
        values = rng.sample(WORDS, rng.randint(1, 3))
        return Term(0, 0, field, ":", values, [rng.random() < 0.5 or " " in v or "," in v or '"' in v or ")" in v
                                               or v.startswith("-") or "\\" in v for v in values])
    if kind == "number":
        op = rng.choice([":", ">", ">=", "<", "<=", ".."])
        values = [rng.choice(["*", "10"]), rng.choice(["*", "1000"])] if op == ".." else [str(rng.randint(0, 5000))]
        return Term(0, 0, "points", op, values, [False] * len(values))
    if kind == "date":
        op = rng.choice([":", ">", "<=", ".."])
        d = rng.choice(["2026", "2026-03", "2026-03-14", "2026-03-14T09:30:00Z"])
        values = [d, "*"] if op == ".." else [d]
        return Term(0, 0, "date", op, values, [False] * len(values))
    if kind == "meta":
        key = rng.choice([["sample"], ["fridge", "T_mxc"], ["run id"], ["a.b", "c:d"]])
        op = rng.choice([":", "<", ">="])
        value = rng.choice(["A12", "20mK", "2.5GHz", "2026-01-01"]) if op != ":" or rng.random() < 0.5 else "x"
        if op != ":" and value == "A12":
            value = "5mK"
        return Term(0, 0, "meta", op, [value], [False], key=key)
    if kind == "state":
        field = rng.choice(["is", "has", "no"])
        return Term(0, 0, field, ":", [rng.choice(list(search.IS_WORDS if field == "is" else search.HAS_WORDS))], [False])
    if kind == "in":
        return Term(0, 0, "in", ":", [rng.choice(["D:/Data/2026", "/home/me/x, y"])], [True])
    return Term(0, 0, "size", rng.choice([">", "<"]), [rng.choice(["10MB", "1.5GB", "512"])], [False])


def _random_tree(rng, depth):
    r = rng.random()
    if depth >= 3 or r < 0.45:
        t = _random_term(rng)
        return Not(t, 0) if rng.random() < 0.25 else t
    items = [_random_tree(rng, depth + 1) for _ in range(rng.randint(2, 3))]
    node = (Or if r < 0.7 else And)(items, brackets=rng.random() < 0.5)
    return Not(And([node], brackets=True) if not node.brackets else node, 0) if rng.random() < 0.15 else node


# ---- today's filters as text ------------------------------------------------------------------

def test_today_s_filters_as_text():
    text = search.filters_text(folder="D:/Data/2026", date="2026-03", project="Qubit A", tags=["paper", "to check"],
                               users=["alex"], starred=True, conflicts=True, q="rabi OR ramsey")
    # the old words were plain text, all required: one that is syntax now is quoted (F-510)
    assert text == 'in:"D:/Data/2026" date:2026-03 project:"Qubit A" tag:"paper","to check" user:"alex" is:starred ' \
                   'is:conflict rabi "OR" ramsey'
    q = parse(text)
    assert not q.problems and all(p["top"] for p in search.parts(q))
    assert search.filters_text() == "" and search.filters_text(q="res") == "res"
    assert search.filters_text(tags=["paper"], q="a OR b -draft name:x (y)") == \
        'tag:"paper" a "OR" b "-draft" "name:x" "(y)"'


@pytest.mark.parametrize("text", ["1965-01-01T10:00", "0001-01-01T00:00", "9999-12-31", "9999-12", "9999",
                                  "2026-01-01T10:00+25:00", "0001-01-01T00:00+14:00"])
def test_a_date_the_system_cant_work_with_is_no_crash(text):
    search.parse_date(text)
    parse("date:" + text)
    parse("date>=" + text)
