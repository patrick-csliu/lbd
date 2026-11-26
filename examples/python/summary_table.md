1. *The files* stand for a folder of measurements, each with its settings in the metadata.
2. *Loop over the folder* and read each file with `info`: the header only (title, metadata,
   shapes, units), so a thousand files take seconds.
3. *One row per file.* Take what you need from the metadata and the shapes. Read a value's data
   (`load`) only for a result computed from it.

Without code, LBD Viewer's Library finds files by their metadata: searching `meta.sample:A`
lists those of sample A ([Searching the Library](../../viewer/search.md)).
