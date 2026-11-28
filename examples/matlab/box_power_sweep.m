% Uses: lbd.Dataset, Plot, Style, save
% ---- mock data for the example: |S21| of a resonator against power and frequency ----
power = linspace(-60, 0, 31);                                  % dBm
freq = linspace(6.990e9, 7.010e9, 401);                        % Hz
f0 = 7.0e9 - 2e6 * max((power' + 20) / 20, 0) .^ 2;
s21 = 1 - 0.9 ./ (1 + 2i * (freq - f0) / 1e6);

d = lbd.Dataset("Resonator power sweep");
d.addAxis("power", power, Unit="dBm", Label="Power");
d.addAxis("freq", freq, Unit="Hz", Label="Frequency");
d.addValue("S21", s21, ["power" "freq"], Label="$S_{21}$");

% ---- how the file should be plotted: what to draw, the style, and the calls ----
% Positions are the file's numbers (Hz and dBm here), whatever unit prefix the axis shows.
box = struct("patch", "Rectangle", "args", {{[6997.5e6 -21], 3e6, 22}}, ...   % from 6997.5 MHz and -21 dBm
             "kwargs", struct("fill", false, "ec", "white", "lw", 1.0));
label = struct("method", "text", "args", {{6997.6e6, -24, "frequency shift"}}, ...
               "kwargs", struct("color", "white", "va", "top"));
d.Plot = struct("kind", "heatmap", "values", {{"S21"}}, "complex", "db", "calls", {{box; label}});
d.Style = struct("quantities", struct("freq", struct("prefix", "M")));   % show the frequency in MHz
d.save("power_sweep.lbd");
