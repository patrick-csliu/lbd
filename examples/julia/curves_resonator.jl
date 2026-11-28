# Uses: LBD.Dataset, d.plot, d.style, LBD.save
using LBD

# ---- mock data for the example: S21(power, freq) of a resonator ----
power = collect(-60.0:20:0)                             # dBm
freq = collect(range(6.984e9, 7.006e9, 441))            # Hz: store base units, prefixes come later
f0 = 7.0e9 .- 2e6 .* ((power .+ 60) ./ 60) .^ 2         # the resonance shifts at high power
s21 = 1 .- 0.9 ./ (1 .+ 2im .* (freq' .- f0) ./ 1e6)

d = LBD.Dataset("Resonator R7 power sweep")
add_axis!(d, "power", power; unit="dBm", label="Power")
add_axis!(d, "freq", freq; unit="Hz", label="Frequency")
add_value!(d, "S21", s21, ["power", "freq"]; label="\$S_{21}\$")

# ---- the figure, saved with the data: one curve per power, |S21| in dB ----
d.plot = Dict("kind" => "curve", "values" => ["S21"], "complex" => "db", "series" => "power")
d.style = Dict("quantities" => Dict("freq" => Dict("prefix" => "M")),
               "rcparams" => Dict("legend.loc" => "lower left"))   # matplotlib's setting, by its name
LBD.save("sweep.lbd", d)
