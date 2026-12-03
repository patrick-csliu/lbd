# One step of LBD in a child Julia, for the tests that run every language together (plan 24).
#
#     julia --project=languages/julia together.jl KIND FOLDER
#
# The same KINDs, with the same files and words, as together.py and together.m: see
# together_helpers.py. LBD_CRASH_AT names a step where the child is killed.
using LBD, Logging
const JSON3 = LBD.JSON3

kind, folder = ARGS
p = joinpath(folder, "f.lbd")

# Load the file; a .writing file, or a finished one with HDF5's mark, recovered first.
function check_one(path)
    how = "loaded"
    d = try
        if endswith(path, ".writing")
            how, path = "recovered", recover(path)
        elseif LBD.marked(path)
            how, path = "repaired", recover(path)
        end
        LBD.load(path)
    catch e
        return Dict("how" => "error", "error" => sprint(showerror, e))
    end
    y = [isnan(v) ? nothing : v for v in Float64.(d["y"].data)]
    return Dict("how" => how, "file" => basename(path), "y" => y, "id" => d.id,
                "tags" => sort(d.labels.tags), "star" => d.labels.star, "title" => d.title,
                "edited" => Any[get(e, "changed", nothing) for e in d.edited])
end

# Every case folder in ROOT: each .lbd and .lbd.writing file read or recovered; the answers in
# <case>/julia.json.
function check(root)
    for case in sort(readdir(root))
        dir = joinpath(root, case)
        isdir(dir) || continue
        names = sort(filter(n -> endswith(n, ".lbd") || endswith(n, ".lbd.writing"), readdir(dir)))
        out = Dict{String,Any}()
        with_logger(NullLogger()) do
            for name in names
                out[name] = check_one(joinpath(dir, name))
            end
        end
        write(joinpath(dir, "julia.json"), JSON3.write(out))
    end
end

if kind == "writer"
    w = LBD.Writer(p; finish_on_copy=get(ENV, "LBD_TEST_COPY", "") == "1",
                   mode=isempty(get(ENV, "LBD_TEST_MODE", "")) ? "x" : ENV["LBD_TEST_MODE"])
    add_axis!(w, "x", [1.0, 2.0, 3.0])
    add_value!(w, "y"; axes="x")
    add_tags!(w, "together")
    for i in 1:3
        write!(w; x=i, y=i + 0.5)          # x: the index of the position (1-based)
    end
    get(ENV, "LBD_TEST_CHANGE", "") == "1" && (w.description = "set after the start")
    close(w)
elseif kind == "save"
    d = LBD.load(p)
    d.title = "saved again"
    LBD.save(p, d)
elseif kind == "edit"
    LBD.set_labels(p; star=true)
elseif kind == "tag"
    LBD.set_labels(p; tags=[ENV["LBD_TEST_TAG"]])
elseif kind == "save_after"
    d = LBD.load(p)
    touch(joinpath(folder, "loaded"))
    t = time()
    while !isfile(joinpath(folder, "go")) && time() - t < 300
        sleep(0.05)
    end
    d.title = "saved by the script"
    println("saved as ", basename(LBD.save(p, d)))
elseif kind == "edit_open"
    LBD.open(p; mode="r+") do o
        o.title = "in place"
        LBD.save(o)
    end
elseif kind == "overwrite"
    d = LBD.load(p)
    d["y"].data[2] = 9.5
    LBD.save(p, d; overwrite=true)
elseif kind == "edit_data"
    LBD.open(p; mode="r+", overwrite=true) do o
        write!(o; x=2, y=9.5)              # x: the index of the position (1-based)
    end
elseif kind == "recover"
    recover(p * ".writing")
elseif kind == "repair"
    recover(p)
elseif kind == "check"
    check(folder)
else
    error("unknown kind $kind")
end
println("done")
