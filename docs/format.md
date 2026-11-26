# File format (LBD v1)

The specification of the `.lbd` file: its exact HDF5 layout, for implementing LBD in a new
language or reading files with plain HDF5 tools. For a plain-language introduction, see
[Concepts](getting-started/concepts.md).

An `.lbd` file *is a plain HDF5 file*: every HDF5 tool (HDFView, `h5dump`, h5py, MATLAB
`h5info`, HDF5.jl) can open it. LBD adds a fixed layout and a few conventions on top, so the
file is written and read identically from any programming language with an LBD module, and
viewed with LBD Viewer. The keywords *must*, *should* and *may* follow RFC 2119. The same text is
in `spec/LBD-v1.md` in the repository.

--8<-- "spec/LBD-v1.md:body"
