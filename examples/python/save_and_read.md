1. *Axes and a value.* Each axis is one swept quantity with its unit; the value names its axes in
   order (rows: voltage, columns: frequency). Store base units (Hz, V): plots choose the prefix.
2. *Metadata.* Settings go into the file's metadata: numbers, text, lists and nested groups,
   which become groups in the file. See [Concepts](../../getting-started/concepts.md).
3. *Save.* One `.lbd` file, written whole or not at all; every language and LBD Viewer read it.
4. *Read the header.* `info` reads names, shapes, units and metadata without the data: fast,
   even for large files.
5. *Read it all.* `load` reads the data too. Indices count from 0 in Python and from 1 in MATLAB
   and Julia; the dimensions are in the same order in every language.
