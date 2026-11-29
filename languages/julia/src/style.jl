# The complete style saved with the data (/plot style_base, spec §1.5).
#
# Julia doesn't draw figures, but a file it writes can carry the style LBD draws it with: a
# style file's settings merged over LBD's built-in defaults. The defaults are
# builtin-style.json next to this file, a copy of Python's Style model written by
# scripts/write_builtin_style.py (the tests check that it is up to date); each quantity gets the
# defaults in builtin-quantity.json, written by the same script.

const BUILTIN_STYLE_FILE = joinpath(@__DIR__, "builtin-style.json")
const BUILTIN_QUANTITY_FILE = joinpath(@__DIR__, "builtin-quantity.json")   # one quantity's defaults
const STYLE_SUFFIX = ".lbd.json"
const STYLE_MAX_BYTES = 60_000   # an HDF5 attribute holds at most 64 KB (in the object header)

"""
    set_style!(d, file) -> d

Make this file's figures with the style in a style file (`.lbd.json`), saved whole with the
data: `d.style_name` gets the style's name (its `"name"`, else the file name without
`.lbd.json`) and `d.style_base` the complete style (the file's settings over LBD's built-in
defaults). The file then draws the same figure in LBD Viewer and `lbd.plot` on every computer,
also where that style is missing or different. `d.style` (this file's own changes) stays as it
is.

Style files are made on LBD Viewer's Styles page or with Python's `lbd.plot` (`Style.save`).
Their settings are checked when the file is drawn. A style file of an older LBD (without
`"lbd_style": 4`) is refused: older styles are not converted.

```julia
set_style!(d, "thesis.lbd.json")
LBD.save("sweep.lbd", d)
```
"""
function set_style!(d::Dataset, file::AbstractString)
    name, base = complete_style(file)
    d.style_base = base
    d.style_name = name
    return d
end

# (its name, the complete style) of a style file, as a file stores them (style_name, style_base).
function complete_style(file::AbstractString)
    isfile(file) || throw(LBDError("style file not found: $file"))
    over = read_style_file(file, basename(file))
    # a style file of an older LBD is not read: older styles are not converted (spec §1.5)
    is_older_style(over) && throw(LBDError("$(basename(file)): this style was made by an older LBD " *
        "($(version_words(get(over, "lbd_style", nothing), "style")); this LBD reads version $STYLE_VERSION) and is " *
        "not read: older styles are not converted. Make it again on LBD Viewer's Styles page"))
    name = get(over, "name", nothing)
    name === nothing || name isa AbstractString || throw(LBDError("$(basename(file)): \"name\" must be text"))
    if name === nothing || isempty(strip(name))
        f = basename(file)
        name = endswith(f, STYLE_SUFFIX) ? f[1:end-length(STYLE_SUFFIX)] : splitext(f)[1]
    end
    base = style_merge(read_style_file(BUILTIN_STYLE_FILE, "LBD's built-in style"), over)
    delete!(base, "name")
    # every quantity complete too: its settings over a quantity's defaults, as Python's lbd does
    quantities = get(base, "quantities", nothing)
    if quantities isa AbstractDict
        defaults = read_style_file(BUILTIN_QUANTITY_FILE, "LBD's built-in quantity settings")
        for (k, q) in quantities
            q isa AbstractDict && (quantities[k] = style_merge(defaults, q))
        end
    end
    check_style_size(JSON3.write(base), "$(basename(file)) makes a style that")
    return String(name), base
end

# The JSON object in a style file, keys in the file's order.
function read_style_file(path::AbstractString, what::AbstractString)
    parsed = try
        JSON3.read(read(path, String))
    catch e
        e isa ArgumentError || e isa SystemError || rethrow()   # JSON3: invalid JSON is an ArgumentError
        msg = e isa SystemError ? "can't be read" : "is not a valid style file (JSON): $(sprint(showerror, e))"
        throw(LBDError("$what $msg"))
    end
    parsed isa JSON3.Object ||
        throw(LBDError("$what: a style file must contain a JSON object, e.g. {\"lbd_style\": 4, \"rcparams\": {\"font.size\": 9}}"))
    return to_plain(parsed)
end

# `over` merged into a copy of `base`: objects key by key (deeply), lists and values replaced.
function style_merge(base::AbstractDict, over::AbstractDict)
    out = OrderedDict{String,Any}(k => deepcopy(v) for (k, v) in base)
    for (k, v) in over
        old = get(out, k, nothing)
        out[k] = v isa AbstractDict && old isa AbstractDict ? style_merge(old, v) : deepcopy(v)
    end
    return out
end

function check_style_size(text::AbstractString, what::AbstractString)
    n = sizeof(text)
    n > STYLE_MAX_BYTES && throw(LBDError("$what is $(n ÷ 1000) KB as text; a file holds at most " *
        "$(STYLE_MAX_BYTES ÷ 1000) KB of it (an HDF5 attribute's limit): use fewer settings (e.g. fewer quantities or colours)"))
    return text
end
