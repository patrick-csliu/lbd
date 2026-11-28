% Uses: lbd.Dataset, Plot, Style, save
% ---- mock data for the example: S21(power, freq) of a resonator ----
power = -60:20:0;                                       % dBm
freq = linspace(6.984e9, 7.006e9, 441);                 % Hz: store base units, prefixes come later
f0 = 7.0e9 - 2e6 * ((power' + 60) / 60) .^ 2;           % the resonance shifts at high power
s21 = 1 - 0.9 ./ (1 + 2i * (freq - f0) / 1e6);

d = lbd.Dataset("Resonator R7 power sweep");
d.addAxis("power", power, Unit="dBm", Label="Power");
d.addAxis("freq", freq, Unit="Hz", Label="Frequency");
d.addValue("S21", s21, ["power" "freq"], Label="$S_{21}$");

% ---- the figure, saved with the data: one curve per power, |S21| in dB ----
d.Plot = struct("kind", "curve", "values", {{"S21"}}, "complex", "db", "series", "power");
% matplotlib's settings have dots in their names ("legend.loc"), so this style is given as JSON text.
d.Style = '{"quantities": {"freq": {"prefix": "M"}}, "rcparams": {"legend.loc": "lower left"}}';
d.save("sweep.lbd");
