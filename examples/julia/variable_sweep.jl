# Uses: add_group!, add_axis!, add_value!, write!, rows, to_dense
using LBD

d = LBD.Dataset("A frequency window that follows the voltage")
add_group!(d, "sweep")                                # its axes follow, outer to inner
add_axis!(d, "voltage"; group="sweep", unit="V")
add_axis!(d, "freq"; group="sweep", unit="Hz")
add_value!(d, "signal"; axes=["voltage", "freq"], unit="V")   # one entry per (voltage, freq) point

for (k, v) in enumerate([0.0, 0.5, 1.0])
    centre = 1.4e6 + 0.2e6 * v                        # the frequencies are chosen per voltage:
    freq = centre .+ collect(range(-1e5, 1e5, 1 + 2k))    # around the peak, more points each time
    write!(d; voltage=v, freq=freq, signal=exp.(-((freq .- centre) ./ 1e5) .^ 2))   # coordinates
end
LBD.save("window.lbd", d)

d = LBD.load("window.lbd")
println("stored: ", length(d["signal"].data), " points")                # only what was measured
for (v, row) in rows(d, "signal"; by="voltage")
    println("at $v V: ", length(row.axes["freq"].data), " frequencies from ", row.axes["freq"].data[1], " Hz")
end
println("as a rectangle: ", size(to_dense(d, "signal")["signal"].data), " (gaps are NaN)")
