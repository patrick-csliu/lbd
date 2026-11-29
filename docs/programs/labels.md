# Labels in the file

Give a file its labels from your program: a star, a project, users, tags and a comment, as LBD
Viewer's Library shows them. They are stored in the file itself, so they go wherever the file is
copied or moved, also to a computer without LBD Viewer.

## On a dataset

=== "Python"

    ```python
    import lbd

    d = lbd.load("signal.lbd")
    d.labels.star = True
    d.labels.project = "Project A/Run 7"          # a nested label: parts separated by /
    d.labels.users.add("Ana")
    d.add_tags("calibration", "first try")
    d.labels = {"project": "Project A/Run 7", "tags": ["calibration"]}   # or all at once
    d.save("signal.lbd")
    ```

=== "MATLAB"

    ```matlab
    d = lbd.load("signal.lbd");
    d.Labels.Star = true;
    d.Labels.Project = "Project A/Run 7";         % a nested label: parts separated by /
    d.Labels.Users(end+1) = "Ana";
    d.addTags(["calibration" "first try"]);
    d.Labels = struct("Project", "Project A/Run 7", "Tags", "calibration");   % or all at once
    d.save("signal.lbd");
    ```

=== "Julia"

    ```julia
    using LBD

    d = LBD.load("signal.lbd")
    d.labels.star = true
    d.labels.project = "Project A/Run 7"          # a nested label: parts separated by /
    push!(d.labels.users, "Ana")
    add_tags!(d, "calibration", "first try")
    d.labels = (project="Project A/Run 7", tags=["calibration"])   # or all at once
    LBD.save("signal.lbd", d)
    ```

- Each label is checked when it is set (text, no empty part), so a mistake shows before the
  measurement starts. `written` says when they were last set (UTC).
- No project is `None` in Python, `""` in MATLAB, `nothing` in Julia.
- A [Writer](../getting-started/writing-while-measuring.md#good-to-know) takes labels the same
  way: set before the first write, they are in the file from the start.
- A file with labels is format 1.3; LBD older than 2.0 reads it and ignores the labels.

## On an existing file, without rewriting its data

=== "Python"

    ```python
    import lbd

    lbd.set_labels("signal.lbd", tags=["checked"], star=True)    # tags and users are added
    lbd.set_labels("signal.lbd", tags=["final"], replace=True)  # ... or replaced
    lbd.remove_labels("signal.lbd", tags=["checked"])
    print(lbd.labels("signal.lbd"))                             # None if it has none
    ```

=== "MATLAB"

    ```matlab
    lbd.setLabels("signal.lbd", Tags="checked", Star=true);     % tags and users are added
    lbd.setLabels("signal.lbd", Tags="final", Replace=true);    % ... or replaced
    lbd.removeLabels("signal.lbd", Tags="checked");
    L = lbd.labels("signal.lbd");                               % every field empty if it has none
    disp(L.Tags)
    ```

=== "Julia"

    ```julia
    using LBD

    LBD.set_labels("signal.lbd"; tags=["checked"], star=true)    # tags and users are added
    LBD.set_labels("signal.lbd"; tags=["final"], replace=true)  # ... or replaced
    LBD.remove_labels("signal.lbd"; tags=["checked"])
    println(LBD.labels("signal.lbd"))                           # nothing if it has none
    ```

Only what you give changes. A label the file doesn't have is ignored by remove. These read and
change only the file's description, not its data.

## Labels changed in LBD Viewer

When LBD Viewer's Library edits a file's labels, it writes them into the file too, a moment
later; your programs read them as above. If a program and the Library change the same label, the
later change wins. A program killed while it writes a label can leave the file marked "open for
writing": see [repairing it](../getting-started/writing-while-measuring.md#a-finished-file-that-hdf5-still-marks-as-open).

## Next

[Writing while measuring](../getting-started/writing-while-measuring.md): write the file point
by point while you measure.
