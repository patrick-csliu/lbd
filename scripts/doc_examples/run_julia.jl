# Run the Julia documentation blocks listed in ARGS[1] (see scripts/check_doc_examples.py).
using JSON3, LBD

const PRELUDE = """
using LBD
f = collect(range(4e9, 8e9, 401)); p = collect(-40.0:4:0)
s21 = exp.(1im .* (p * f') .* 1e-10)
t = collect(range(0, 1e-6, 201)); v = sin.(2e7 .* t); counts = collect(1:201)
d = LBD.Dataset("prelude")
add_axis!(d, "power", p; unit="dBm"); add_axis!(d, "freq", f; unit="Hz"); add_axis!(d, "t", t; unit="s")
WITHVALUES
LBD.save("sweep.lbd", d; overwrite=true); LBD.save("run.lbd", d; overwrite=true)   # the prelude owns these files
let e = LBD.Dataset("Voltage sweep"), vv = collect(range(-1.0, 1, 11))   # a file in general words (plan 25)
    add_axis!(e, "voltage", vv; unit="V"); add_axis!(e, "freq", f; unit="Hz")
    add_value!(e, "signal", exp.(1im .* (vv * f') .* 1e-9), ["voltage", "freq"])
    LBD.save("signal.lbd", e; overwrite=true); LBD.save("big.lbd", e; overwrite=true)
end
temperatures = [10, 20]; out = mkpath("out"); measure(T) = ones(401)
"""
const VALUES = """add_value!(d, "S21", s21, ["power", "freq"]); add_value!(d, "trace", v, "t")"""

# The prelude's files a block makes itself (the first call naming the file saves it): on a reader's
# computer they are new, so the block starts without the prelude's copy (a save over different
# measured data is refused: plan 31).
function made_here(code)
    made = String[]
    for m in eachmatch(r"save\(\s*\"([^\"]+\.lbd)\"", code)
        name = String(m.captures[1])
        first = match(Regex("(\\w+)\\(\\s*\"" * replace(name, "." => "\\.") * "\""), code)
        first !== nothing && first.captures[1] == "save" && push!(made, name)
    end
    unique(made)
end

blocks = JSON3.read(read(ARGS[1], String))
cd(mktempdir())
write("thesis.lbd.json", """{"lbd_style": 4, "name": "thesis", "rcparams": {"figure.figsize": [4.72, 3.54]}}""")   # a style file
fails = 0
for b in blocks
    code = String(b.code)
    if occursin("->", code) || occursin("mutable struct", code) || occursin("::AbstractString", code)
        println("sig  ", b.where); continue
    end
    global fails
    err = nothing
    home = pwd()
    for prelude in (replace(PRELUDE, "WITHVALUES" => ""), replace(PRELUDE, "WITHVALUES" => VALUES))
        m = Module()
        own = get(b, :own_folder, false)               # an example file: an empty folder of its own
        own && cd(mktempdir(home; cleanup=false))
        try
            Base.include_string(m, prelude)
            foreach(n -> rm(n; force=true), made_here(code))   # a file the block makes itself: new to a reader
            Base.include_string(m, code)
            err = nothing; break
        catch e
            err = sprint(showerror, e)
        finally
            cd(home)
        end
    end
    if err === nothing
        println("ok   ", b.where)
    else
        fails += 1; println("FAIL ", b.where, " ", first(split(err, "\n")))
    end
end
println("$(length(blocks) - fails)/$(length(blocks)) ok")
