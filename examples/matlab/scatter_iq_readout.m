% Uses: lbd.Dataset, Plot, Style, save
% ---- mock data for the example: 1000 shots for each prepared state ----
u = zeros(1, 4000); x = 1;                          % pseudo-random numbers, made the same way in
for k = 1:4000                                      % every language, so each tab makes the same data
    x = mod(48271 * x, 2147483647);
    u(k) = x / 2147483647;
end
noise = sqrt(-2 * log(u(1:2000))) .* exp(2i * pi * u(2001:4000));   % Box-Muller: complex normal
centres = [0.6e-3 + 0.2e-3i; -0.1e-3 + 0.55e-3i];                  % V, for |0> and |1>
iq = centres + 0.12e-3 * reshape(noise, 1000, 2).';                 % size (state, shot)

d = lbd.Dataset("Single-shot readout");
d.addAxis("state", [0 1], Label="Prepared state");
d.addAxis("shot", 0:999, Label="Shot");
d.addValue("IQ", iq, ["state" "shot"], Unit="V", Label="IQ");      % one complex value

% ---- the figure, saved with the data: real against imaginary part, coloured by the state ----
d.Plot = struct("kind", "scatter", "values", {{"IQ"}}, "complex", "iq", "color", "state", ...
                "axes", struct("xlabel", "I (mV)", "ylabel", "Q (mV)"));   % a typed label is the whole label
d.Style = '{"quantities": {"IQ.iq": {"prefix": "m"}}, "rcparams": {"legend.loc": "upper right"}}';
d.save("readout.lbd");
