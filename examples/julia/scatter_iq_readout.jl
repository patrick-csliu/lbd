# Uses: LBD.Dataset, d.plot, d.style, LBD.save
using LBD

# ---- mock data for the example: 1000 shots for each prepared state ----
u = zeros(4000); x = 1                              # pseudo-random numbers, made the same way in
for k in 1:4000                                     # every language, so each tab makes the same data
    global x = mod(48271 * x, 2147483647)
    u[k] = x / 2147483647
end
noise = sqrt.(-2 .* log.(u[1:2000])) .* exp.(2im * pi .* u[2001:4000])   # Box-Muller: complex normal
centres = [0.6e-3 + 0.2e-3im, -0.1e-3 + 0.55e-3im]                      # V, for |0> and |1>
iq = centres .+ 0.12e-3 .* permutedims(reshape(noise, 1000, 2))         # size (state, shot)

d = LBD.Dataset("Single-shot readout")
add_axis!(d, "state", [0, 1]; label="Prepared state")
add_axis!(d, "shot", collect(0:999); label="Shot")
add_value!(d, "IQ", iq, ["state", "shot"]; unit="V", label="IQ")       # one complex value

# ---- the figure, saved with the data: real against imaginary part, coloured by the state ----
d.plot = Dict("kind" => "scatter", "values" => ["IQ"], "complex" => "iq", "color" => "state",
              "axes" => Dict("xlabel" => "I (mV)", "ylabel" => "Q (mV)"))   # a typed label is the whole label
d.style = Dict("quantities" => Dict("IQ.iq" => Dict("prefix" => "m")),
               "rcparams" => Dict("legend.loc" => "upper right"))
LBD.save("readout.lbd", d)
