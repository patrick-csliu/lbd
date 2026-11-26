# Uses: LBD.Writer, add_axis!, add_value!, write!, writing_status, recover, LBD.load
using LBD

voltage = collect(range(0, 1, 11))                    # V
measure(v) = 0.5 + 2v^2                               # your instrument here

LBD.Writer("ramp.lbd"; title="Signal over voltage") do w     # ramp.lbd.writing until it ends
    add_axis!(w, "voltage", voltage; unit="V")
    add_value!(w, "signal"; axes="voltage", unit="V")  # no data yet: filled point by point
    for (i, v) in enumerate(voltage)
        write!(w; voltage=i, signal=measure(v))       # in the file within half a second
    end
end
println("finished: ", LBD.load("ramp.lbd")["signal"].data[end])

# The same measurement stopped halfway: an error inside the do-block keeps what was written.
try
    LBD.Writer("ramp2.lbd"; title="Signal over voltage") do w
        add_axis!(w, "voltage", voltage; unit="V")
        add_value!(w, "signal"; axes="voltage", unit="V")
        for (i, v) in enumerate(voltage)
            i == 7 && error("the instrument stopped answering")
            write!(w; voltage=i, signal=measure(v))
        end
    end
catch e
    println("stopped: ", e.msg)
end
println("status: ", writing_status("ramp2.lbd.writing"))

recover("ramp2.lbd.writing")                          # -> ramp2.lbd, with every point written
d = LBD.load("ramp2.lbd")
println("recovered: ", count(!isnan, d["signal"].data), " of ", length(voltage), " points")
