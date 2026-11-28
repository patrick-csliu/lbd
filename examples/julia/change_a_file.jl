# Uses: LBD.open, LBD.save, LBD.set_labels, LBD.labels, LBD.info
using LBD

d = LBD.Dataset("Signal over frequency")              # a file measured earlier
add_axis!(d, "freq", collect(range(1e6, 2e6, 101)); unit="Hz")
add_value!(d, "signal", collect(range(0, 1, 101)), "freq"; unit="V")
LBD.save("measured.lbd", d)

LBD.open("measured.lbd"; mode="r+") do d              # "r+": change it in place
    d.meta["checked_by"] = "B"                        # metadata ...
    d.plot = Dict("kind" => "curve", "values" => ["signal"], "axes" => Dict("title" => "Checked"))   # ... and a saved view
    LBD.save(d)                                       # writes those; the data is not rewritten
end

LBD.set_labels("measured.lbd"; star=true, tags=["checked"])   # labels, as the Library shows them

header = LBD.info("measured.lbd")
println("meta: checked_by = ", header.meta["checked_by"])
println("saved view: ", header.plot["kind"], " ", join(header.plot["values"], " "))
labels = LBD.labels("measured.lbd")
println("labels: star ", labels.star, " tags ", labels.tags)
