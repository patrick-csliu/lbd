1. *Open it for changing* (`"r+"`): set metadata and a saved view, then `save` with no name
   writes them into the file. The data is not rewritten, so this is quick even for a large file.
2. *The saved view* is what LBD Viewer and `lp.plot` draw when the file is opened: the same
   [plot settings](../../styles/plot-settings.md) the viewer saves.
3. *Labels* (star, project, users, tags, comment) are changed by `set_labels` directly in the
   file; the Library shows them. Tags are added to those there.
4. *Check* with `info` and `labels`: they read the description only.
