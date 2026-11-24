# The shared broken-file cases (tests/crosslang/broken.py, plan 23): every language's reader
# reads, warns or refuses alike, with words that say what happened. The files and the table are
# made by Python (h5py); run through `uv run` (or set LBD_PYTHON to a Python with h5py).

const BROKEN_SCRIPT = normpath(joinpath(@__DIR__, "..", "..", "..", "tests", "crosslang", "broken.py"))

# What is wrong with an outcome (nothing: right), as broken.py's judge().
function judge_broken(file, entry, err, warns)
    wrong = judge_one(file, entry, err, warns)
    # what the case allows Julia to do instead (an HDF5 that can't do better)
    if wrong !== nothing && haskey(entry, "instead") && haskey(entry["instead"], "julia")
        judge_one(file, merge(entry, entry["instead"]["julia"]), err, warns) === nothing && return nothing
    end
    return wrong
end

function judge_one(file, entry, err, warns)
    expect, words = entry["expect"], String.(entry["words"])
    stem = split(file, ".")[1]
    missing_words(text) = (t = lowercase(replace(replace(text, file => "<file>"), stem => "<file>"));
                           [w for w in words if !occursin(lowercase(w), t)])
    if expect == "refuse"
        err === nothing && return "read it; it must be refused naming $words"
        lost = missing_words(err)
        return isempty(lost) ? nothing : "refused, but the message doesn't name $lost: $err"
    end
    err === nothing || return "refused it ($err); it must be read"
    if expect == "read"
        return isempty(warns) ? nothing : "warned $warns; it must read without a warning"
    elseif expect == "warn"
        isempty(warns) && return "read without a warning; it must warn naming $words"
        lost = missing_words(join(warns, " "))
        return isempty(lost) ? nothing : "warned without naming $lost: $warns"
    end
    return nothing
end

# Run f() and return (value or nothing, the error text or nothing, the warnings' texts).
function outcome(f)
    value, err = nothing, nothing
    logs, _ = Test.collect_test_logs() do
        try
            value = f()
        catch e
            err = e isa LBDError || e isa LBDVersionError ? e.msg : sprint(showerror, e)
        end
    end
    return value, err, String[string(l.message) for l in logs if l.level >= Base.CoreLogging.Warn]
end

@testset "broken files: the shared cases (tests/crosslang/broken.py)" begin
    dir = mktempdir()
    py = get(ENV, "LBD_PYTHON", "python")
    made = try
        success(pipeline(`$py $BROKEN_SCRIPT $dir`; stdout=devnull, stderr=devnull))
    catch
        false
    end
    if !made
        @warn "the broken-file cases were not run: making them needs Python with h5py ($py $BROKEN_SCRIPT failed). " *
              "Run the tests through `uv run`, or set LBD_PYTHON"
        @test_skip "broken-file cases"
    else
        table = LBD.JSON3.read(read(joinpath(dir, "cases.json"), String), Dict{String,Any})
        problems = String[]
        for file in sort(collect(keys(table)))
            entry = table[file]
            path = joinpath(dir, file)
            d, err, warns = outcome(() -> LBD.load(path; quiet=true))
            wrong = judge_broken(file, entry, err, warns)
            wrong === nothing || push!(problems, "$file: $wrong")
            if get(entry, "save", nothing) !== nothing && d !== nothing
                target = joinpath(dir, "saved-" * replace(file, ".writing" => ""))
                _, serr, _ = outcome(() -> LBD.save(target, d))
                if entry["save"] == "refuse"
                    if serr === nothing
                        push!(problems, "$file: saved; the save must be refused naming $(entry["save_words"])")
                    else
                        lost = [w for w in entry["save_words"] if !occursin(lowercase(w), lowercase(serr))]
                        isempty(lost) || push!(problems, "$file: the save's refusal doesn't name $lost: $serr")
                        isfile(target * ".rescue") || push!(problems, "$file: refused to save, but kept nothing in a rescue file")
                    end
                elseif entry["save"] == "keep-created"
                    if serr !== nothing
                        push!(problems, "$file: the save was refused ($serr); it must keep `created` unchanged")
                    else
                        was = h5open(f -> read_attribute(f, "created"), path)
                        now_ = h5open(f -> read_attribute(f, "created"), target)
                        was == now_ || push!(problems, "$file: created was $(repr(was)), saved as $(repr(now_))")
                    end
                end
            end
            # recover_values: a file being written, recovered; repair_values: a finished file with
            # HDF5's mark, repaired in place by recover; then the values it holds
            values = get(entry, "recover_values", get(entry, "repair_values", nothing))
            if values !== nothing
                out, rerr, _ = outcome(() -> recover(path))
                if rerr !== nothing
                    push!(problems, "$file: recover failed: $rerr")
                else
                    r = LBD.load(out)
                    for (name, want) in values
                        data = r[name].data
                        got = ndims(data) == 1 ? Any[collect(data)...] :
                              Any[collect(data[i, :]) for i in axes(data, 1)]
                        got == want || push!(problems, "$file: recovered $name is $got, not $want")
                    end
                end
            end
        end
        isempty(problems) || println("broken-file cases:\n  " * join(problems, "\n  "))
        @test isempty(problems)
    end
end
