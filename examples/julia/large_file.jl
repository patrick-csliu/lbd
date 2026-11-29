# Uses: LBD.open, LBD.OnDisk
using LBD

# A file to read from: 200 voltages × 5000 frequencies (8 MB; yours may be many GB).
voltage = collect(range(0, 1, 200))
freq = collect(range(1e6, 2e6, 5000))
d = LBD.Dataset("Signal over frequency and voltage")
add_axis!(d, "voltage", voltage; unit="V")
add_axis!(d, "freq", freq; unit="Hz")
add_value!(d, "signal", cos.(voltage .* freq' ./ 1e5), ["voltage", "freq"]; unit="V")
LBD.save("large.lbd", d)

LBD.open("large.lbd") do d                            # the structure now; the data stays in the file
    s = d["signal"].data                              # an LBD.OnDisk: reads only what you index
    println("shape: ", size(s), " - nothing read yet")
    row = s[101, :]                                   # one voltage: 5000 numbers read
    println("row at ", round(d.axes["voltage"].data[101], digits=3), " V: ", size(row),
            " first ", round(row[1], digits=3))
    println("one point: ", round(s[101, 2501], digits=3))
end                                                   # closed here; what was read stays usable
