# Uses: LBD.Dataset, d.plot, d.style, LBD.save
using LBD

# ---- mock data for the example: |S21| of a resonator against power and frequency ----
power = collect(range(-60, 0, 31))                             # dBm
freq = collect(range(6.990e9, 7.010e9, 401))                   # Hz
f0 = 7.0e9 .- 2e6 .* max.((power .+ 20) ./ 20, 0) .^ 2
s21 = 1 .- 0.9 ./ (1 .+ 2im .* (freq' .- f0) ./ 1e6)

d = LBD.Dataset("Resonator power sweep")
add_axis!(d, "power", power; unit="dBm", label="Power")
add_axis!(d, "freq", freq; unit="Hz", label="Frequency")
add_value!(d, "S21", s21, ["power", "freq"]; label="\$S_{21}\$")

# ---- how the file should be plotted: what to draw, the style, and the calls ----
# Positions are the file's numbers (Hz and dBm here), whatever unit prefix the axis shows.
d.plot = Dict("kind" => "heatmap", "values" => ["S21"], "complex" => "db", "calls" => [
    # Rectangle((x, y), width, height): from 6997.5 MHz and -21 dBm, 3 MHz wide, 22 dB high
    Dict("patch" => "Rectangle", "args" => [[6997.5e6, -21], 3e6, 22],
         "kwargs" => Dict("fill" => false, "ec" => "white", "lw" => 1.0)),
    Dict("method" => "text", "args" => [6997.6e6, -24, "frequency shift"],
         "kwargs" => Dict("color" => "white", "va" => "top")),
])
d.style = Dict("quantities" => Dict("freq" => Dict("prefix" => "M")))   # show the frequency in MHz
LBD.save("power_sweep.lbd", d)
