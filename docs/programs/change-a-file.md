# Change a file

Change an existing `.lbd` file from your program: its metadata, its saved view and style, or its
data in place. Labels have [their own page](labels.md).

## Load, change, save

=== "Python"

    ```python
    import lbd

    d = lbd.load("signal.lbd")
    d.meta["note"] = "checked 2026-10-14"
    d.save("signal.lbd")
    ```

=== "MATLAB"

    ```matlab
    d = lbd.load("signal.lbd");
    d.Meta.note = "checked 2026-10-14";
    d.save("signal.lbd");
    ```

=== "Julia"

    ```julia
    using LBD

    d = LBD.load("signal.lbd")
    d.meta["note"] = "checked 2026-10-14"
    LBD.save("signal.lbd", d)
    ```

The file keeps its [id](../getting-started/concepts.md#the-id), its created time and everything
LBD doesn't know. If another program changed it meanwhile, both are kept
([Saving](save-and-read.md#saving)). For a file too large to load, change it in place with
[`open(..., mode="r+")`](../getting-started/large-files.md#changing-an-opened-file-moder).

## The saved view: plot settings and style

A file can carry its own [plot settings](../styles/plot-settings.md) and style, so it opens the
same way everywhere, in LBD Viewer and in `lbd.plot`. The style is saved *whole* with the data:
[The style inside a data file](../styles/files-and-export.md#the-style-inside-a-data-file).

=== "Python"

    ```python
    import lbd

    d = lbd.load("signal.lbd")
    d.plot = {"kind": "heatmap", "values": ["signal"], "complex": "db"}
    d.set_style("thesis")                          # a preset or a .lbd.json file, saved whole
    d.style = {"figure": {"height_mm": 70}}        # this file's own changes, drawn on top
    d.save("signal.lbd")
    ```

=== "MATLAB"

    ```matlab
    d = lbd.load("signal.lbd");
    d.Plot = struct("kind", "heatmap", "values", {{"signal"}}, "complex", "db");
    d.setStyle("thesis.lbd.json");                 % a style file, saved whole
    d.Style = struct("figure", struct("height_mm", 70));   % this file's own changes, drawn on top
    d.save("signal.lbd");
    ```

    Note the double braces in `{{"signal"}}`: `struct` needs them to store a cell array in a
    field. Presets are kept by LBD Viewer and Python; MATLAB takes style files.

=== "Julia"

    ```julia
    using LBD

    d = LBD.load("signal.lbd")
    d.plot = Dict{String,Any}("kind" => "heatmap", "values" => ["signal"], "complex" => "db")
    set_style!(d, "thesis.lbd.json")               # a style file, saved whole
    d.style = Dict{String,Any}("figure" => Dict{String,Any}("height_mm" => 70))   # own changes on top
    LBD.save("signal.lbd", d)
    ```

    Presets are kept by LBD Viewer and Python; Julia takes style files.

- The settings are checked when they are set; an unknown one is refused with the valid choices.
- When a saved view or style is written from Python or LBD Viewer, the file also records the
  installed matplotlib version (`matplotlib` after loading, e.g. `"3.11.2"`), because a view's
  [annotations](../styles/plot-settings.md#annotations) are matplotlib calls. Every language keeps
  it when saving.
- A saved view can hold settings that a newer LBD added and this one doesn't know. They are read
  with a warning, not used, and written back unchanged whenever the file is saved, so an older LBD
  never removes what a newer one saved. Removing the saved view (setting it to none) removes them
  too.

## Only the saved view, without rewriting the data

=== "Python"

    ```python
    import lbd

    lbd.set_plot("signal.lbd", spec={"kind": "heatmap", "values": ["signal"], "complex": "db"})
    lbd.set_plot("signal.lbd", style={"quantities": {"signal.db": {"vmin": -30, "vmax": 0}}})
    lbd.set_plot("signal.lbd", spec=None, style=None, style_name=None)   # remove everything
    ```

    It is what LBD Viewer's **Save view** button uses.

=== "MATLAB"

    No `set_plot`: load the file, change `Plot` or `Style`, and save it, as above.

=== "Julia"

    No `set_plot`: load the file, change `d.plot` or `d.style`, and save it, as above.

## Next

[Labels in the file](labels.md): a star, a project, users, tags and a comment, from your program.
