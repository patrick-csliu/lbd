# One step of LBD in a child Julia, for file_safety.jl's kills at each crash point (plan 24):
# LBD_CRASH_AT names the step where the child is killed.
#
#     julia crash_scenario.jl KIND FOLDER
#
# KIND: "writer" (LBD_TEST_COPY=1: finish_on_copy; LBD_TEST_CHANGE=1: the description set after
# the start), "save", "edit" (set_labels), "edit_open" (LBD.open, mode="r+"), "recover",
# "edit_data" (LBD.open, mode="r+", overwrite=true: y changed, plan 31), "repair". The file is
# FOLDER/f.lbd; its y is [1.5, 2.5, 3.5] in every case (edit_data is killed before y is written).
using LBD

kind, folder = ARGS
p = joinpath(folder, "f.lbd")
if kind == "writer"
    w = LBD.Writer(p; flush_every=60, finish_on_copy=get(ENV, "LBD_TEST_COPY", "") == "1")
    add_axis!(w, "x", 1:3)
    add_value!(w, "y"; axes="x")
    add_value!(w, "n"; axes="x", dtype=Int64)
    for i in 1:3
        write!(w; x=i, y=i + 0.5, n=i)
    end
    get(ENV, "LBD_TEST_CHANGE", "") == "1" && (w.description = "set after the start")
    close(w)
elseif kind == "save"
    d = LBD.load(p)
    d.title = "saved again"
    LBD.save(p, d)
elseif kind == "edit"
    LBD.set_labels(p; star=true)
elseif kind == "edit_open"
    LBD.open(p; mode="r+") do o
        o.title = "in place"
        LBD.save(o)
    end
elseif kind == "edit_data"
    LBD.open(p; mode="r+", overwrite=true) do o
        o["y"].data[1] = 9.5
    end
elseif kind == "recover"
    recover(p * ".writing")
elseif kind == "repair"
    recover(p)
end
