# Measured data is write-once (plan 31).
#
# A save onto an existing file (`LBD.save(path, d)`) or a write into a file opened with
# `LBD.open(path; mode="r+")` needs `overwrite=true` when it would change measured data: a
# measured point's number (NaN equals NaN; a complex number part by part), a measured point made
# unmeasured (mask 1 → 0), a value or axis removed or points dropped, an axis's coordinates, a
# value's axes, a group's order or parents, a unit, an axis's elements or a value's categories.
# Free: filling points never measured (NaN, or mask 0), a new value, more points on an axis after its old ones,
# and everything that isn't measured data (title, description, metadata, labels, the saved view).
# A change made with overwrite=true is noted in the file's root attribute `edited`.
#
# A save compares the file it just wrote with the existing one, both read through `LBD.open`, so
# both are compared as a reader sees them (masks, Bool, old-form files): the structure first, then
# the data block by block. On a 77 MB file (one complex value, 2000 × 2400 points, every point the
# same, so all of it is read) the compare took about 0.4 s on the development computer (Windows,
# SSD), next to about 0.15 s for writing the file: a save onto it took about 0.55 s in all.

const EDITED_FIRST = 10            # entries of `edited` kept from the start ...
const EDITED_LAST = 40             # ... and from the end, with {"more": n} between them
const COMPARE_BLOCK = 2^22         # numbers compared per read (two blocks and masks in memory)

# ---- the record: root attribute `edited` -----------------------------------------------------

# The `edited` list of an open file, as plain Julia (OrderedDicts); a file without it: empty.
function read_edited(f, path)
    haskey(attributes(f), "edited") || return Any[]
    text = attr_str(f, "edited")
    parsed = try
        JSON3.read(text)
    catch e
        e isa ArgumentError || rethrow()       # JSON3 reports invalid JSON as ArgumentError
        nothing
    end
    if !(parsed isa JSON3.Array && all(x -> x isa JSON3.Object, parsed))
        @warn "$(basename(path)): its attribute \"edited\" (the record of changes to its measured data) isn't a " *
              "JSON list of entries; it is ignored, and a save writes LBD's own record in its place"
        return Any[]
    end
    return Any[to_plain(x) for x in parsed]
end

now_text() = Dates.format(now(), dateformat"yyyy-mm-ddTHH:MM:SS") * utc_offset()

edit_entry(changed) = OrderedDict{String,Any}("when" => now_text(), "by" => "julia LBD $PACKAGE_VERSION",
                                              "changed" => Any[String(c) for c in changed])

is_more(e) = e isa AbstractDict && length(e) == 1 && haskey(e, "more")

# `list` with `entry` added, capped: the first 10 and the last 40 entries, and {"more": n} between
# them, n counting every entry left out so far (an HDF5 attribute holds about 64 KB).
function with_entry(list, entry)
    entries = Any[]
    more = 0
    for e in list
        if is_more(e)
            more += Int(e["more"])
        else
            push!(entries, e)
        end
    end
    push!(entries, entry)
    if length(entries) > EDITED_FIRST + EDITED_LAST
        more += length(entries) - EDITED_FIRST - EDITED_LAST
        entries = vcat(entries[1:EDITED_FIRST], entries[end-EDITED_LAST+1:end])
    end
    more == 0 && return entries
    k = min(EDITED_FIRST, length(entries))
    return vcat(entries[1:k], Any[OrderedDict{String,Any}("more" => more)], entries[k+1:end])
end

with_edit(list, changed) = with_entry(list, edit_entry(changed))

function write_edited!(f, list)
    haskey(attributes(f), "edited") && delete_attribute(f, "edited")
    isempty(list) || write_str_attr(f, "edited", JSON3.write(list))
end

# ---- what counts as changing measured data ---------------------------------------------------

# A point holds nothing yet: NaN (a complex number: either part NaN, as numpy and MATLAB's isnan
# say; MATLAB writes a missing complex point as NaN+0i). Every other point is measured,
# unless the value has a mask (`measured`), which then says it.
never_measured(x::AbstractFloat) = isnan(x)
never_measured(x::Complex) = isnan(x)
never_measured(x) = false

same_number(a::Complex, b::Complex) = same_number(real(a), real(b)) && same_number(imag(a), imag(b))
same_number(a::AbstractFloat, b::AbstractFloat) = a == b || (isnan(a) && isnan(b))
same_number(a, b) = a == b

# Whether `new` (and its mask `mnew`, nothing: every point measured) changes a point measured in
# `old` (mask `mold`; nothing: every point that isn't NaN).
function changed_points(old::AbstractArray, new::AbstractArray, mold, mnew)
    for i in eachindex(old)
        (mold === nothing ? !never_measured(old[i]) : mold[i]) || continue
        mnew === nothing || mnew[i] || return true           # measured made unmeasured
        same_number(old[i], new[i]) || return true
    end
    return false
end

# `a` starts with every entry of `b`'s first length(a) (more points after them are growth).
function starts_like(a, b)
    a === nothing && return b === nothing
    b === nothing && return false
    length(b) >= length(a) || return false
    return all(i -> same_number(a[i], b[i]), eachindex(a))
end

value_shape(v::Value) = v.data isa OnDisk || v.data === nothing ? Tuple(v.shape) :
                        v.data isa AbstractArray ? size(v.data) : ()

# What `new` changes of `old`'s structure (names, shapes, dtypes, units, elements, categories,
# axes, groups' order and parents), as "values/name", "axes/name" and "axes/group". `new` may be
# a dataset in memory (`dry_run`).
function structure_changes(old::Dataset, new::Dataset)
    out = String[]
    add(key) = key in out || push!(out, key)
    for (name, a) in old.axes
        b = get(new.axes, name, nothing)
        if b === nothing || a.group != b.group || a.unit != b.unit || !starts_like(a.elements, b.elements) ||
           !starts_like(collect(a.data), collect(b.data))
            add("axes/$name")
        end
        if b !== nothing && a.group == b.group && !starts_like(a.parent, b.parent)
            add("axes/$(a.group)")
        end
    end
    for (name, g) in old.groups
        h = get(new.groups, name, nothing)
        (h === nothing || h.order != g.order) && add("axes/$name")
    end
    for (name, v) in old.values
        w = get(new.values, name, nothing)
        sv, sw = value_shape(v), value_shape(w === nothing ? v : w)
        if w === nothing || w.dtype != v.dtype || w.unit != v.unit || w.axes != v.axes || w.dims != v.dims ||
           w.point_shape != v.point_shape || !isequal(w.elements, v.elements) || !isequal(w.categories, v.categories) ||
           length(sw) != length(sv) || any(sw .< sv)
            add("values/$name")
        end
    end
    return out
end

# Whether the data of `w` changes a point measured in `v` (both opened with LBD.open, `v`'s shape
# within `w`'s), read block by block, stopping at the first difference.
function data_changed(v::Value, w::Value)
    s = Tuple(v.shape)
    any(iszero, s) && return false
    boxes = if isempty(s)
        [UnitRange{Int}[]]
    else
        slice = prod(s[1:end-1]; init=1)
        step = max(1, COMPARE_BLOCK ÷ slice)
        [UnitRange{Int}[(1:n for n in s[1:end-1])..., lo:min(lo + step - 1, s[end])] for lo in 1:step:s[end]]
    end
    for box in boxes
        a = read_box(v.data, box)
        b = read_box(w.data, box)
        ma = v.measured isa OnDisk ? read_box(v.measured, box) : nothing
        mb = w.measured isa OnDisk ? read_box(w.measured, box) : nothing
        changed_points(a, b, ma, mb) && return true
    end
    return false
end

# What `new` changes of the measured data in `old` (both opened with LBD.open): the structure,
# then each value's data; at most `limit` names.
function measured_changes(old::Dataset, new::Dataset; limit::Int=typemax(Int))
    changed = structure_changes(old, new)
    for (name, v) in old.values
        length(changed) >= limit && break
        key = "values/$name"
        key in changed && continue
        data_changed(v, new.values[name]) && push!(changed, key)
    end
    return changed
end

quietly(f) = Base.CoreLogging.with_logger(f, Base.CoreLogging.NullLogger())

# ---- the messages ----------------------------------------------------------------------------

function save_refusal(path, changed)
    name = basename(path)
    stem, ext = splitext(name)
    list = join(changed[1:min(5, end)], "; ") * (length(changed) > 5 ? "; …" : "")
    return "$name already holds measured data, and this save would change it ($list). Save to a new name, " *
           "e.g. LBD.save(\"$stem fixed$ext\", d), or if you mean to replace the measured data: " *
           "LBD.save(\"$name\", d; overwrite=true)"
end

write_refusal(path, key) = "$(basename(path)): this write would change measured points of $key. Open it with " *
    "LBD.open(\"$(basename(path))\"; mode=\"r+\", overwrite=true) to change measured data, or write only into " *
    "points not measured yet"

# Why an existing file a save would replace can't be compared: held by another program, marked by
# HDF5 as open for writing, or not an LBD file (`e`: what reading it said).
function unreadable_target(path, e)
    name = basename(path)
    if marked(path) && held_by(path; wait=0) === nothing
        return LBDError("$name exists, but HDF5 still marks it as open for writing (its program stopped while " *
                        "changing it), so this save can't check the measured data in it. LBD.recover(\"$path\") " *
                        "repairs it, then save again; or LBD.save(\"$name\", d; overwrite=true) replaces it")
    end
    if file_busy(path)
        who = who_has_open(path)
        return LBDError("couldn't write $name: it is open in $(isempty(who) ? "another program" : who); close it " *
                        "there and save again.")
    end
    reason = e isa LBDError || e isa LBDVersionError ? e.msg : first(split(sprint(showerror, e), '\n'))
    return LBDError("$name exists and can't be read as an LBD file ($reason); LBD.save(\"$name\", d; " *
                    "overwrite=true) replaces it")
end

# A save's check (`save`): what the finished temporary file `tmp` changes of the measured data in
# the existing `target`. Refused without `overwrite`; with it, the list (empty: nothing measured
# changes, or the target can't be read and is replaced whole).
function changes_to_measured(target, tmp, overwrite::Bool)
    changed = quietly() do
        old = try
            open(target)
        catch e
            overwrite && return String[]
            throw(unreadable_target(target, e))
        end
        try
            new = open(tmp)
            try
                return measured_changes(old, new; limit=overwrite ? typemax(Int) : 6)
            finally
                close(new)
            end
        finally
            close(old)
        end
    end
    isempty(changed) || overwrite || throw(LBDError(save_refusal(target, changed)))
    return changed
end

# `dry_run`'s check: the structure only (cheap), as a problem.
function structure_problem(path, d::Dataset)
    try
        changed = quietly() do
            old = open(path)
            try
                structure_changes(old, d)
            finally
                close(old)
            end
        end
        isempty(changed) && return nothing
        return (where="path", what=save_refusal(path, changed),
                fix="save to a new name, or pass overwrite=true to replace the measured data")
    catch e
        e isa InterruptException && rethrow()
        why = unreadable_target(path, e)
        return (where="path", what=why.msg, fix="save to a new name, or pass overwrite=true to replace the file")
    end
end
