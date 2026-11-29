# Uses: add_value! (shape, elements)
using LBD

voltage = collect(range(0, 1, 4))
d = LBD.Dataset("A direction and a 2 × 2 matrix per voltage")
add_axis!(d, "voltage", voltage; unit="V")
direction = hcat(cos.(voltage), sin.(voltage), zeros(4))                        # 4 × 3
add_value!(d, "direction", direction, "voltage"; shape=(3,), elements=["x", "y", "z"])
matrix = zeros(4, 2, 2)                                                         # 4 × 2 × 2
for (k, v) in enumerate(voltage)
    matrix[k, :, :] = [1 v; v 1]
end
add_value!(d, "matrix", matrix, "voltage"; shape=(2, 2), elements=[["A", "B"], ["A", "B"]])
LBD.save("points.lbd", d)

d = LBD.load("points.lbd")
m = d["matrix"]
println("matrix: axes ", m.axes, " data point ", m.point_shape, " data ", size(m.data))
println("its rows and columns: ", join(m.elements[1], " "), " / ", join(m.elements[2], " "))
println("direction at ", round(voltage[3], digits=3), " V: ", round.(d["direction"].data[3, :], digits=3))
println("matrix at 1 V, row B: ", m.data[4, 2, :])
