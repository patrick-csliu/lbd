# LBD file format — version 3.0

LBD ("Lab Data", extension `.lbd`) is a file format for measurement and simulation data that can be written and read identically from any programming language, and viewed with the LBD viewer. Any language with HDF5 support can implement it; this repository provides implementations for Python, MATLAB and Julia.

An `.lbd` file **is a plain HDF5 file**. Every HDF5 tool (HDFView, `h5dump`, h5py, MATLAB `h5info`, HDF5.jl) can open it. LBD only adds a fixed layout and a few conventions on top.

A finished file uses at most the object formats of **HDF5 1.10** (HDF5's library version bounds
from the earliest up to 1.10, never "latest"), so that every HDF5 since 1.10 reads it, MATLAB's
included. A reader whose HDF5 can't read a file written with newer formats says so ("written with
a newer HDF5 than this one reads"), and that saving it again with an LBD writer fixes it.

Keywords **must**, **should** and **may** follow RFC 2119.

For a plain-language introduction, see [Concepts](../docs/getting-started/concepts.md). For the APIs
that implement this spec, see [Save and read a file](../docs/programs/save-and-read.md) and the
Reference of each language (for example [MATLAB](../docs/reference/matlab.md)).

---

<!-- The documentation site includes this file from here on (docs/format.md). -->
<!-- --8<-- [start:body] -->
## 1. Layout

```
/                       (root group)
├── attrs               lbd_format, lbd_version, title, description, created, writer [, id, parent_id, recovered_by, edited]
├── axes/               (group)  one 1-D dataset per fixed axis, one group per axis group
│   ├── <axis name>     attrs: unit, label [, elements]
│   └── <group name>/   (group, since 2.0)  attrs: order
│       ├── <axis name>           attrs: unit, label
│       └── <axis name>._parent   (for every axis of the group but the first)
├── values/             (group)  one N-D dataset per value
│   └── <value name>    attrs: unit, label, axes [, lbd_bool, categories, point_shape, point_elements, point_labels]
├── meta/               (group)  free key/value metadata, stored as attributes; may contain sub-groups
├── measured/           (group, optional)  one uint8 mask per integer / boolean value not fully measured
├── plot/               (group, optional)  attrs: spec, style, style_name [, style_base, matplotlib]
├── labels/             (group, optional, since 1.3)  attrs: star, project, users, tags, comment, written
├── plugins/            (group, optional)  one group per plugin of LBD Viewer: its results
│   └── <plugin-id>/    attrs: plugin, version, written, from; below: the results
└── extra/              (group, optional)  anything; ignored by LBD readers
```

### 1.1 Root attributes

| Attribute | Type | Required | Meaning |
|---|---|---|---|
| `lbd_format` | string, `"LBD"` | must | Identifies the file as LBD. |
| `lbd_version` | string, `"<major>.<minor>"` | must | Format version: `"3.0"` for a file with a data point of a shape (§1.3); otherwise `"1.2"` for a file without an axis group (§1.8) or labels (§1.9), `"1.3"` with labels, `"2.0"` with an axis group, `"2.1"` with both, `"1.4"` / `"2.2"` with a value's `categories` (`"1.0"` and `"1.1"` files are valid 1.2 files without the content added since). See §6. |
| `title` | string | must (may be `""`) | Short human-readable title. |
| `description` | string | must (may be `""`) | Free text. |
| `created` | string, ISO-8601 with UTC offset | must | When the data was created (measured), e.g. `2026-10-13T16:09:00+08:00`. Given by the user when known; otherwise writers fill in the time of the first save. A writer saving a dataset that already has a `created` (set by the user, or read from a file) writes it unchanged. A reader that finds a `created` that isn't such a text reads it as the text it is, with a warning, and a writer saving the dataset again writes that text unchanged (a `created` given by the user must be a date and time). |
| `writer` | string | must | Writer and its version, e.g. `"python lbd 1.0.0"`, `"matlab lbd 1.0.0"`, `"julia lbd 1.0.0"` (`<language> lbd <version>`; files written by Julia before LBD 3.1.1 say `"julia LBD …"`). |
| `id` | string, a UUID version 7 (RFC 9562), lower case, e.g. `0192d4e2-7b3a-7c1e-9f2a-1c2b3d4e5f60` | should (since 1.1) | The measurement's identity: lets programs recognise the same measurement in two places (a copy, a backup, a synced folder). Rules below. |
| `parent_id` | string, a UUID | may (since 1.1) | The `id` of the file this one was made from. |
| `recovered_by` | string | may | The program that made this file from a stopped measurement (a `.writing` file, §7: `recover`), e.g. `"python lbd 3.0.0"`. `writer` then still names the program that measured. Informational; a later save keeps it, as every attribute a writer doesn't know. |
| `edited` | string, JSON | may | Each time a program changed this file's measured data on request (§7.1): a JSON list of `{"when": <ISO-8601 with UTC offset>, "by": <the program, as in `writer`>, "changed": ["values/<name>", "axes/<name>", …]}`, oldest first. Kept at most the first 10 and the last 40 entries, with `{"more": <n>}` between them for the n left out. Absent when the data was never changed. Informational, for any format version; a writer saving the dataset (to the same file or another) writes the list as it is then, and appends to it only when it changes measured data itself. |

**`id` rules for writers.** The id is made from the current time in milliseconds and random
bits from the operating system's secure source (never from a seeded generator), so writers on
any computer make ids that don't collide, without coordination.

| What the writer does | `id` | `parent_id` |
|---|---|---|
| saves a new dataset for the first time | a new id | — |
| saves a dataset again to the file it was read from (or last saved to) | kept | kept |
| saves a dataset to another file | a new id | the old `id` |
| makes it a new measurement on request (e.g. `new_id()`) | a new id | the old `id` |
| (a file copied by the file system keeps both, byte for byte) | | |

A file without `id` (written by format 1.0 or by another program) gets one the next time an LBD
writer saves it. Readers must accept files without `id`; a value that is not a UUID is ignored
with a warning.

### 1.2 Axes — `/axes/<name>`

A dataset in `/axes` is a **fixed axis**: one dimension of a grid, the same points for every
point of the other axes. (A group in `/axes` is an axis group, §1.8.)

- 1-D numeric dataset (real; integer or floating point), whose numbers are finite (not `NaN`
  or infinite). A reader refuses an axis of another shape or type, naming it; one with `NaN` or
  infinite numbers is read with a warning naming it, and writers refuse to save it (an LBD
  writer keeps everything given in a rescue file).
- Attributes:
  - `unit`: string, must; `""` for dimensionless.
  - `label`: string, must; a human-readable name used on plot axes, e.g. `"Frequency"`. Defaults to the axis name.
  - `elements`: 1-D array of strings, may (since 1.2); a text for each position of the axis, in order, e.g. `["ground", "excited"]` for an axis swept over named states. Readers show them instead of the numbers (tick labels, legends, read-outs). Any text; repeats allowed. Variable-length UTF-8 when written; readers must also accept fixed-length strings.
- Every axis is something that was swept: a data point's own dimensions are described on its
  value (§1.3), never as axes. (Files of 1.2 – 2.1 did store them as axes: §1.3, *Files written
  before 3.0*.)
- Axis values should be monotonic, but this is not enforced.
- A reader that finds `elements` with another count than the axis's length, or not strings, ignores it with a warning.

### 1.3 Values — `/values/<name>`

- N-D numeric dataset with N ≥ 0. A 0-D (scalar) value has no axes.
- Attributes:
  - `unit`: string, must.
  - `label`: string, must; defaults to the value name.
  - `axes`: string, must. The names of the axes along each dimension, **comma-separated, in logical order** (see §2), e.g. `"power,freq"`. It is `""` for a 0-D value.
  - `lbd_bool`: integer `1`, only for boolean data (see §3).
  - `categories`: 1-D array of strings, may (since 1.4 / 2.2 / 3.0); what the value's numbers stand for: number *k* (from 0) is `categories[k]`, e.g. `["ground", "excited"]` for a state read out per shot. The data are whole numbers `0 … n−1` (`NaN` where not measured). Readers show the names (read-outs, tables, tick labels); a number without a category (negative, too large, not whole) is shown as the number, with a warning. Strings as for `elements`; a reader that finds something else ignores it with a warning. (Not to be confused with `point_elements`, which names the positions in a data point.)
  - `point_shape`, `point_elements`, `point_labels`: a data point with a shape (since 3.0), below.
- For every swept dimension *i*: the axis named in position *i* must exist in `/axes`, and its length must equal the size of dimension *i*.
- **Dimensions on an axis group** (since 2.0). A dimension can be one level of an axis group
  (§1.8): its points are the dimension's entries, so its size is the level's number of points.
  In `axes` it is written as the group's first *k* axes, consecutive and in the group's order
  (`"A,B"` = level 2 of a group whose `order` begins `A,B`), or as the group's name (its
  innermost level: all its axes). Writers write the axis names. Only an outer part of a group's
  order may be named (`"A"` or `"A,B"`, never `"B"` alone or `"A,C"`): an inner coordinate means
  something only under its outer ones. A group appears at most once in a value's `axes`.
  Consecutive names from one group form one dimension, so `axes="A,B,C"` with A, B in a group
  and C a fixed axis has two dimensions: the (A, B) points, then C. Fixed axes and other groups
  combine with it as a grid.
- **Data points with a shape** (since 3.0). Each data point of a value is one number, unless the
  value has `point_shape`: then one data point is an array of that shape (a vector, a matrix),
  stored after the swept dimensions. `axes` names the swept dimensions only.
  - `point_shape`: 1-D integer array, must for such a value; the shape of one data point, each
    entry ≥ 1, e.g. `[3]` for a vector of 3, `[2, 2]` for a 2 × 2 matrix. The dataset's shape must
    be the swept dimensions' sizes followed by `point_shape`; a reader refuses a file where it
    isn't, saying so.
  - `point_elements`: string, may; JSON, a list with one entry per dimension of the data point:
    a list of texts, one per position (as an axis's `elements`), or `null` for a dimension known
    by number. E.g. `'[["x", "y", "z"]]'`, `'[["I", "Q"], ["I", "Q"]]'`.
  - `point_labels`: string, may; JSON, a list with one name (or `null`) per dimension of the data
    point, e.g. `'["row", "column"]'`. Readers show "Covariance row"; without a name a dimension is
    called by its number.
  - A reader that finds `point_elements` or `point_labels` that aren't a list with one entry per
    dimension, or an entry that doesn't fit (another count of texts than the dimension's size),
    ignores it (or that entry) with a warning, as for an axis's `elements`.
  - On a growing axis (§7) the growing axis is the first dimension and the data point the last;
    on an axis group (§1.8), the group's points first, then the data point.
  - E.g. a Bloch vector and a covariance matrix per drive amplitude: `/values/bloch` of shape
    (21, 3), `axes="amp"`, `point_shape=[3]`, `point_elements='[["x", "y", "z"]]'`.
- **Files written before 3.0.** Files of format 1.2 – 2.1 stored each dimension of a data point
  as an axis in `/axes` with the attribute `role="point"` (named `<value>_dim<k>`, holding
  `0 … n−1`, with `elements` for named positions), listed last in the value's `axes`
  (`axes="amp,bloch_dim1"`). Readers of 3.0 read such a value as the same data point (its
  `point_shape` from those dimensions, its `point_elements` from their `elements`); those axes are
  not axes of the file. An axis with `role="point"` that no value's data point uses is read as a
  sweep axis, with a warning; one that is also swept is an error. Writers of 3.0 write only the
  new form.

### 1.4 Meta — `/meta`

Free metadata stored as **attributes** of the `/meta` group. Nested structures (e.g. instrument settings) are stored as sub-groups of `/meta`, whose attributes are again key/value pairs, to any depth.

Allowed attribute values:
- string (UTF-8),
- integer or floating-point scalar,
- complex scalar (see §3),
- numeric array (any number of dimensions; logical order per §2),
- 1-D array of strings.

Booleans are stored as integers `0`/`1`. There is no null/missing; writers must reject it or the user must omit the key.

**Size.** One entry holds at most 64 KB (64 000 bytes), counted as: its key's UTF-8 bytes, plus
the numbers' bytes (8 for an int64 or float64, 16 for a complex128, a smaller type its own size;
booleans as int64), a text's UTF-8 bytes, and for an array of strings each text's bytes plus 16.
(HDF5 keeps an attribute in its object's header, whose messages hold at most 64 KiB.) Writers
refuse a larger entry when it is set, before anything is written, with the message
`metadata '<key>' is <n> KB; metadata holds at most 64 KB: store it as a value` (`<key>` the
path below `/meta`, e.g. `vna/trace`; `<n>` in units of 1000 bytes, with decimals only as needed
to show it is over 64). A long array belongs in a value (§1.3). Readers read a larger entry (as
older writers stored it, in HDF5's dense attribute storage), and a writer saving that dataset
again writes the entry back as it was, while it is unchanged.

### 1.5 Plot — `/plot` (optional)

| Attribute | Type | Meaning |
|---|---|---|
| `spec` | JSON string | The saved view: the default plot for this file, e.g. `{"lbd_view": 2, "kind": "heatmap", "values": ["S21"], "complex": "db"}`. |
| `style` | JSON string | Per-file style changes, e.g. `{"lbd_style": 4, "rcparams": {"font.size": 9}}`, deep-merged on top of the style below (`style_base`, else the selected style preset). |
| `style_name` | string | Name of the style preset (or style file) the view was made with. With `style_base`, information: where the look came from. Without it (files of older writers), the preset to use. |
| `style_base` | JSON string, optional | The complete style the view was made with (`"lbd_style": 4`): LBD's built-in settings and the ones the user set, so the file draws the same figure everywhere. Written together with `style_name` when a view is saved with a style; readers draw with it (plus `style`) unless a style is chosen when drawing. |
| `matplotlib` | string, optional | The matplotlib version that last wrote the saved view, e.g. `"3.11.2"`. Informational: the view may contain matplotlib calls (`calls`), and this says which matplotlib they were written for. Writers that don't use matplotlib (MATLAB, Julia) keep the value they read. |

The meaning of the JSON keys is defined by LBD (the "Plot settings" and "Style settings" pages of
the documentation), not by this spec. Readers that don't draw must preserve them as opaque JSON.

**The versions of the saved view and the style.** The views and styles of LBD 3 hold matplotlib's
own settings by matplotlib's names. Each carries its version as a JSON key:

- a view (`spec`): `"lbd_view": 2`;
- a style (`style`, `style_base`, and style files `.lbd.json`): `"lbd_style": 4`.

**The names of a view.** A view of version 2 has these top-level names: `lbd_view`; LBD's data
choices `kind`, `values`, `x`, `y`, `series`, `series_of`, `color`, `index`, `all`, `complex`, `right`,
`select`, `steps`; matplotlib's groups `axes`, `right_axes`, `mappable`, `kwargs`, `lines`, `calls`,
`lbd`, `drawings`; and what the view records, `plugins` (the plugins of LBD Viewer its parts come
from, each with its version, name and homepage, and the title of each part used; a plot type's
also with its fallback, the LBD plot type it is drawn as where the plugin isn't). Their meaning
is LBD's (the "Plot settings" page).

Writers:

- **Every writer stamps the version** on a view or style it writes. A program that sets a view or
  a style without the key gets it added (Python always; MATLAB and Julia on a view or style the
  user sets). A view or style read from the file and written back unchanged keeps what it has.
- **A new view replaces an older one whole**: none of the older view's keys are kept in it.
- **A view a program sets has only the names above**: one with another top-level name is
  refused when it is set, naming that name (and the closest name of the view, if one is close).
- Between views of the new format, keys a writer doesn't know are kept as they are (a newer LBD
  may have written them): a view read from the file and written back keeps them unchanged.

Readers:

- **A `spec` without `"lbd_view"` 2 or more is an older view** (LBD 2 and before). It is not read
  and not merged with anything: the file draws as a file without a saved view, and the reader says
  so in words. It stays in the file until a new view replaces it.
- **A `style` or `style_base` without `"lbd_style"` 4 or more is an older style**: it is not read.
  For an older `style_base`, the preset named by `style_name` draws if there is one, else the
  default style.
- Older views and styles are never converted.

### 1.6 Extra — `/extra` (optional)

Any additional HDF5 content. LBD readers ignore it. Use it for data that does not fit the axes/values model.
It is free space for people and other programs; a plugin's results go in `/plugins` (§1.10).

### 1.7 Measured — `/measured/<value name>` (optional)

Which points of an integer or boolean value were measured, for a value that was filled piece by
piece and not completely (a measurement stopped early). Floating-point and complex values use
`NaN` for "not measured" instead and have no mask.

- A `uint8` dataset with the same shape as `/values/<value name>`: `1` where the point was
  measured, `0` where it was not (the value holds `0` there, which means nothing). A reader
  ignores a mask of another shape, with a warning naming the value.
- Writers usually omit the mask when every point was measured. A writer may also keep a mask that
  is `1` everywhere (a file written while measuring and finished without rewriting it, §7);
  readers treat it as no mask.
- Readers that don't know masks read the value as usual; LBD readers should hide the points
  whose mask is `0`.

### 1.8 Axis groups — `/axes/<group name>/` (since 2.0)

A sweep whose inner points depend on the outer ones (B chosen per A, a different number of B per
A, adaptive or re-centred sweeps, several such levels) is stored as an **axis group**: its axes'
measured points listed together, level by level. Only measured points are stored.

- A group in `/axes`, with attribute `order` (string, must): its axes, outer to inner,
  comma-separated (one or more).
- For each axis X in `order`, a dataset `X`: 1-D numeric, with `unit` and `label` as in §1.2
  (`elements` is not used on a group's axes, nor `role` of files before 3.0; readers ignore them with a warning).
  It holds the coordinates of **level X**'s points:
  - level 1 (the first axis): each distinct coordinate once;
  - every further level: one entry per point of that level, and a dataset `X._parent` (1-D
    integer, same length): for each point, the index (from 0) of the point it belongs to in the
    level above.
- At each level, no two points have the same coordinate and the same parent (readers warn and
  keep both). Points are stored in the order they were first written: readers must not assume
  sorted coordinates or the points of one parent next to each other. A point may have no points
  below it (an (A, B) point with no C).
- Coordinates must not be `NaN` or infinite. A `_parent` index outside the level above, or a
  `_parent` whose length differs from its level's, is an error for readers.
- A value on level *k* (§1.3) has one entry per point of level *k*, in the level's order.

Reading a point: for point *j* of level C, its coordinate is `C[j]`; its (A, B) point is
`p = C._parent[j]`, with B = `B[p]`; its A is `A[B._parent[p]]`.

### 1.9 Labels — `/labels` (optional, since 1.3 / 2.1)

The file's labels, as a library of files shows and edits them (LBD Viewer's Library): a star, a
project, users, tags and a comment. They are stored in the file so that they go wherever the
file goes (a copy, a move to another computer).

| Attribute | Type | Meaning |
|---|---|---|
| `star` | 8-bit integer, `0` or `1` | Starred. |
| `project` | string | The file's project. Absent: none. |
| `users` | JSON string: a list of strings | Who measured or uses the file. |
| `tags` | JSON string: a list of strings | Free tags. |
| `comment` | string | Free text. |
| `written` | string, ISO-8601 in UTC with milliseconds and `Z`, e.g. `2026-11-11T09:30:00.125Z` | When the labels were **set** (not when the file was written): a program that keeps labels elsewhere too compares this time with its own to know which labels are newer. |

- Every attribute is optional; absent means none (`star` absent means not starred).
- A label (project, user, tag) is text; a nested label has parts separated by `/`
  (`"Chip 3/Cooldown 7"`). Writers remove spaces around the slashes and refuse a label with an
  empty part. Lists hold each label once.
- A `/labels` group with no labels but a `written` time records that the labels were removed
  then.
- Writers keep the labels when they save a file again, also to another file. A program changing
  only the labels of an existing file rewrites `/labels` in place, sets `written` to the time of
  the change, and raises `lbd_version` to `1.3` (from 1.0 to 1.2) or `2.1` (from 2.0); a 3.0 file has them already.
- A reader that can't read one attribute (wrong type, not a JSON list of strings) ignores it with
  a warning and reads the others.

### 1.10 Plugins — `/plugins/<plugin-id>/` (optional)

Results that a plugin of LBD Viewer made from the file, kept with it: one group per plugin,
named by the plugin's id (for example `/plugins/lbd-fit`). LBD Viewer writes such a group
when the user confirms it; a plugin never writes the file itself.

| Attribute | Type | Meaning |
|---|---|---|
| `plugin` | string | The plugin's id: the group's name. |
| `version` | string | The version of the plugin that made the results, e.g. `"1.2.0"`. |
| `written` | string, ISO-8601 in UTC with milliseconds and `Z`, e.g. `2026-12-04T09:30:00.125Z` | When the results were written. |
| `from` | JSON string: an object | What made them: the plugin's contribution and its parameters, e.g. `{"contribution": "find-peaks", "parameters": {"height": 0.5}}`. The meaning of its keys is LBD's, not this spec's. |

Below these, the results: attributes (as in `/meta`, §1.4: text, numbers, lists of them),
datasets (arrays, in the dimension order of §2, complex numbers as in §3) and groups holding the
same, named as §4 says. An attribute and a dataset or group of one group don't share a name.

A dataset directly in a plugin's group, or in a group directly below it, that has the attributes of
a value (§1.3: `axes`, `unit`, `label`) is a value over the file's fixed axes, one number per point
of the axes it names (none: a single number). LBD Viewer and the Python module's plotting show it
beside the file's values, named `<plugin-id>/<name>` or `<plugin-id>/<group>/<name>` (e.g. a fit's
parameter over the swept axes); one whose axes aren't fixed axes of the file, or whose shape doesn't
fit them, is left out with a warning. It may also have:

| Attribute | Type | Meaning |
|---|---|---|
| `error_of` | string | It holds the errors (one standard deviation) of the dataset of this name in the same group: drawn as its error bars, not listed as a value of its own. |
| `role` | string | What it is: `result` (the same as no attribute), `summary` (how good the result is, e.g. R²) or `state` (how each point ended: 0 good, 1 to look at, 2 no result, 3 not worked out, e.g. never measured). A program that doesn't know another word treats it as `result`. |

A group directly below the plugin's group holds one set of results that belong together, for example
the fit of one value of the file along one of its axes (the fits along two axes are two groups, e.g.
`S21_along_freq` and `S21_along_power`). Its attributes `label` (text: what it is, e.g. `Fit of S21 along
Frequency: Lorentzian`), `written` and `from` (as above, for this set) say so: a program takes what a group is of
from these, never from its name. Others are the plugin's words about
it (e.g. `model`, `formula`). A program may replace one such group and leave the others as they are. Readers still leave it out when loading the file; the plugin-data function reads it as
any dataset.

- **Readers** loading a file ignore `/plugins` (§6). Each language module reads one plugin's group
  whole when asked, with its plugin-data function (named in its Reference, e.g. Python's
  `lbd.plugin_data`): the attributes, `from` read as an object, the datasets as arrays, the groups
  the same way; nothing when the file has no group of that plugin. A `from` that isn't valid JSON
  is given as its text, with a warning.
- **Writers** keep `/plugins` when they save a dataset read from a file, also to another file, as
  every part they don't know (§6).
- **Not measured data** (§7.1): writing, replacing or removing a plugin's group needs no request
  to change measured data and adds no `edited` entry. A program writing it changes only that
  plugin's group, and replaces it whole, or one group directly below it.
- **No format version of its own:** `/plugins` is optional content that every reader already
  ignores, so a file with it keeps the version the rest of its content needs (§6).

---

## 2. Dimension order

HDF5 stores N-D arrays in row-major (C) order. Some languages are row-major (Python/NumPy, C), others column-major (MATLAB, Julia, Fortran, R). To make the same logical array look the same in every language:

- The **logical order** of dimensions is the order in which they appear in the HDF5 dataspace (= NumPy `shape`).
- The `axes` attribute lists axes in logical order.
- **Row-major** implementations (e.g. Python) write and read arrays as-is.
- **Column-major** implementations (e.g. MATLAB, Julia) reverse the dimension order (`permutedims(A, ndims:-1:1)`) before writing, and reverse it back after reading.

Result: a 2-D value with `axes = "power,freq"`, 11 powers and 401 frequencies, is `(11, 401)` in Python, `11×401` in MATLAB and `11×401` in Julia, with `A[i, j]` / `A(i, j)` meaning power *i*, frequency *j* everywhere.

The same rule applies to numeric arrays stored in `/meta`. A level of an axis group (§1.3, §1.8)
is one dimension, like an axis; its `_parent` indices count from 0 in every language's file, and
implementations that count from 1 convert them when reading and writing.

---

## 3. Data types

| Logical type | HDF5 storage |
|---|---|
| float32 / float64 | IEEE little-endian float |
| int8 … int64, uint8 … uint64 | little-endian integers |
| complex64 / complex128 | compound `{ r: float32, i: float32 }` / `{ r: float64, i: float64 }`, members in that order. This is the native convention of h5py and HDF5.jl. |
| bool | `uint8` with values 0/1, and attribute `lbd_bool = 1` on the dataset. Readers convert back to boolean, and refuse `lbd_bool` on a dataset that isn't `uint8` (reading `0, 1, 2` as `false, true, true` would be wrong data). |
| string | variable-length UTF-8. Readers must also accept fixed-length or ASCII strings. |

- Missing numeric values are `NaN` (floating point and complex); for integers and booleans, the
  `/measured` mask says which points are missing (§1.7).
- Values and axes must not be string datasets.

Writers choose the type automatically from the input ("auto"): the input's numeric type is kept, complex input becomes the complex compound type, and boolean input becomes `uint8` + `lbd_bool`. The user may force a specific type.

---

## 4. Names

- Axis and value names must match `^[A-Za-z][A-Za-z0-9_]{0,62}$`, so they are valid identifiers in common programming languages.
- Names are case-sensitive.
- The order of values and axes is not part of the format: HDF5 groups promise no order, and readers list the members of `/axes` and `/values` by name, whatever order they were written in. Anything that needs "the first value" (e.g. the default plot without a saved `spec`) takes the first by name. The dimension order of a value is defined only by its `axes` attribute.
- An axis and a value must not share a name. Since 2.0 the same holds for groups: fixed axes,
  groups, the axes in groups and values all have different names, and a group's name follows
  the same rule. The datasets `X._parent` contain a `.`, which no name may, so they can't clash.
- Meta keys should follow the same rule. Readers must accept any HDF5 attribute name in `/meta`.

---

## 5. Compression

Writers may store datasets chunked and gzip-compressed. Readers must handle this transparently, which all HDF5 libraries do.

---

## 6. Versioning and compatibility

- `lbd_version` is `"<major>.<minor>"`.
- A **minor** bump only adds optional content. A reader for `1.x` must read any `1.y` file, ignoring what it does not understand, and should warn when `y > x`.
- A **major** bump may break compatibility. A reader must refuse a file whose major version is newer than it supports, with an error telling the user to update.
- Readers must ignore unknown attributes, groups and datasets anywhere in the file. Writers
  that save a dataset read from a file keep them: `/extra`, groups and attributes they don't
  know, copied back as they were (also when saving to another file).
- **Broken files.** A reader refuses a file it can't read correctly, with a message naming the
  file and the part (`/axes` or `/values` missing, an axis or `_parent` of the wrong type or
  shape, a value that isn't a dataset, an invalid name), and says what a damaged file is
  ("damaged or incomplete: it ends early") rather than the HDF5 library's text alone. It never
  returns wrong data without a word. `tests/crosslang/broken.py` in LBD's repository lists such
  files and what every reader does with each.
- **Writers write the lowest version their content needs**: `"3.0"` for a file with a data point
  of a shape (§1.3); otherwise `"1.2"` for a file without an axis group or labels, `"1.3"` with
  labels, `"2.0"` with an axis group, `"2.1"` with both, and `"1.4"` / `"2.2"` with a value's
  `categories` (with or without labels). Readers of 1.x keep reading every file without a group or
  a data point of a shape, and older readers ignore the labels and categories (showing numbers).
- A reader that supports 3.x reads every 1.x and 2.x file (and one for 2.x every 1.x file). It
  warns for a minor version newer than it knows within that major (1.5, 2.3, 3.1 or later).
- Version history: **1.1** added the root `id` and `parent_id`; **1.2** added an axis's
  `elements`, data points with a shape (as `role="point"` axes), the `/measured` masks (§1.7) and
  files being written (§7); **2.0** added axis groups (§1.8, and dimensions on them in §1.3).
  Readers of 1.x refuse 2.0 files with "please update". **1.3** and **2.1** added the labels
  (§1.9). **3.0** stores a data point's shape on its value (§1.3: `point_shape`,
  `point_elements`, `point_labels`) instead of as axes; readers of 2.x refuse 3.0 files with
  "please update". **1.4**, **2.2** and **3.0** have a value's `categories` (§1.3). A plugin's results
  (`/plugins`, §1.10, LBD 3.2) came without a version: readers of every version ignore them.

---

## 7. Files being written

A program may write a file while it measures, so that the data so far can be read at any time
and a crash loses at most the last moments. Such a file is not yet an LBD file; it becomes one
when complete.

- It is named `<name>.lbd.writing` and is written in HDF5's single-writer / multiple-reader
  (SWMR) mode, which needs the HDF5 1.10 file format. Writers use exactly that format (HDF5's
  library version bounds 1.10 to 1.10), not the newest their HDF5 knows, so every HDF5 since
  1.10 can read the file. When complete, the writer closes it and renames it to `<name>.lbd`;
  the content is not copied (unless it finishes on a copy, below).
- While written: values may hold `NaN` (or a `0` mask, §1.7) where nothing was measured yet, and
  an axis whose length isn't known in advance (a log, "until stopped") may be shorter than it
  will be, together with the values on it. Every value on such an axis has it as its first axis.
- The levels of an axis group (§1.8) grow as points are measured, and every value on a level
  grows with it, along that dimension (wherever it is in the value's `axes`). Readers take each
  level as the points that are complete: up to the shortest of `X` and `X._parent`, and only up
  to the first point whose parent isn't there yet; each value is cut to its levels' lengths.
- **The guard.** For the whole time it writes, the writer holds an exclusive operating-system
  lock on one byte at offset 2^40 of the file (length 1; beyond any data, so no read is blocked).
  The lock disappears with the writing process, so it tells the two cases apart:
  held → **measuring**; not held → **stopped** (the writer crashed or was stopped before
  finishing). A stopped file holds everything written before the last flush and is made into
  an LBD file by copying its content into `<name>.lbd` (**recovering** it, below).
- Readers open a `.lbd.writing` file in SWMR read mode with HDF5 file locking turned off, read
  what they need and close it again; they must not keep it open or write to it. SWMR lets a
  writer add data to datasets that exist, nothing else: so the writer writes the description,
  metadata, `/plot` and labels at the start, and a writer whose program changed one of them
  after the start rewrites it when it finishes, outside SWMR, just before the rename. A writer
  with nothing changed since the start skips that step (and keeps complete masks, §1.7). A
  reader that fails to read the file during that step should read it again a moment later (or
  find it finished, renamed to `<name>.lbd`).
- **Finishing on a copy** (optional, the writer's choice; LBD's writers: `finish_on_copy`,
  off by default). HDF5 has no journal: a writer killed while HDF5 rewrites the file's
  structure outside SWMR can leave a file no HDF5 can read. To rule that out, the writer copies
  `<name>.lbd.writing` to `<name>.lbd.finishing`, rewrites the copy, checks that it reads,
  makes it durable (§7.1), renames it to `<name>.lbd`, then removes the `.writing` file and its
  heartbeat. A `.finishing` file left behind is not an LBD file; the `.writing` file beside it is
  the measurement. Other programs
  opening it in the ordinary way are refused by HDF5 while it is written; this does not
  disturb the writer.
- **Recovering a stopped file.** A program recovering it reads it as a reader does and saves
  everything into `<name>.lbd` (or another free name), keeping the file's `id` and its `writer`
  (the program that measured) and naming itself in `recovered_by` (§1.1), then removes the
  `.writing` file and its heartbeat. Two cases need more:
  - *Stopped while it was finished.* While the writer rewrites the description outside SWMR,
    HDF5 marks the file as open for writing in its superblock (version 3: the file-consistency
    flags, byte 11, hold `0x01` without `0x04`). A writer stopped then leaves the mark, and HDF5
    refuses to open the file, also in SWMR read mode; the data is intact. A program recovering
    a stopped file clears the mark first, as HDF5's `h5clear -s` does: byte 11 set to `0`, and
    the superblock's checksum (the 4 bytes after it: Jenkins' lookup3 `hashlittle`, initial
    value 0, over the superblock's bytes before the checksum) written again. It repairs a copy
    when it keeps the `.writing` file. Readers that meet such a file say that it was being
    finished when its program stopped, and how to recover it.
  - *Measured on another computer.* When the heartbeat (below) names another computer, or names
    no computer, the measurement may still run there: a program can't tell from here, because a
    sync tool may deliver the heartbeat late and clocks differ. The program keeps the `.writing`
    file (and its heartbeat) and makes a copy, `<name> (recovered).lbd`, saying why; a writer
    asked to replace it refuses. Only the computer that measured (the heartbeat names it, and the
    guard isn't held) removes it. Code never judges this by the heartbeat file's modification
    time.
  - A stopped file with a growing axis that has no point yet holds nothing measured: there is
    nothing to recover, and the program says so (the file can be deleted).
- **The heartbeat** (optional; LBD's writers write it). The guard is seen only on the writer's
  computer. So that other computers (e.g. through a sync tool) can tell a running measurement
  from a stopped one, the writer keeps a small UTF-8 JSON file `<name>.lbd.live` beside the
  file being written, rewritten whole (a new file replacing the old one) at least every
  `beat_every` seconds even when nothing new was measured, and removed when the file is
  finished:

  ```json
  {"lbd_live": 1, "computer": "LAB-PC", "process": 4120, "program": "python lbd 2.0.0",
   "started": "2026-11-03T10:00:05+08:00", "updated": "2026-11-03T10:12:35+08:00",
   "beat_every": 30, "longest_gap": 31.2,
   "values": {"S21": {"points": 47069, "total": 180090, "per_write": 2001, "rate": 64.1,
                      "axes": [{"name": "power", "index": 23, "length": 90, "step_seconds": 31.2}]}}}
  ```

  Per value: `points` measured so far (each counted once), `total` (`null` when it isn't known in
  advance: a growing axis, an axis group), `per_write` (points given at once), `rate` (points
  per second lately, or `null`), and for each axis written one position at a time its last
  `index`, `length` and `step_seconds` (the average time between its steps, or `null`). A
  reader judges whether the writer is alive by when **it** saw the file change, never by
  comparing `updated` with its own clock (two computers' clocks differ). The file is not part
  of the LBD file; readers that don't know it ignore it.

### 7.1 Changing a finished file

- **A new file is durable before it replaces another.** A program that writes a file under a
  temporary name and renames it over an existing one (saving, recovering, finishing on a copy,
  changing a copy and swapping it in) forces the new file to the disk first (`fsync`; on macOS
  `F_FULLFSYNC`), and on macOS and Linux forces the folder after the rename. A power cut then
  leaves the old file or the new one, both whole. A program that changes a file in place forces
  it to the disk after closing it.
- **A change is made completely, or not at all.** HDF5 changes a file in many places, one after another; a full disk, a
  stopped program or a power cut between two of them can leave a file that nothing opens. So a program that changes a
  finished file (its labels, saved view, metadata, `id`, a plugin's results) makes the change on a copy that then takes the file's
  place (as above), or keeps the old bytes of every place it will change outside the file, durably, before it touches the first,
  and puts them back after a stop. Such a record is never put beside the data, and is used only on a file whose
  bytes are those it was made for. A program that can't do either for a file (too large for a copy, and HDF5 writes into it
  directly) first checks that the disk has room, and its documentation says that a stop at that moment can damage the
  file. This is the case for a file opened to be changed over a longer time (`open` with `mode="r+"`).
- **Nothing that changed meanwhile is replaced.** A program that replaces a file with a changed
  copy checks, just before the rename, that the file is still the version it copied; if not, it
  doesn't replace it. A program that saves a whole dataset back to the file it was read from,
  when that file changed since (its size, or its modification time and its content), saves to
  the next free name instead (`<name> (2).lbd`) and says why: both are kept.
- **Measured data is changed only on request.** A writer changes a finished file's measured data
  only when its caller asked for it explicitly (the `overwrite` option of the language modules):
  when saving over an existing file, or when writing into a file opened to be changed. Measured
  data is: the axes (their coordinates, units and `elements`, a group's `order` and `._parent`),
  each value's `axes`, unit, type, `categories` and data point (`point_shape`,
  `point_elements`), and every **measured** point of a value (§1.7: not `NaN`, and not `0` in its
  mask). Not counted, so allowed without the request: filling points not measured yet, adding a
  value, adding points to an axis after its old ones (the points already there, and their data,
  unchanged; an axis's `elements` may gain names with them), and changing the title, description,
  metadata (§1.4), display names (`label`), saved view (§1.5), labels (§1.9) and a plugin's
  results (§1.10). A writer
  compares the file it would put in place with the existing one, as a reader sees both, and refuses with a message naming what would change and
  the two ways out (a new name, or the request). When it changes measured data on request, it
  appends an entry to `edited` (§1.1). Replacing a file with a new measurement (a Writer told to
  replace one, §7) is not an edit and starts no `edited` list.
- **Repairing a finished file.** HDF5 marks a file in the newer superblock formats (2 and 3) as
  open for writing while any program has it open to write (the mark of §7). A program stopped
  then leaves the mark on a finished `<name>.lbd`, and HDF5 refuses the file; the data is most
  likely intact. Readers that meet such a file say so and name the repair. A program repairing
  it copies the file, clears the mark on the copy (as for a stopped `.writing` file), checks
  that the copy reads, and puts it in the file's place (durably, as above). It refuses while a
  program still has the file open, or when the file changed during the repair. Viewing a file
  never repairs it: only an explicit action does.

---

## 8. Minimal example (as seen by `h5dump`-style listing)

```
/                         lbd_format="LBD" lbd_version="1.2" title="Resonator power sweep"
                          description="" created="2026-10-13T16:09:00+08:00" writer="python lbd 2.0.0"
                          id="0199dc2a-4b7e-7f30-8a41-5c6d7e8f9a0b"
/axes/power   float64[11]       unit="dBm" label="Power"
/axes/freq    float64[401]      unit="Hz"  label="Frequency"
/values/S21   {r,i}float64[11,401]  unit="" label="S21" axes="power,freq"
/meta                     T_mK=12  sample="R7"
/meta/vna                 ifbw_Hz=1000.0 averages=4
/plot                     spec='{"kind":"heatmap","values":["S21"],"complex":"db"}'
```

The same file with labels (format 1.3):

```
/                         lbd_format="LBD" lbd_version="1.3" …
/labels                   star=1 project="Chip 3/Cooldown 7" users='["Ana"]'
                          tags='["calibration"]' comment="" written="2026-11-11T09:30:00.125Z"
```

A file with named positions (format 1.2):

```
/axes/state         int64[2]     unit="" label="Prepared state" elements=["ground","excited"]
/axes/amp           float64[21]  unit="V" label="Drive"
/values/P1          float64[2,21]    unit="" label="P1" axes="state,amp"
```

A vector and a matrix per data point (format 3.0): only what was swept is an axis.

```
/                   lbd_version="3.0" …
/axes/amp           float64[21]  unit="V" label="Drive"
/values/bloch       float64[21,3]    unit="" label="Bloch vector" axes="amp"
                                     point_shape=[3] point_elements='[["x", "y", "z"]]'
/values/cov         float64[21,2,2]  unit="V^2" label="Covariance" axes="amp"
                                     point_shape=[2, 2] point_elements='[["I", "Q"], ["I", "Q"]]'
                                     point_labels='["row", "column"]'
```

The same Bloch vector as files of 1.2 – 2.1 stored it (still read, never written):

```
/axes/bloch_dim1    int64[3]     unit="" label="bloch" role="point" elements=["x","y","z"]
/values/bloch       float64[21,3]    axes="amp,bloch_dim1"
```

A variable sweep (format 2.0): A from [1, 2, 3]; for each A, B in `0 … A−1`; for each (A, B), C in
`0 … B−1`; f measured once per (A, B) point, g once per (A, B, C) point:

```
/                   lbd_version="2.0" …
/axes/ABC/          order="A,B,C"
/axes/ABC/A         int64[3]   = [1, 2, 3]              ← level 1: each A once
/axes/ABC/B         int64[6]   = [0, 0, 1, 0, 1, 2]     ← level 2: each (A, B) point
/axes/ABC/B._parent int64[6]   = [0, 1, 1, 2, 2, 2]     ←   its A (index into level 1)
/axes/ABC/C         int64[4]   = [0, 0, 0, 1]           ← level 3: each (A, B, C) point
/axes/ABC/C._parent int64[4]   = [2, 4, 5, 5]           ←   its (A, B) point (index into level 2)
/values/f           float64[6]   axes="A,B"             ← level 2 (also the points with no C)
/values/g           float64[4]   axes="A,B,C"           ← level 3
```

`g[3]`: `C[3]` = 1, `C._parent[3]` = 5 → B = `B[5]` = 2, `B._parent[5]` = 2 → A = `A[2]` = 3: the
point (3, 2, 1); its f is `f[5]`.

A group together with a fixed axis and a data point of shape (2, 2) (format 3.0): B chosen per A,
a spectrum over a fixed `freq` at each (A, B) point, and a 2 × 2 matrix per point:

```
/axes/AB/           order="A,B"
/axes/AB/A          float64[3]   = [1, 2, 3]
/axes/AB/B          float64[6]   = [10, 10, 20, 15, 25, 35]
/axes/AB/B._parent  int64[6]     = [0, 1, 1, 2, 2, 2]
/axes/freq          float64[401]                        ← a fixed axis
/values/S           float64[6,401]   axes="A,B,freq"            ← (A, B) points × freq
/values/cov         float64[6,2,2]   axes="A,B" point_shape=[2, 2]
                                     point_elements='[["I", "Q"], ["I", "Q"]]'  ← (A, B) points, then the matrix
```

<!-- --8<-- [end:body] -->
