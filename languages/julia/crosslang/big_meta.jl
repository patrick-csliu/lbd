# The large-metadata check (tests/crosslang/README.md, "Metadata over 64 KB"): a 100 000-number
# metadata array refused when set, on a dataset and on the Writer (each message printed after
# "refused: "); FILE, an older writer's file holding one, loaded, changed and saved to
# OUT/bigmeta.lbd.
using LBD

file, out = ARGS[1], ARGS[2]
mkpath(out)
big = collect(0.0:99999.0)
for target in (LBD.Dataset(), LBD.Writer(joinpath(out, "refused.lbd")))
    try
        target.meta = Dict("big_array" => big)
    catch e
        e isa LBDError || rethrow()
        println("refused: ", e.msg)
    end
end
d = LBD.load(file)
d.title = "edited by julia"
LBD.save(joinpath(out, "bigmeta.lbd"), d)
