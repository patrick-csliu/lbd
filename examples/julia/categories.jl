# Uses: add_axis! (elements), add_value! (categories)
using LBD

d = LBD.Dataset("Outcome per state")
add_axis!(d, "state"; elements=["A", "B"])            # named positions: 0 is A, 1 is B
add_axis!(d, "repeat", collect(0:4))
outcome = [0 0 1 0 0                                  # state A, five repeats
           1 1 0 1 1]                                 # state B
add_value!(d, "outcome", outcome, ["state", "repeat"]; categories=["low", "high"])   # 0 low, 1 high
LBD.save("states.lbd", d)

d = LBD.load("states.lbd")
names = d["outcome"].categories
for (k, state) in enumerate(d.axes["state"].elements)
    row = d["outcome"].data[k, :]
    println("state $state: ", join((names[Int(x) + 1] for x in row), " "))   # number x is names[x + 1]
end
println("high in B: ", count(==(findfirst(==("high"), names) - 1), d["outcome"].data[2, :]), " of 5")
