# The names of a saved view (spec §1.5): a view the program sets (`d.plot = ...`) has only these
# top-level names; another name is refused, naming it, with the name it probably means. A view
# read from a file keeps names this LBD doesn't know (a newer LBD or a program wrote them) and
# writes them back unchanged; reading it says so.
#
# The names are in view-names.json next to this file, a copy written by
# scripts/write_view_names.py from Python's lbd.plot.view (the tests check that it is up to
# date): `names`, the top-level names; `paths`, the names inside the groups as paths
# (`axes.title`), used only for the "did you mean". Python, MATLAB and Julia give the same words.

const VIEW_NAMES_FILE = joinpath(@__DIR__, "view-names.json")
const VIEW_NAMES_CACHE = Ref{Union{Nothing,Tuple{Vector{String},Vector{String}}}}(nothing)

# (the view's top-level names, the names inside its groups as paths), read once
function view_names()
    if VIEW_NAMES_CACHE[] === nothing
        data = JSON3.read(read(VIEW_NAMES_FILE, String))
        VIEW_NAMES_CACHE[] = (String.(data["names"]), String.(data["paths"]))
    end
    return VIEW_NAMES_CACHE[]
end

const HINT_CUTOFF = 0.6   # how close a name must be to be offered (difflib's ratio, as Python)

# The number of matching characters of `a` and `b` as Python's difflib.SequenceMatcher counts
# them (autojunk off): the longest common run, then the same on each side of it, added up. Of
# equally long runs, the one that starts first in `a`, then first in `b` (as difflib), so the
# ratio is the same as Python's.
function matching_chars(a::Vector{Char}, b::Vector{Char}, alo::Int, ahi::Int, blo::Int, bhi::Int)
    (alo > ahi || blo > bhi) && return 0
    besti, bestj, bestsize = alo, blo, 0
    run = Dict{Int,Int}()                 # j => length of the run of matches ending at (i - 1, j)
    for i in alo:ahi
        next = Dict{Int,Int}()
        for j in blo:bhi
            a[i] == b[j] || continue
            k = get(run, j - 1, 0) + 1
            next[j] = k
            if k > bestsize
                besti, bestj, bestsize = i - k + 1, j - k + 1, k
            end
        end
        run = next
    end
    bestsize == 0 && return 0
    return bestsize + matching_chars(a, b, alo, besti - 1, blo, bestj - 1) +
           matching_chars(a, b, besti + bestsize, ahi, bestj + bestsize, bhi)
end

# Python's difflib.SequenceMatcher(None, a, b, autojunk=False).ratio(): twice the matching
# characters over both lengths
function name_ratio(a::AbstractString, b::AbstractString)
    ca, cb = collect(a), collect(b)
    total = length(ca) + length(cb)
    total == 0 && return 1.0
    return 2.0 * matching_chars(ca, cb, 1, length(ca), 1, length(cb)) / total
end

# The name of a saved view that `name` (one it doesn't have) probably means, or nothing: the
# closest of the top-level names and the group members (a member matched by its own name,
# `ylabel`, given as its path, `axes.ylabel`), with a ratio of at least 0.6; of equally close
# ones, the first. No list of known mistakes: a name close to none gets no hint.
function view_name_hint(name::AbstractString)
    names, paths = view_names()
    best, best_ratio = nothing, -1.0
    for path in vcat(names, paths)
        last = occursin('.', path) ? split(path, '.'; limit=2)[2] : path
        r = name_ratio(last, name)
        if r >= HINT_CUTOFF && r > best_ratio
            best, best_ratio = path, r
        end
    end
    return best
end

# Names a view doesn't have, sorted, each with its "did you mean" where one is close:
# 'title' (did you mean 'axes.title'?), 'annotations'
function unknown_view_names_text(names)
    parts = String[]
    for name in sort(String.(collect(names)))
        hint = view_name_hint(name)
        push!(parts, "'$name'" * (hint === nothing ? "" : " (did you mean '$hint'?)"))
    end
    return join(parts, ", ")
end

# A view the program sets: refused when it has a top-level name a view doesn't have. A name the
# dataset's view already has with the same value (read from the file: a newer LBD or a program
# wrote it) is kept, so a view read, changed and set again keeps it.
function check_view_names(x::AbstractDict, current)
    names, _ = view_names()
    unknown = String[]
    for (k, v) in x
        key = string(k)
        key in names && continue
        current isa AbstractDict && haskey(current, key) && isequal(current[key], v) && continue
        push!(unknown, key)
    end
    isempty(unknown) && return
    throw(LBDError("plot: unknown plot setting(s) $(unknown_view_names_text(unknown)); a view's names are " *
                   "$(join(names, ", ")) (see Plot settings)"))
end

# The words for a saved view read from `path` with names this LBD doesn't know (as Python's)
function unknown_view_names_warning(path, spec::AbstractDict)
    names, _ = view_names()
    unknown = [k for k in keys(spec) if !(k in names)]
    isempty(unknown) && return nothing
    return "$(basename(path)): the saved view has setting(s) this LBD doesn't know: " *
           "$(unknown_view_names_text(unknown)). They are kept in the file but not used. If a program wrote " *
           "them, see Plot settings for the names LBD reads; if a newer LBD wrote them, update LBD."
end
