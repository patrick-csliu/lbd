# Uses: LBD.Dataset, d.plot, d.style, LBD.save
using LBD

# ---- mock data for the example: 4000 shots, half in |0>, half in |1> (in mV) ----
u = zeros(8000); x = 1                              # pseudo-random numbers, made the same way in
for k in 1:8000                                     # every language, so each tab makes the same data
    global x = mod(48271 * x, 2147483647)
    u[k] = x / 2147483647
end
r = sqrt.(-2 .* log.(u[1:4000])); a = 2pi .* u[4001:8000]   # Box-Muller: normal noise
c0, c1, sigma = [0.6, 0.2], [-0.1, 0.55], 0.12
centre = vcat(repeat(c0', 2000), repeat(c1', 2000))
shots = centre .+ sigma .* hcat(r .* cos.(a), r .* sin.(a))   # (shot, I/Q)

bins = floor.(Int, (shots .+ 0.5) ./ 0.02)          # 80 × 80 bins of 0.02 mV from -0.5 mV
counts = zeros(80, 80)                              # rows: Q, columns: I
for (i, q) in eachrow(bins)
    (0 <= i < 80 && 0 <= q < 80) && (counts[q + 1, i + 1] += 1)
end
centres_mv = -0.5 .+ 0.02 .* ((0:79) .+ 0.5)

d = LBD.Dataset("Single-shot readout")
add_axis!(d, "I", centres_mv .* 1e-3; unit="V")     # stored in volts
add_axis!(d, "Q", centres_mv .* 1e-3; unit="V")
add_value!(d, "counts", counts, ["Q", "I"]; label="Counts")

# ---- the figure, saved with the data: annotations in the units shown on the axes (mV) ----
middle = (c0 .+ c1) ./ 2
slope = -(c1[1] - c0[1]) / (c1[2] - c0[2])          # the threshold is perpendicular to c0 -> c1
white = Dict("color" => "white")
circle = Dict("fill" => false, "ec" => "white", "ls" => "--")
annotations = [
    Dict("method" => "plot", "args" => [[c0[1], c1[1]], [c0[2], c1[2]]],
         "kwargs" => Dict("marker" => "x", "ls" => "", "color" => "white")),
    Dict("method" => "text", "args" => [c0[1] + 0.05, c0[2] + 0.05, "\$|0\\rangle\$"], "kwargs" => white),
    Dict("method" => "text", "args" => [c1[1] + 0.05, c1[2] + 0.05, "\$|1\\rangle\$"], "kwargs" => white),
    Dict("patch" => "Circle", "args" => [c0, 2sigma], "kwargs" => circle),
    Dict("patch" => "Circle", "args" => [c1, 2sigma], "kwargs" => circle),
    Dict("method" => "axline", "args" => [middle], "kwargs" => Dict("slope" => slope, "color" => "white", "lw" => 0.8)),
    Dict("method" => "annotate", "args" => ["2000 shots per state"],
         "kwargs" => Dict("xy" => [0.03, 0.04], "xycoords" => "axes fraction", "color" => "white")),
]
d.plot = Dict("kind" => "heatmap", "values" => ["counts"], "annotations" => annotations)
d.style = Dict("quantities" => Dict("I" => Dict("prefix" => "m"), "Q" => Dict("prefix" => "m")))
LBD.save("single_shot.lbd", d)
