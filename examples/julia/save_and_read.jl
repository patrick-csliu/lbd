# Uses: LBD.Dataset, add_axis!, add_value!, LBD.save, LBD.info, LBD.load
using LBD

voltage = [0.0, 0.5, 1.0]                             # V
freq = collect(range(1e6, 2e6, 101))                  # Hz: store base units, not MHz
signal = exp.(-((freq' .- 1.4e6 .- 0.2e6 .* voltage) ./ 1e5) .^ 2)   # (voltage, freq)

d = LBD.Dataset("Signal over frequency and voltage")
add_axis!(d, "voltage", voltage; unit="V", label="Voltage")
add_axis!(d, "freq", freq; unit="Hz", label="Frequency")
add_value!(d, "signal", signal, ["voltage", "freq"]; unit="V", label="Signal")
d.meta["sample"] = "A"                                # settings: numbers, text, lists, groups
d.meta["amplifier"] = Dict("gain_dB" => 20, "bandwidth_Hz" => 1e6)
LBD.save("signal.lbd", d)

header = LBD.info("signal.lbd")                       # names, units, metadata: no data read
println(header.title)
println("axes: ", collect(keys(header.axes)), " values: ", collect(keys(header.values)))
println("gain: ", header.meta["amplifier"]["gain_dB"], " dB")

d = LBD.load("signal.lbd")                            # everything, data included
s = d["signal"]
println("signal: ", size(s.data), " in ", s.unit, " over ", s.axes)
println("highest at ", d.axes["freq"].data[argmax(s.data[3, :])], " Hz for 1 V")
