# Writing while measuring: LBD.Writer (spec §7, "Files being written").
#
# The Writer writes `name.lbd.writing` in HDF5's single-writer / multiple-reader (SWMR) mode, so
# LBD readers can show the data while it is measured, and holds the guard: an exclusive lock on
# one byte at offset 2^40 of the file, for as long as it writes. The lock disappears with the
# process, so `writing_status` tells "measuring" (held) from "stopped" (a crash, an error, a
# script ended without closing; `recover` turns such a file into an `.lbd` file). At the finish
# the file is closed and renamed to `name.lbd`.

const GUARD_OFFSET = Int64(2)^40   # the guard's byte: far beyond any data, so no read is blocked
const FINISH_WAIT = 10.0           # seconds the finish waits for a program holding the file (Windows)

"""
    LBD.Writer(path; title="", description="", created=nothing, flush_every=0.5, force_every=2.0, mode="x")

Write a file while measuring: readers see the data as it comes, and a crash loses at most the
last moments. Build it like a `Dataset` (`add_axis!`, `add_value!` without data, `w.meta`), then
`write!` each point, trace or map as it is measured. It writes `path * ".writing"`; `close`
makes it `path`. Use it as `Writer(path) do w … end` (like `open`), which closes it, or leaves the
`.writing` file when the block throws:

```julia
LBD.Writer("sweep.lbd"; title="Resonator power sweep") do w
    add_axis!(w, "power", p; unit="dBm")
    add_axis!(w, "freq", f; unit="Hz")
    add_value!(w, "S21"; axes=["power", "freq"], dtype=ComplexF64)
    for i in eachindex(p)
        write!(w; power=i, S21=measure(p[i]))
    end
end
```

`mode`, as for `open`: `"x"` (the default) refuses a name that exists (`name.lbd`, or a
`name.lbd.writing` left by an earlier measurement); `"w"` replaces them: a stopped `.writing`
file with its heartbeat `name.lbd.live` is removed when the new file is created, the finished file
is replaced only when the new one is finished (until then it stays as it was).
Even with `"w"`, a file that may be measured now is refused: its writer holds it on this
computer, or its heartbeat names another computer (or none).

The finish. What is given before the first `write!` (title, description, meta, the saved view,
labels) goes into the file at the start; then `close` only renames it, and nothing at the finish
can break the file. What is set after the first `write!` is written when the Writer finishes,
outside SWMR: HDF5 has no journal, so a kill in that moment (about 0.2 s) can leave the file
unreadable. `finish_on_copy=true` does that step on a copy (`name.lbd.finishing`), checked and
forced to the disk before it becomes `name.lbd`, so a kill at any moment leaves a readable file;
it costs one copy of the file (and the room for it: refused, with the numbers, when the disk has
too little).

Saving a whole dataset at the end with `LBD.save` stays the simple way when nobody needs to
look while it is measured.
"""
mutable struct Writer
    path::String                  # the finished file
    writing_path::String          # the file while written
    d::Dataset                    # the description and the checks
    flush_every::Float64
    force_every::Float64
    file::Union{HDF5.File,Nothing}
    guard::Union{IOStream,Nothing}
    pending::Vector{Any}
    last_flush::Float64
    last_force::Float64
    timer::Union{Timer,Nothing}
    beat::Union{Heartbeat,Nothing}        # the heartbeat file name.lbd.live (live.jl)
    beat_timer::Union{Timer,Nothing}      # rewrites it on time, also between writes
    failure::Any                  # an exception from writing to the file
    state::Symbol                 # :new, :writing, :finished, :stopped
    lock::ReentrantLock
    mode::String                  # "x": refuse an existing file; "w": replace it (not one being measured)
    finish_on_copy::Bool          # finish a copy, name.lbd.finishing (see the docstring)
    at_start::String              # the description as written at the start (`described`)
end

const OWN_WRITERS = Dict{String,Writer}()      # files written by this process
own_key(path) = (p = abspath(path); Sys.iswindows() ? lowercase(p) : p)
own_writer(path) = get(OWN_WRITERS, own_key(path), nothing)

# ---- who has a file open; network shares (for messages only) ------------------------------

"""The programs that have `path` open, as text ("" if unknown): on Windows from the Restart
Manager (what Explorer uses for "the file is open in …"), elsewhere from `lsof`. Only for a
better message: never fails."""
function who_has_open(path::AbstractString)::String
    try
        Sys.iswindows() && return restart_manager(path)
        out = read(pipeline(ignorestatus(`lsof -Fc $path`); stderr=devnull), String)
        return join(sort(unique(l[2:end] for l in split(out, '\n') if startswith(l, "c"))), ", ")
    catch
        return ""
    end
end

# RM_PROCESS_INFO: RM_UNIQUE_PROCESS (pid, start time: 12 bytes), strAppName (256 UTF-16),
# strServiceShortName (64), ApplicationType, AppStatus, TSSessionId, bRestartable: 668 bytes.
const RM_INFO_BYTES = 668

function restart_manager(path::AbstractString)::String
    session, key = Ref{UInt32}(0), zeros(UInt16, 64)
    ccall((:RmStartSession, "rstrtmgr"), stdcall, UInt32, (Ref{UInt32}, UInt32, Ptr{UInt16}), session, 0, key) == 0 ||
        return ""
    try
        name = vcat(transcode(UInt16, String(abspath(path))), UInt16(0))
        GC.@preserve name begin
            files = [pointer(name)]
            ccall((:RmRegisterResources, "rstrtmgr"), stdcall, UInt32,
                  (UInt32, UInt32, Ptr{Ptr{UInt16}}, UInt32, Ptr{Cvoid}, UInt32, Ptr{Cvoid}),
                  session[], 1, files, 0, C_NULL, 0, C_NULL)
        end
        needed, count, reason = Ref{UInt32}(0), Ref{UInt32}(0), Ref{UInt32}(0)
        ccall((:RmGetList, "rstrtmgr"), stdcall, UInt32, (UInt32, Ref{UInt32}, Ref{UInt32}, Ptr{UInt8}, Ref{UInt32}),
              session[], needed, count, C_NULL, reason)
        needed[] == 0 && return ""
        infos = zeros(UInt8, RM_INFO_BYTES * needed[])
        count[] = needed[]
        ccall((:RmGetList, "rstrtmgr"), stdcall, UInt32, (UInt32, Ref{UInt32}, Ref{UInt32}, Ptr{UInt8}, Ref{UInt32}),
              session[], needed, count, infos, reason) == 0 || return ""
        names = String[]
        for i in 0:count[]-1
            at = i * RM_INFO_BYTES
            pid = reinterpret(UInt32, infos[at+1:at+4])[1]
            pid == getpid() && continue
            app = reinterpret(UInt16, infos[at+13:at+12+512])
            push!(names, "$(transcode(String, app[1:something(findfirst(==(0), app), length(app) + 1) - 1])) (process $pid)")
        end
        return join(names, ", ")
    finally
        ccall((:RmEndSession, "rstrtmgr"), stdcall, UInt32, (UInt32,), session[])
    end
end

# As LBD Viewer's library_watch.NETWORK_FILE_SYSTEMS.
const NETWORK_FILE_SYSTEMS = Set(["nfs", "nfs4", "cifs", "smb3", "smbfs", "afpfs", "webdav", "davfs", "fuse.davfs2",
    "sshfs", "fuse.sshfs", "afs", "9p", "ncpfs", "ceph", "fuse.ceph", "glusterfs", "fuse.glusterfs", "lustre",
    "fuse.rclone"])

"""
Whether `folder` is on a network share: on Windows a UNC path or a remote drive; on Linux and
macOS a mount of a network file system (NFS, SMB, …; the list LBD Viewer uses). Only for a
warning: never fails (unknown: false). `mounts`: the mount table (mount point => file system),
given by the tests.
"""
function on_network_share(folder::AbstractString, mounts=nothing)::Bool
    try
        if Sys.iswindows() && mounts === nothing
            p = abspath(folder)
            startswith(p, "\\\\") && return true
            root = vcat(transcode(UInt16, p[1:3]), UInt16(0))
            return ccall((:GetDriveTypeW, "kernel32"), stdcall, UInt32, (Ptr{UInt16},), root) == 4    # DRIVE_REMOTE
        end
        p = startswith(folder, "/") ? String(folder) : abspath(folder)
        best, fs = "", ""
        for (point, kind) in (mounts === nothing ? mount_table() : mounts)
            inside = point == "/" || p == point || startswith(p, rstrip(point, '/') * "/")
            if inside && length(point) > length(best)
                best, fs = point, lowercase(kind)
            end
        end
        return fs in NETWORK_FILE_SYSTEMS
    catch
        return false
    end
end

# (mount point, file system) of every mount: /proc/mounts on Linux, `mount` on macOS.
function mount_table()
    mounts = Pair{String,String}[]
    if Sys.isapple()
        for line in eachline(`/sbin/mount`)       # "//user@nas/share on /Volumes/share (smbfs, …)"
            (occursin(" on ", line) && occursin(" (", line)) || continue
            rest = split(line, " on "; limit=2)[2]
            at = findlast(" (", rest)
            kind = strip(split(rest[last(at)+1:end], ",")[1], [' ', ')'])
            push!(mounts, String(rest[1:first(at)-1]) => String(kind))
        end
    else
        for line in eachline("/proc/mounts")
            parts = split(line)
            length(parts) >= 3 && push!(mounts, replace(parts[2], "\\040" => " ") => String(parts[3]))
        end
    end
    return mounts
end

"`n` bytes as text, e.g. \"1.2 GB\"."
function bytes_text(n::Real)
    units = ("bytes", "kB", "MB", "GB", "TB")
    k, x = 1, Float64(n)
    while x >= 1000 && k < length(units)
        x /= 1000
        k += 1
    end
    k == 1 && return "$(round(Int, x)) bytes"
    return x < 10 ? "$(round(x; digits=1)) $(units[k])" : "$(round(Int, x)) $(units[k])"
end

"Whether a file can be made in `folder` (an empty one, removed at once)."
function can_make_file_in(folder)
    try
        p, io = mktemp(folder)
        close(io)
        rm(p)
        return true
    catch
        return false
    end
end

"""
Why `path` couldn't be written, in the words every LBD uses (tests/crosslang/README.md, "File
safety"): its folder doesn't exist, the disk is full, the file or its folder is read-only, or
another program has it open. An `LBDError` to throw, or `nothing` when none of these is why.
`needed`: the bytes the write needs, as far as known. `cause`: the error met, or `nothing` when
asked before anything is written (then only a missing folder and a read-only file are looked for). `folder_also=false` after a rename failed
(the new file was written, so the folder isn't why): then a file that isn't read-only is held by
another program (Windows; elsewhere `nothing`).
"""
function cant_write(path::AbstractString, needed::Real, cause; folder_also::Bool=true)
    name = basename(path)
    folder = dirname(abspath(path))
    isdir(folder) ||
        return LBDError("couldn't write $name: the folder $folder doesn't exist; make it first, or save elsewhere.")
    isfile(path) && uperm(path) & 0x02 == 0 &&
        return LBDError("couldn't write $name: it is read-only. Nothing was replaced.")
    cause === nothing && return nothing
    if folder_also
        isdir(folder) || return nothing
        can_make_file_in(folder) ||
            return LBDError("couldn't write $name: the folder $folder is read-only. Nothing was replaced.")
        free = diskstat(folder).available
        need = max(needed, 1024^2)                   # less than needed, or less than 1 MiB left
        free < need && return LBDError("couldn't write $name: the disk is full ($(bytes_text(free)) free; " *
                                       "$(bytes_text(need)) needed). Nothing was replaced.")
        return nothing
    end
    Sys.iswindows() || return nothing             # elsewhere a rename isn't refused for a file held open
    who = who_has_open(path)
    return LBDError("couldn't write $name: it is open in $(isempty(who) ? "another program" : who); close it there " *
                    "and save again.")
end

# About the bytes a Writer's whole file needs: every value at its full size (a growing axis counts
# as it is now), and at least 1 MiB.
function needed_bytes(d)
    n = 1024^2
    for v in values(d.values)
        T = get(JULIA_TYPES, v.dtype, nothing)
        T === nothing || (n += prod(v.shape; init=1) * (T === Bool ? 1 : sizeof(T)))
    end
    return n
end

function Writer(path::AbstractString; title::AbstractString="", description::AbstractString="",
                created=nothing, flush_every::Real=0.5, force_every::Real=2.0, mode::AbstractString="x",
                finish_on_copy::Bool=false)
    lowercase(splitext(path)[2]) == ".lbd" ||
        throw(LBDError("$(basename(path)): LBD.Writer writes .lbd files; give a name ending in .lbd"))
    mode in ("x", "w") || throw(LBDError("mode must be \"x\" (refuse a file that exists, the default) or " *
                                         "\"w\" (replace it), not \"$mode\""))
    writing = path * ".writing"
    check_free(path, writing, mode)
    (flush_every > 0 && force_every > 0) || throw(LBDError("flush_every and force_every must be positive numbers of seconds"))
    folder = dirname(abspath(path))
    on_network_share(isdir(folder) ? folder : pwd()) &&
        @warn "$folder is on a network share: measuring there is not tested and a dropped connection can damage the " *
              "file; measure into a local folder and copy it afterwards."
    d = Dataset(title; description=description, created=created)
    d.live = true
    return Writer(String(path), writing, d, flush_every, force_every, nothing, nothing, Any[], 0.0, 0.0,
                  nothing, nothing, nothing, nothing, :new, ReentrantLock(), String(mode), finish_on_copy, "")
end

# What the start writes and the finish rewrites when it changed, as text to compare.
described(d::Dataset) = repr((d.title, d.description, d.meta, d.plot, d.style, d.style_name, d.style_base,
                              [getfield(d.labels, f) for f in fieldnames(Labels)]))

# Whether the Writer may write `path`: with mode "x" neither `path` nor its `.writing` file may
# exist; with "w" they may, unless the `.writing` file is being measured now (here, or on another
# computer as its heartbeat says).
function check_free(path, writing, mode)
    if mode == "x"
        for p in (path, writing)
            ispath(p) && throw(LBDError("$(basename(p)) exists; use mode=\"w\" to replace it " *
                                        "(LBD.Writer(path; mode=\"w\")), or choose another name"))
        end
        return
    end
    isfile(writing) || return
    writing_status(writing) == "measuring" &&
        throw(LBDError("$(basename(writing)) is being measured now (its writer holds it): mode=\"w\" never " *
                       "replaces a measurement in progress. Choose another name, or stop that measurement first"))
    there = measured_elsewhere(writing)
    there === nothing || throw(LBDError("$(basename(writing)) may be measured now on $there; it is never replaced " *
        "from here. Remove it on $there, or by hand once you know it stopped."))
end

# Remove what mode "w" replaces at the start: a stopped `.writing` file and its heartbeat. The
# finished file stays until the new one replaces it at the finish.
function remove_replaced(w::Writer)
    check_free(w.path, w.writing_path, "w")
    for p in (w.writing_path, live_path(w.writing_path), live_path(w.writing_path) * ".tmp")
        deadline = time() + REPLACE_WAIT
        while ispath(p)
            try
                rm(p)
            catch e
                e isa Base.IOError || rethrow()
                if time() > deadline
                    who = who_has_open(p)
                    throw(LBDError("can't replace $(basename(p)): $(isempty(who) ? "another program" : who) keeps it " *
                                   "open. Close it there and start again"))
                end
                sleep(0.05)
            end
        end
    end
end

function Base.getproperty(w::Writer, s::Symbol)
    s in (:title, :description, :meta, :plot, :style, :style_name, :style_base, :labels, :axes, :groups, :values, :id) &&
        return getfield(getfield(w, :d), s)
    return getfield(w, s)
end
# The description is set with the Dataset's checks and conversions (`w.meta = Dict(...)` works as
# `d.meta = Dict(...)` does).
function Base.setproperty!(w::Writer, s::Symbol, x)
    s in (:title, :description, :meta, :plot, :style, :style_name, :labels, :style_base) &&
        return setproperty!(getfield(w, :d), s, x)
    return setfield!(w, s, x)
end

"""
    set_style!(w::Writer, file)

As `set_style!` for a Dataset: the style of a style file, saved whole with the data (written
when the file is finished).
"""
set_style!(w::Writer, file::AbstractString) = (set_style!(getfield(w, :d), file); w)

"Add tags to the file's labels: set before the first write, they are in the file from the start; set later, they are written when it finishes."
add_tags!(w::Writer, tags::AbstractString...) = add_tags!(getfield(w, :d), tags...)
Base.show(io::IO, w::Writer) = print(io, "LBD.Writer(\"", w.state == :writing ? w.writing_path : w.path, "\", :", w.state, ")")

"""
    LBD.Writer(f, path; kw...)
    LBD.Writer(path; kw...) do w … end

Run `f(w)` with a new `LBD.Writer(path; kw...)` and close it afterwards (as `open(path) do f`).
If `f` throws, what was measured stays in the `.writing` file ("stopped before finishing";
`recover` makes it an `.lbd` file) and the error goes on. Returns what `close` returns.
"""
function Writer(f::Function, path::AbstractString; kw...)
    w = Writer(path; kw...)
    try
        f(w)
    catch
        try
            abort!(w)
        catch e
            @warn "$(basename(w.writing_path)): writing what was measured failed too: $(sprint(showerror, e))"
        end
        isfile(w.writing_path) && @warn "the measurement stopped with an error; what was measured is in " *
            "$(basename(w.writing_path)) (LBD.recover makes it an .lbd file)"
        rethrow()
    end
    return close(w)
end

"`lbd_writer` was renamed: `LBD.Writer(path; kw...) do w … end` (LBD 3.0). Calling it is an error that says so."
lbd_writer(args...; kw...) = throw(LBDError(
    "lbd_writer was renamed: write `LBD.Writer(path; ...) do w ... end` (as `open(path) do f`)"))

function before_start(w::Writer, what)
    w.state == :new || throw(LBDError("$what: give every axis and value before the first write! " *
                                      "(a file being written can't get new ones)"))
end

"""As `add_group!` for a `Dataset`; before the first `write!`. Its points are written into the
file as `write!` adds them."""
function add_group!(w::Writer, name::AbstractString)
    before_start(w, "add_group!")
    return add_group!(w.d, name)
end

"""As `add_axis!` for a `Dataset`; before the first `write!`."""
function add_axis!(w::Writer, name::AbstractString, data=nothing; kw...)
    before_start(w, "add_axis!")
    return add_axis!(w.d, name, data; kw...)
end

"""As `add_value!` for a `Dataset`; before the first `write!`. Without data the value is filled
by `write!`; with data it is written whole at the start."""
function add_value!(w::Writer, name::AbstractString, data, axes=String[]; kw...)
    before_start(w, "add_value!")
    return add_value!(w.d, name, data, axes; kw...)
end
add_value!(w::Writer, name::AbstractString; axes=String[], kw...) = add_value!(w, name, nothing, axes; kw...)

"""
    start!(w)

Create the `.writing` file now (the first `write!` does it otherwise).
"""
function start!(w::Writer)
    w.state == :new || return w
    d = w.d
    isempty(d.values) && throw(LBDError("add at least one value before writing"))
    w.mode == "w" ? remove_replaced(w) : check_free(w.path, w.writing_path, "x")
    d.created = d.created === nothing ? Dates.format(now(), dateformat"yyyy-mm-ddTHH:MM:SS") * utc_offset() :
        created_text(d.created)
    d.writer = "julia lbd $PACKAGE_VERSION"
    d.id = uuid7()
    # the HDF5 1.10 format (SWMR needs it): readable by every HDF5 since, unlike :latest
    f = try
        h5open(w.writing_path, "w"; libver_bounds=(v"1.10", v"1.10"))
    catch e
        why = cant_write(w.writing_path, needed_bytes(d), e)    # a read-only folder, a full disk
        why === nothing ? rethrow() : throw(why)
    end
    try
        w.guard = take_guard(w.writing_path)    # at once: from now on it reads "measuring"
        create_live!(f, d)
        crash_point("writer.started", f)
        HDF5.start_swmr_write(f)
    catch
        close(f)
        w.guard === nothing || (close(w.guard); w.guard = nothing)
        rm(w.writing_path; force=true)
        rethrow()
    end
    w.file = f
    w.at_start = described(d)
    w.state = :writing
    w.last_flush = w.last_force = time()
    OWN_WRITERS[own_key(w.writing_path)] = w
    w.beat = Heartbeat(w.writing_path, d, d.writer)
    # Rewritten when Julia is free: an instrument call that blocks longer than a few minutes
    # shows as "no sign" on other computers for that long.
    w.beat_timer = Timer(_ -> beat_now!(w), 5.0; interval=5.0)
    return w
end

function create_live!(f, d::Dataset)
    write_str_attr(f, "lbd_format", "LBD")
    d.lbd_version = version_needed(d)
    write_str_attr(f, "lbd_version", d.lbd_version)
    write_str_attr(f, "title", d.title)
    write_str_attr(f, "description", d.description)
    write_str_attr(f, "created", d.created)
    write_str_attr(f, "writer", d.writer)
    write_str_attr(f, "id", d.id)
    ga = create_group(f, "axes")
    for a in file_axes(d)
        ds = a.grows ? live_dataset(ga, a.name, Float64, (0,), (1,)) : write_array(ga, a.name, a.data, false)
        write_str_attr(ds, "unit", a.unit)
        write_str_attr(ds, "label", a.label)
        a.elements === nothing || write_attribute(ds, "elements", String[e for e in a.elements])
    end
    for g in values(d.groups)                    # each level grows as write! adds points
        gg = create_group(ga, g.name)
        write_str_attr(gg, "order", join(g.order, ","))
        for (k, name) in enumerate(g.order)
            ds = live_dataset(gg, name, Float64, (0,), (1,))
            write_str_attr(ds, "unit", d.axes[name].unit)
            write_str_attr(ds, "label", d.axes[name].label)
            k > 1 && live_dataset(gg, name * "._parent", Int64, (0,), (1,))
        end
    end
    gv = create_group(f, "values")
    masks = String[]
    for v in values(d.values)
        grows = growing_dims(d, v)
        T = JULIA_TYPES[v.dtype]
        if v.name in d.placeholders
            ds = live_dataset(gv, v.name, T === Bool ? UInt8 : T, v.shape, grows)
            (T <: AbstractFloat || T <: Complex) || push!(masks, v.name)
        else
            data = v.data isa Bool ? UInt8(v.data) : eltype(v.data) === Bool ? UInt8.(v.data) : v.data
            ds = write_array(gv, v.name, to_file(data), false)
        end
        write_str_attr(ds, "unit", v.unit)
        write_str_attr(ds, "label", v.label)
        write_str_attr(ds, "axes", join(v.axes, ","))
        write_point(ds, v)
        T === Bool && write_attribute(ds, "lbd_bool", Int64(1))
    end
    if !isempty(masks)
        gm = create_group(f, "measured")
        for name in masks
            v = d.values[name]
            live_dataset(gm, name, UInt8, v.shape, growing_dims(d, v))
        end
    end
    write_meta(create_group(f, "meta"), d.meta, "meta", meta_as_read(d))
    write_plot(f, d, d.plot === nothing ? nothing : JSON3.write(d.plot),     # the saved view too: nothing
               d.style === nothing ? nothing : JSON3.write(d.style))         # left for the finish
    write_labels(f, d.labels)
end

# The dimensions of `v` that grow while it is written: a growing axis, a group's level.
growing_dims(d::Dataset, v::Value) =
    Tuple(i for (i, dm) in enumerate(v.dims) if d.axes[dm[end]].grows || d.axes[dm[end]].group !== nothing)

# A chunked dataset of logical `shape`, reading NaN (or 0) where nothing was written; `grows`: the
# logical dimensions that are unlimited. HDF5.jl counts dimensions in Julia order (reversed).
function live_dataset(g, name, T, shape, grows)
    isempty(shape) && return create_dataset(g, name, datatype(T), dataspace(()); fill_value=not_measured(T))
    nd = length(shape)
    dims = reverse(Tuple(shape))
    jgrows = [nd - i + 1 for i in grows]              # the same dimensions, in Julia order
    maxd = Tuple(k in jgrows ? -1 : dims[k] for k in 1:nd)
    chunk = collect(max.(dims, 1))
    chunk[jgrows] .= 1
    for k in jgrows
        chunk[k] = max(1, 8192 ÷ max(1, prod(chunk)))
    end
    while prod(chunk) > 2^17 && any(>(1), chunk)
        k = argmax(chunk)
        chunk[k] = cld(chunk[k], 2)
    end
    return create_dataset(g, name, datatype(T), dataspace(dims; max_dims=maxd); chunk=Tuple(chunk),
                          fill_value=not_measured(T))
end

"""
    write!(w::Writer; names...)

Put measured data in its place: as `write!` for a `Dataset`. It returns at once; the data
reaches the file within `flush_every` seconds (or at `flush`, `close`).
"""
function write!(w::Writer, names::AbstractDict=Dict{String,Any}(); parent=nothing, kw...)
    raise_failure(w)
    w.state == :new && start!(w)
    w.state == :writing || throw(LBDError("$(basename(w.path)): the Writer is closed; nothing more can be written"))
    plan = plan_write(w.d, names, kw, parent)
    lock(w.lock) do
        if plan.grow !== nothing
            ax = w.d.axes[plan.grow.axis]
            ax.data = vcat(Float64.(ax.data), plan.grow.coords)
            push!(w.pending, (:grow, plan.grow.axis, plan.grow.coords, length(ax.data)))
        end
        grow_levels!(w.d, plan)                   # the points in memory (lookups), at once
        for (a, c, p) in plan.levels
            push!(w.pending, (:level, a, Float64.(c), p, length(w.d.axes[a].data)))
        end
        counted = Any[]
        for p in plan.puts
            p.data isa AbstractArray && isempty(p.data) && continue    # no points (an (A, B) without C)
            push!(w.pending, (:put, p.name, p.idx, copy(p.data)))   # a copy: the caller may reuse its buffer
            push!(counted, p)
        end
        record!(w.beat, counted)
    end
    beat_now!(w)
    if time() - w.last_flush >= w.flush_every
        flush_pending!(w)
        raise_failure(w)
    else
        flush_soon!(w)
    end
    return plan.result
end

"""Write everything collected so far to the file now (readers see it)."""
function Base.flush(w::Writer)
    raise_failure(w)
    w.state == :writing && flush_pending!(w)
    raise_failure(w)
    return w
end

"""Rewrite the heartbeat file when it is due (live.jl)."""
function beat_now!(w::Writer)
    lock(w.lock) do
        (w.state === :writing && w.beat !== nothing && due(w.beat)) && write_beat!(w.beat)
    end
end

# A one-off timer, so a burst of writes followed by a pause still reaches the file.
function flush_soon!(w::Writer)
    (w.timer !== nothing && isopen(w.timer)) && return
    w.timer = Timer(_ -> flush_pending!(w), w.flush_every)
end

function flush_pending!(w::Writer)
    lock(w.lock) do
        (w.file === nothing || w.failure !== nothing) && return
        items, w.pending = w.pending, Any[]
        try
            for item in items
                apply_live!(w, item)
            end
            isempty(items) || flush(w.file)
            if time() - w.last_force >= w.force_every
                force_to_disk(w.guard)
                w.last_force = time()
            end
        catch e
            w.failure = e
        end
        w.last_flush = time()
    end
end

function apply_live!(w::Writer, item)
    f, d = w.file, w.d
    if item[1] === :grow || item[1] === :level
        g, c, n = item[2], item[3], item[end]
        for v in values(d.values)            # values first: readers cut to the shortest
            for (pos, dm) in enumerate(v.dims)
                dm[end] == g || continue
                extend!(f["values"][v.name], n, pos, length(v.shape))
                haskey(f, "measured") && haskey(f["measured"], v.name) && extend!(f["measured"][v.name], n, pos, length(v.shape))
            end
        end
        where = d.axes[g].group === nothing ? f["axes"] : f["axes"][d.axes[g].group]
        if item[1] === :level && item[4] !== nothing
            par = where[g * "._parent"]
            extend!(par, n)
            par[(n - length(c) + 1):n] = Int64.(item[4]) .- 1          # from 0 in the file
        end
        ds = where[g]
        extend!(ds, n)
        ds[(n - length(c) + 1):n] = c
    else
        _, name, idx, data = item
        v = d.values[name]
        shape = (Tuple(dim_length(d, dm) for dm in v.dims)..., v.point_shape...)
        put!(f["values"][name], idx, eltype(data) === Bool || data isa Bool ? UInt8.(data) : data, shape)
        if haskey(f, "measured") && haskey(f["measured"], name)
            put!(f["measured"][name], idx, data isa Number ? 0x01 : fill(0x01, size(data)), shape)
        end
    end
end

# Grow `ds` to `n` along its logical dimension `pos` (of `nd`); HDF5.jl counts in reversed order.
function extend!(ds, n, pos=1, nd=ndims(ds))
    dims = collect(size(ds))
    dims[nd - pos + 1] = n
    HDF5.set_extent_dims(ds, Tuple(dims))
end

# Write `data` at the logical place `idx` (an index, a range, a vector of indices or `:` per
# dimension) of `ds`.
function put!(ds, idx, data, shape)
    if isempty(idx)
        write_dataset(ds, datatype(typeof(data)), fill(data))
        return
    end
    for (k, i) in enumerate(idx)                # indices that aren't one run (points of a group): run by run
        if i isa AbstractVector && length(i) > 1 && any(!=(1), diff(i))
            ranges = [j isa Colon ? (1:shape[m]) : j isa Integer ? (j:j) : j for (m, j) in enumerate(idx)]
            block = reshape(data isa Number ? [data] : data, Tuple(length.(ranges)))
            stops = vcat(findall(!=(1), diff(i)), length(i))
            start = 1
            for stop in stops
                sub = copy(idx)
                sub[k] = i[start:stop]
                sel = [m == k ? (start:stop) : Colon() for m in 1:length(idx)]
                put!(ds, sub, block[sel...], shape)
                start = stop + 1
            end
            return
        end
    end
    ranges = [i isa Colon ? (1:shape[k]) : i isa Integer ? (i:i) : (first(i):last(i)) for (k, i) in enumerate(idx)]   # one run each
    block = reshape(data isa Number ? [data] : data, Tuple(length.(ranges)))
    ds[reverse(ranges)...] = to_file(block)
end

function raise_failure(w::Writer)
    w.failure === nothing && return
    why = cant_write(w.writing_path, needed_bytes(w.d), w.failure)     # a full disk
    why === nothing || throw(LBDError("$(why.msg) What was written before is in $(w.writing_path); LBD.recover " *
                                      "makes it an .lbd file once this Writer is closed."))
    throw(LBDError("writing $(basename(w.writing_path)) failed: $(sprint(showerror, w.failure)). What was written " *
                   "before is in $(w.writing_path); LBD.recover makes it an .lbd file once this Writer is closed"))
end

"""
    close(w::Writer; stopped=false) -> path

Finish: write what is left, close the file and rename it to `w.path` (or `name (2).lbd` if that
was made meanwhile). `stopped=true`: the measurement was stopped on purpose; the points not
measured stay `NaN` (or masked) without the warning about them.
"""
function Base.close(w::Writer; stopped::Bool=false)
    w.state == :new && start!(w)
    w.state == :writing || return w.path
    check_description(w.d)                 # bad metadata: still writing, nothing lost
    stop_timer!(w)
    flush_pending!(w)
    if w.failure !== nothing
        abort!(w)
        raise_failure(w)
    end
    close(w.file)
    w.file = nothing
    finishing = w.path * ".finishing"
    finished, missing_masks = try
        if described(w.d) == w.at_start
            # Nothing set since the start: the file is complete as it is (complete masks stay,
            # read as no mask: spec §1.7), and it is never opened outside SWMR.
            done, m = w.writing_path, missing_in(w.writing_path)
        elseif w.finish_on_copy
            copy_to_finish(w, finishing)
            done, m = finishing, finish_description(w, finishing)
            Base.CoreLogging.with_logger(() -> info(finishing), Base.CoreLogging.NullLogger())   # the copy reads
        else
            done, m = w.writing_path, finish_description(w, w.writing_path)
        end
        force_file(done)                    # on the disk before it is renamed (spec §7.1)
        done, m
    catch e
        release_guard!(w)
        w.state = :stopped
        rm(finishing; force=true)           # the .writing file keeps the measurement
        why = e isa LBDError ? nothing : cant_write(w.writing_path, 1024^2, e)   # a full disk
        why === nothing && rethrow()
        throw(LBDError("$(why.msg) The measurement is in $(w.writing_path); LBD.recover makes it an .lbd file."))
    end
    finished == w.writing_path && release_guard!(w)      # Windows renames no file held open
    if !isempty(missing_masks) && !stopped
        @warn "$(basename(w.path)): $(join(missing_masks, ", ")) not measured everywhere; the points not measured are " *
              "marked in the file (close(w; stopped=true) says the measurement was stopped on purpose)"
    end
    target = w.mode == "w" ? w.path : free_name(w.path)     # "w": replaced now; the old file stayed until here
    target == w.path || @warn "$(basename(w.path)) was made by someone else while measuring; the measurement is saved as $(basename(target))"
    deadline = time() + FINISH_WAIT
    while true
        try
            # in one step: mv(...; force=true) would remove the old file first, and mv makes a copy
            # when another program holds the file for a moment, instead of the error waited for here
            if w.mode != "w" && ispath(target)      # made since the name was chosen: never replaced
                target = free_name(w.path)
            end
            Base.Filesystem.rename(finished, target)
            break
        catch e
            e isa Base.IOError || rethrow()
            if time() > deadline
                w.state = :stopped
                release_guard!(w)
                rm(finishing; force=true)
                who = who_has_open(finished)
                throw(LBDError("the measurement is complete, but $(isempty(who) ? "another program" : who) kept $finished open for " *
                               "$(FINISH_WAIT) s, so it couldn't be renamed to $(basename(target)). Close it there, then " *
                               "rename it yourself or use LBD.recover"))
            end
            sleep(0.1)
        end
    end
    force_folder(target)
    crash_point("writer.finish.renamed")
    if finished != w.writing_path           # finished on a copy: the measurement is in name.lbd now
        release_guard!(w)
        remove_when_free(w.writing_path)
    end
    w.state = :finished
    w.path = target
    w.beat === nothing || remove_beat(w.beat)
    return target
end

"""
    abort!(w)

Stop without finishing: what was written stays in the `.writing` file ("stopped before
finishing"; `recover` makes it an `.lbd` file).
"""
function abort!(w::Writer)
    w.state == :writing || return w
    stop_timer!(w)
    try
        flush_pending!(w)
        close(w.file)
    finally
        w.file = nothing
        release_guard!(w)
        w.state = :stopped
    end
    return w
end

function stop_timer!(w::Writer)
    w.timer === nothing || close(w.timer)
    w.timer = nothing
    w.beat_timer === nothing || close(w.beat_timer)
    w.beat_timer = nothing
end

function check_description(d::Dataset)
    d.plot === nothing || JSON3.write(d.plot)
    d.style === nothing || JSON3.write(d.style)
    h5open(tempname() * ".h5", "w"; driver=HDF5.Drivers.Core(; backing_store=false)) do f
        write_meta(create_group(f, "meta"), d.meta, "meta", meta_as_read(d))
    end
end

# What SWMR can't change while writing: the description, metadata, saved view; and the masks of
# values measured completely. Returns the values not measured everywhere.
# FinishOnCopy: the `.writing` file copied to `finishing`, after checking the room for it.
function copy_to_finish(w::Writer, finishing)
    needed, free = filesize(w.writing_path), diskstat(dirname(abspath(w.writing_path))).available
    free < needed && throw(LBDError("$(basename(w.path)) couldn't be finished on a copy: it needs $(bytes_text(needed)), " *
        "the disk has $(bytes_text(free)) free. Free some room, or finish without finish_on_copy. The measurement is " *
        "in $(w.writing_path); LBD.recover makes it an .lbd file."))
    cp(w.writing_path, finishing; force=true)
    crash_point("writer.finish.copied")
end

# The values not measured everywhere, from their masks, read as a reader does (SWMR).
function missing_in(path)
    fapl = HDF5.FileAccessProperties()
    fapl.file_locking = (false, true)
    h5open(path, "r"; swmr=true, fapl=fapl) do f
        haskey(f, "measured") || return String[]
        return [name for name in keys(f["measured"]) if any(==(0), read(f["measured"][name]))]
    end
end

# Remove `path`, waiting a moment for a program (a reader, a scan) that has it open.
function remove_when_free(path)
    deadline = time() + FINISH_WAIT
    while isfile(path)
        try
            rm(path)
        catch e
            e isa Base.IOError || rethrow()
            if time() > deadline
                @warn "$(basename(path)) couldn't be removed (another program keeps it open); the finished file is complete, remove it by hand"
                return
            end
            sleep(0.1)
        end
    end
end

# What SWMR can't change while writing, rewritten in `file` (the `.writing` file, or its copy):
# the description, metadata, saved view; and the masks of values measured completely.
function finish_description(w::Writer, file)
    d = w.d
    missing_masks = String[]
    h5open(file, "r+") do f
        crash_point("writer.finish.reopened")
        for key in ("title", "description")
            delete_attribute(f, key)
        end
        write_str_attr(f, "title", d.title)
        write_str_attr(f, "description", d.description)
        delete_object(f, "meta")
        write_meta(create_group(f, "meta"), d.meta, "meta", meta_as_read(d))
        haskey(f, "plot") && delete_object(f, "plot")
        write_plot(f, d, d.plot === nothing ? nothing : JSON3.write(d.plot),
                   d.style === nothing ? nothing : JSON3.write(d.style))
        write_labels_in_place(f, d.labels)   # also labels set while measuring, with their time
        if haskey(f, "measured")
            gm = f["measured"]
            for name in collect(keys(gm))
                if all(!=(0), read(gm[name]))
                    delete_object(gm, name)
                else
                    push!(missing_masks, name)
                end
            end
            isempty(keys(gm)) && delete_object(f, "measured")
        end
        crash_point("writer.finish.rewritten", f)
    end
    return missing_masks
end

# `path`, or `name (2).lbd`, `name (3).lbd` … if it is taken.
function free_name(path)
    ispath(path) || return path
    stem, ext = splitext(path)
    k = 2
    while ispath("$stem ($k)$ext")
        k += 1
    end
    return "$stem ($k)$ext"
end

# ---- the guard lock --------------------------------------------------------

struct Overlapped                  # Windows OVERLAPPED: the offset of a byte-range lock
    internal::UInt
    internal_high::UInt
    offset::UInt32
    offset_high::UInt32
    event::Ptr{Cvoid}
end
const GUARD_OVERLAPPED = Overlapped(0, 0, UInt32(GUARD_OFFSET & 0xffffffff), UInt32(GUARD_OFFSET >> 32), C_NULL)

# POSIX `struct flock` for the guard byte (Linux: locks of an open file description, which other
# handles of the file in this process can't release; macOS: classic record locks).
@static if Sys.islinux()
    struct Flock
        l_type::Int16
        l_whence::Int16
        l_start::Int64
        l_len::Int64
        l_pid::Int32
    end
    const F_SETLK, F_GETLK, F_WRLCK, F_UNLCK = Cint(37), Cint(36), Int16(1), Int16(2)   # F_OFD_SETLK, F_OFD_GETLK
    flock_of(kind) = Flock(kind, 0, GUARD_OFFSET, 1, 0)
    flock_type(l::Flock) = l.l_type
elseif Sys.isapple()
    struct Flock
        l_start::Int64
        l_len::Int64
        l_pid::Int32
        l_type::Int16
        l_whence::Int16
    end
    const F_SETLK, F_GETLK, F_WRLCK, F_UNLCK = Cint(8), Cint(7), Int16(3), Int16(2)
    flock_of(kind) = Flock(GUARD_OFFSET, 1, 0, kind, 0)
    flock_type(l::Flock) = l.l_type
else
    struct Flock end               # Windows locks with LockFileEx instead
end

# Try to lock the guard byte of the open file `io`; true if it was free.
function try_guard(io::IOStream)
    if Sys.iswindows()
        h = Libc._get_osfhandle(RawFD(fd(io)))
        ok = ccall((:LockFileEx, "kernel32"), stdcall, Cint,
                   (Ptr{Cvoid}, UInt32, UInt32, UInt32, UInt32, Ref{Overlapped}),
                   h, 0x2 | 0x1, 0, 1, 0, Ref(GUARD_OVERLAPPED))       # exclusive | fail immediately
        return ok != 0
    end
    # fcntl is variadic: its third argument must be passed as one (on Apple silicon it goes on the
    # stack, not in a register, and a plain ccall made every lock fail there).
    l = Ref(flock_of(F_WRLCK))
    r = GC.@preserve l @ccall fcntl(fd(io)::Cint, F_SETLK::Cint; Base.unsafe_convert(Ptr{Flock}, l)::Ptr{Flock})::Cint
    return r == 0
end

function take_guard(path)
    io = Base.open(path, "r+")
    try_guard(io) || (close(io); throw(LBDError("$path is being written by another program")))
    return io
end

function release_guard!(w::Writer)
    w.guard === nothing || close(w.guard)        # closing the handle releases its lock
    w.guard = nothing
    delete!(OWN_WRITERS, own_key(w.writing_path))
end

const F_FULLFSYNC = Cint(51)     # macOS: to the disk itself, past its own cache (fsync stops there)

function force_to_disk(io::IOStream)
    if Sys.iswindows()
        h = Libc._get_osfhandle(RawFD(fd(io)))
        ccall((:FlushFileBuffers, "kernel32"), stdcall, Cint, (Ptr{Cvoid},), h) != 0 ||
            throw(Base.IOError("forcing the data to disk failed", Int(Libc.GetLastError())))
    elseif Sys.isapple() && @ccall(fcntl(fd(io)::Cint, F_FULLFSYNC::Cint)::Cint) == 0
        return
    else                             # (a file system without F_FULLFSYNC: fsync)
        ccall(:fsync, Cint, (Cint,), fd(io)) == 0 || throw(Base.SystemError("fsync"))
    end
end

# What force_file and force_folder forced, for the tests (the last 100: "file: <path>",
# "folder: <path>").
const FORCED = String[]
function note_forced(what)
    push!(FORCED, what)
    length(FORCED) > 100 && deleteat!(FORCED, 1:length(FORCED)-100)
end

"""
Make the file `path` durable before it replaces another, or after it was changed in place
(spec §7.1): a power cut afterwards leaves the old file or the new one, whole.
"""
function force_file(path::AbstractString)
    isfile(path) || throw(LBDError("no such file: $path"))
    Base.open(force_to_disk, path, "r+")
    note_forced("file: $path")
end

"""
Make a rename into the folder of `path` durable (macOS and Linux; on Windows a rename is durable
with the file). A folder that can't be opened (some network file systems) is left as it is.
"""
function force_folder(path::AbstractString)
    Sys.iswindows() && return
    folder = dirname(abspath(path))
    h = ccall(:open, Cint, (Cstring, Cint), folder, 0)          # O_RDONLY
    h < 0 && return
    try
        ok = Sys.isapple() ? @ccall(fcntl(h::Cint, F_FULLFSYNC::Cint)::Cint) == 0 : false
        ok || ccall(:fsync, Cint, (Cint,), h)
    finally
        ccall(:close, Cint, (Cint,), h)
    end
    note_forced("folder: $folder")
end

"""
    writing_status(path) -> String

`"measuring"`: the writer of the file being written holds its guard lock; `"stopped"`: it
doesn't (it crashed, or the script ended or was stopped before finishing) — `recover` makes it
an `.lbd` file. `path` is `name.lbd.writing` (or `name.lbd`, meaning its `.writing` file). Only
programs on this computer are seen: a file measured elsewhere and synced here is `"stopped"`.
"""
function writing_status(path::AbstractString)
    p = writing_path_of(path)
    isfile(p) || throw(LBDError("no file being written: $p"))
    own_writer(p) === nothing || return "measuring"
    io = try
        Base.open(p, "r+")
    catch
        Base.open(p, "r")
    end
    try
        if Sys.iswindows()
            try_guard(io) || return "measuring"
            h = Libc._get_osfhandle(RawFD(fd(io)))
            ccall((:UnlockFileEx, "kernel32"), stdcall, Cint, (Ptr{Cvoid}, UInt32, UInt32, UInt32, Ref{Overlapped}),
                  h, 0, 1, 0, Ref(GUARD_OVERLAPPED))
            return "stopped"
        end
        l = Ref(flock_of(F_WRLCK))
        GC.@preserve l (@ccall fcntl(fd(io)::Cint, F_GETLK::Cint; Base.unsafe_convert(Ptr{Flock}, l)::Ptr{Flock})::Cint) == 0 ||
            throw(Base.SystemError("fcntl"))
        return flock_type(l[]) == F_UNLCK ? "stopped" : "measuring"
    finally
        close(io)
    end
end

function writing_path_of(path)
    p = String(path)
    endswith(lowercase(p), ".writing") && return p
    lowercase(splitext(p)[2]) == ".lbd" && return p * ".writing"
    throw(LBDError("$(basename(p)) is not a file being written (name.lbd.writing)"))
end

"""
    recover(path; keep=false) -> String

Make a stopped `.writing` file into an `.lbd` file with everything it holds: copies what was
written into `name.lbd` (or `name (2).lbd` … if that is taken), checks the copy, removes the
`.writing` file and its heartbeat `name.lbd.live`, and returns the new file's path. Points never
measured stay `NaN` (or masked). The file keeps its id, and its `writer` stays the program that
measured (its attribute `recovered_by` names this one). Refused while it is still measuring.

`keep=true`: make a copy, `name (recovered).lbd`, and leave the `.writing` and `.live` files as
they are. `recover` does this by itself, saying why, when the heartbeat names another computer,
or none: the file may still be measured there (it was synced here), and removing it would travel
back through the sync. This is never judged by the heartbeat file's time (spec §7); only this
computer's own heartbeat lets `recover` remove the file.

A file stopped while its writer was finishing it has its HDF5 header marked "open for writing",
which HDF5 refuses to read; `recover` clears that mark first (as HDF5's `h5clear -s` does; on a
copy when the file is kept), so the data in it is recovered too.

A finished `name.lbd` left with HDF5's mark (a program stopped while it changed the file in
place: a label, the saved view, `LBD.open(...; mode="r+")`) is refused by every reader; its data
is most likely intact. `recover` of it copies it beside it (`~name.lbd.<pid>.tmp`), clears the
mark on the copy, checks that the copy reads, and puts it in the file's place, forced to the disk
(spec §7.1). It refuses while a program has the file open, when the file changed during the
repair (nothing is replaced), and a file without the mark (nothing to repair). `keep=true`: the
repaired copy is `name (repaired).lbd`, and the file stays as it is. A `name.lbd` without the
mark whose `name.lbd.writing` exists means that file being written.

Given a rescue file (`name.lbd.rescue`, written by `LBD.save` when the data can't make a valid
file), returns everything it holds as a Dict (`title`, `meta`, `error`, and `axes` and
`values` as name => Dict("data", "unit", "axes")), to fix and save as a new dataset.
"""
function recover(path::AbstractString; keep::Bool=false)
    endswith(lowercase(path), RESCUE_SUFFIX) && return read_rescue(path)   # a save's rescue file: as a Dict
    if lowercase(splitext(path)[2]) == ".lbd" && isfile(path) && (marked(path) || !isfile(path * ".writing"))
        return repair(path, keep)          # a finished file with HDF5's mark (spec §7.1)
    end
    src = writing_path_of(path)
    writing_status(src) == "measuring" &&
        throw(LBDError("$(basename(src)) is still being written (its writer holds it); recover it only after the measurement stopped"))
    name = src[1:end-length(".writing")]
    there = measured_elsewhere(src)
    if there !== nothing && !keep
        keep = true
        @warn "$(basename(src)) may still be measured on $there (its heartbeat $(basename(live_path(src))) says so), " *
              "so it is kept, with its heartbeat, and the recovered copy is named \"(recovered)\"; removing it here " *
              "would travel back through a sync. Recover it again on $there once it has stopped there, or remove it " *
              "by hand once you know it stopped."
    end
    needed, free = filesize(src), diskstat(dirname(abspath(src))).available    # the copy is made beside it
    free < needed && throw(LBDError("recovering $(basename(src)) needs room for a whole copy ($(bytes_text(needed))); " *
                                    "the disk has $(bytes_text(free)) free."))
    read_from, scratch, mark = src, nothing, nothing
    if being_finished(src)
        if keep                                   # the file stays as it is: repair a copy
            scratch = mktempdir()
            read_from = joinpath(scratch, basename(src))
            cp(src, read_from)
        else                                      # the superblock's bytes, to put the mark back
            mark = Base.open(io -> read(io, 64), src)
        end
        clear_write_flags!(read_from)
        @warn "$(basename(src)) was being finished when its program stopped, so HDF5 marked it \"open for writing\" " *
              "and refused to read it; that mark was cleared (as h5clear -s does) and the data is read as it is"
    end
    d = try
        load(read_from; quiet=true)
    catch e
        mark === nothing && rethrow()
        Base.open(io -> write(io, mark), src, "r+")   # as it was: readers refuse it at once, saying why
        detail = sprint(showerror, e)
        isfile(live_path(src)) || throw(LBDError("$(basename(src)): its program stopped while the file was being " *
            "made, before anything was measured into it, and HDF5 had written only part of it (HDF5: $detail). " *
            "There is nothing to recover; the file can be deleted"))
        throw(LBDError("$(basename(src)) was being finished when its program stopped, and HDF5 had written only part " *
                       "of the file's description then, so it can't be read back (HDF5: $detail). The file is kept " *
                       "as it is; a copy or backup of the folder may hold it whole"))
    finally
        scratch === nothing || rm(scratch; recursive=true, force=true)
    end
    crash_point("recover.copied")
    stem, ext = splitext(name)
    target = free_name(keep ? "$stem (recovered)$ext" : name)
    d.path = target                        # the same measurement: keep its id
    save(target, d; recovering=true)       # `writer` stays the program that measured (F-1224)
    check = info(target)
    (check.id == d.id && Set(keys(check.values)) == Set(keys(d.values))) ||
        throw(LBDError("recovering $(basename(src)): the copy $(basename(target)) doesn't match; $(basename(src)) is kept"))
    crash_point("recover.saved")
    keep && return target
    deadline = time() + FINISH_WAIT
    while true
        try
            rm(src)
            break
        catch e
            e isa Base.IOError || rethrow()
            if time() > deadline
                who = who_has_open(src)
                throw(LBDError("recovered $(basename(target)), but can't remove $(basename(src)): " *
                               "$(isempty(who) ? "another program" : who) keeps it open"))
            end
            sleep(0.1)
        end
    end
    rm(live_path(src); force=true)              # its heartbeat, left by the crash
    return target
end

# ---- a file being written on another computer (its heartbeat, spec §7) ------------------------

"""
The computer that may still be measuring the `.writing` file `src` (spec §7): its heartbeat
names another computer, or names none, or can't be read ("another computer" when it doesn't
name one). `nothing` when there is no heartbeat or it is this computer's (then the guard tells).
Never judged by the heartbeat file's time: a sync tool may deliver it late, and the computers'
clocks differ. When in doubt, the file is kept.
"""
function measured_elsewhere(src::AbstractString)
    beat = live_path(src)
    isfile(beat) || return nothing
    parsed = try
        JSON3.read(read(beat, String))
    catch
        nothing
    end
    named = parsed isa JSON3.Object ? get(parsed, :computer, nothing) : nothing
    named = named isa AbstractString ? strip(named) : ""
    isempty(named) && return "another computer"
    return is_this_computer(named) ? nothing : String(named)
end

# `name` is this computer's: as the heartbeat writes it (`gethostname()`), or as other programs
# do ("LAB-PC" and "lab-pc.local" are one computer).
function is_this_computer(name::AbstractString)
    short(n) = lowercase(first(split(strip(n), "."; limit=2)))
    mine = filter(!isempty, [gethostname(), get(ENV, "COMPUTERNAME", ""), get(ENV, "HOSTNAME", "")])
    return any(m -> short(m) == short(name), mine)
end

# ---- a file stopped while being finished: the superblock's "open for writing" flags ----------
#
# A Writer finishes by opening the file outside SWMR (to rewrite the description and metadata). A
# program stopped right then leaves the superblock (version 2 or 3) flagged "open for writing"
# without the SWMR flag, and HDF5 refuses to open the file in any mode. The data is all there:
# clearing the flags (what HDF5's `h5clear -s` does) makes it readable again (spec §7).

const HDF5_SIGNATURE = UInt8[0x89, 0x48, 0x44, 0x46, 0x0d, 0x0a, 0x1a, 0x0a]
const SUPER_WRITE_ACCESS, SUPER_SWMR_WRITE_ACCESS = 0x01, 0x04

# Bob Jenkins' lookup3 hash (hashlittle), which HDF5 uses for its metadata checksums.
function lookup3(data::AbstractVector{UInt8}, initval::UInt32=UInt32(0))
    rot(x::UInt32, k) = (x << k) | (x >> (32 - k))
    word(v, j) = UInt32(v[j]) | UInt32(v[j+1]) << 8 | UInt32(v[j+2]) << 16 | UInt32(v[j+3]) << 24
    n = length(data)
    a = b = c = 0xdeadbeef + UInt32(n) + initval
    i = 1
    while n > 12
        a += word(data, i); b += word(data, i + 4); c += word(data, i + 8)
        a -= c; a ⊻= rot(c, 4); c += b
        b -= a; b ⊻= rot(a, 6); a += c
        c -= b; c ⊻= rot(b, 8); b += a
        a -= c; a ⊻= rot(c, 16); c += b
        b -= a; b ⊻= rot(a, 19); a += c
        c -= b; c ⊻= rot(b, 4); b += a
        n -= 12; i += 12
    end
    n == 0 && return c
    tail = vcat(data[i:end], zeros(UInt8, 12))     # the missing bytes count as zero
    a += word(tail, 1); b += word(tail, 5); c += word(tail, 9)
    c ⊻= b; c -= rot(b, 14)
    a ⊻= c; a -= rot(c, 11)
    b ⊻= a; b -= rot(a, 25)
    c ⊻= b; c -= rot(b, 16)
    a ⊻= c; a -= rot(c, 4)
    b ⊻= a; b -= rot(a, 14)
    c ⊻= b; c -= rot(b, 24)
    return c
end

# The superblock of an HDF5 file at offset 0 up to its checksum, or nothing (not HDF5, a version
# without these flags, a checksum that doesn't fit: left alone).
function superblock(path)
    head = Base.open(io -> read(io, 64), path)
    (length(head) >= 12 && head[1:8] == HDF5_SIGNATURE && head[9] in (2, 3)) || return nothing
    n = 12 + 4 * Int(head[10])
    length(head) >= n + 4 || return nothing
    body = head[1:n]
    lookup3(body) == ltoh(reinterpret(UInt32, head[n+1:n+4])[1]) || return nothing
    return body
end

"Whether `path` was left open for writing outside SWMR (a writer stopped while finishing it)."
function being_finished(path)
    body = try
        superblock(path)
    catch
        nothing
    end
    body === nothing && return false
    flags = body[12]
    return flags & SUPER_WRITE_ACCESS != 0 && flags & SUPER_SWMR_WRITE_ACCESS == 0
end

"""
Whether HDF5's "open for writing" mark makes HDF5 refuse this finished file (spec §7.1): its
superblock (version 2 or 3) has a write flag set. A program has it open to write, or one stopped
while it had.
"""
function marked(path)
    body = try
        superblock(path)
    catch
        nothing
    end
    return body !== nothing && body[12] & (SUPER_WRITE_ACCESS | SUPER_SWMR_WRITE_ACCESS) != 0
end

"""
What a reader says about a finished file HDF5 refuses because of its mark (the words of
tests/crosslang/README.md), or `nothing` when it has no mark: a program that has it open to write
now, or one that stopped while it had (naming the repair).
"""
function marked_error(path)
    marked(path) || return nothing
    who = held_by(path; wait=0)
    who === nothing || return LBDError("$(basename(path)) is open for writing in $who; close it there, then read it again")
    return LBDError("$(basename(path)) was being changed when its program stopped, so HDF5 still marks it as open " *
                    "for writing. Its data is most likely intact: LBD.recover(\"$path\") (or Repair in LBD Viewer) " *
                    "repairs it.")
end

"""
Whether a program (also this one) has `path` open now: `nothing` if none does, else who (its name,
or "another program"). A program that has it open only for a moment is waited for up to `wait`
seconds. Windows: the file can't be opened without sharing it; elsewhere `lsof` lists a program.
"""
function held_by(path; wait::Real=1.0)
    deadline = time() + wait
    while true
        file_busy(path) || return nothing
        if time() >= deadline
            who = who_has_open(path)
            return isempty(who) ? "another program" : who
        end
        sleep(0.05)
    end
end

function file_busy(path)
    isfile(path) || return false
    if Sys.iswindows()
        wide = vcat(transcode(UInt16, abspath(path)), UInt16(0))
        h = ccall((:CreateFileW, "kernel32"), stdcall, Ptr{Cvoid},
                  (Ptr{UInt16}, UInt32, UInt32, Ptr{Cvoid}, UInt32, UInt32, Ptr{Cvoid}),
                  wide, 0x80000000, 0, C_NULL, 3, 0x80, C_NULL)       # GENERIC_READ, no sharing, OPEN_EXISTING
        h == Ptr{Cvoid}(typemax(UInt)) && return true                 # INVALID_HANDLE_VALUE: someone has it open
        ccall((:CloseHandle, "kernel32"), stdcall, Cint, (Ptr{Cvoid},), h)
        return false
    end
    return !isempty(who_has_open(path))
end

"""
For the tests (plan 24): end this process at the step `name`, as a kill does, when the
environment variable `LBD_CRASH_AT` names it; otherwise nothing. The names are the same in every
language (tests/crosslang/README.md, "File safety"). `files`: open HDF5 files to flush first, so
the step's changes are in the file as a kill right after them would leave them. The process is
killed, not exited (an exit lets HDF5 close its files cleanly, clearing the mark a kill leaves).
"""
function crash_point(name::AbstractString, files...)
    if get(ENV, "LBD_WAIT_AT", "") == name        # for the tests: wait here while another program acts
        touch(joinpath(ENV["LBD_WAIT_DIR"], "waiting"))
        deadline = time() + 300
        while !isfile(joinpath(ENV["LBD_WAIT_DIR"], "go")) && time() < deadline
            sleep(0.02)
        end
    end
    get(ENV, "LBD_CRASH_AT", "") == name || return
    foreach(flush, files)
    if Sys.iswindows()
        process = ccall((:GetCurrentProcess, "kernel32"), stdcall, Ptr{Cvoid}, ())
        ccall((:TerminateProcess, "kernel32"), stdcall, Cint, (Ptr{Cvoid}, UInt32), process, 3)
    end
    ccall(:_exit, Cvoid, (Cint,), 3)
end

# Repair a finished file left with HDF5's mark (spec §7.1): a copy beside it, the mark cleared on
# the copy, the copy read back, then put in the file's place (`keep`: beside it, "(repaired)").
function repair(path::AbstractString, keep::Bool)
    name = basename(path)
    refuse_held(path)                  # first: a program holding it may keep others from reading it
    marked(path) || throw(LBDError("$name has no HDF5 \"open for writing\" mark: HDF5 opens it as it is, so there is " *
                                   "nothing to repair"))
    before = (filesize(path), mtime(path))
    tmp = temporary_name(path)
    try
        cp(path, tmp; force=true)
        crash_point("repair.copied")
        clear_write_flags!(tmp)
        crash_point("repair.cleared")
        try
            Base.CoreLogging.with_logger(Base.CoreLogging.NullLogger()) do    # only "does it read"
                info(tmp)
                h5open(tmp, "r") do f            # every object's header, not only the description's
                    visit(g) = for k in keys(g)
                        obj = g[k]
                        obj isa HDF5.Group ? visit(obj) : close(obj)
                    end
                    visit(f)
                end
            end
        catch e
            throw(LBDError("$name was being changed when its program stopped, and HDF5 had written only part of it " *
                           "then, so it can't be read back even without the mark ($(sprint(showerror, e))). The file " *
                           "is kept as it is; a copy or backup of it may hold it whole"))
        end
        refuse_held(path)
        (filesize(path), mtime(path)) == before ||
            throw(LBDError("$name changed while it was repaired; nothing was replaced. Try again."))
        stem, ext = splitext(path)
        target = keep ? free_name("$stem (repaired)$ext") : String(path)
        replace_file(tmp, target)
        return target
    finally
        isfile(tmp) && rm(tmp; force=true)
    end
end

function refuse_held(path)
    who = held_by(path)
    who === nothing || throw(LBDError("$(basename(path)) is open in $who; close it there, then repair it."))
end

"Clear the superblock's write flags of `path` and fix its checksum (as `h5clear -s`)."
function clear_write_flags!(path)
    body = superblock(path)
    body === nothing && throw(LBDError("$(basename(path)): its HDF5 header can't be repaired here"))
    body[12] = 0x00
    Base.open(path, "r+") do io
        write(io, body)
        write(io, htol(lookup3(body)))
    end
    return path
end
