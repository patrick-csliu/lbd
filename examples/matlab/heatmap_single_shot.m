% Uses: lbd.Dataset, Plot, Style, save
% ---- mock data for the example: 4000 shots, half in |0>, half in |1> (in mV) ----
u = zeros(1, 8000); x = 1;                          % pseudo-random numbers, made the same way in
for k = 1:8000                                      % every language, so each tab makes the same data
    x = mod(48271 * x, 2147483647);
    u(k) = x / 2147483647;
end
r = sqrt(-2 * log(u(1:4000))); a = 2 * pi * u(4001:8000);   % Box-Muller: normal noise
c0 = [0.6 0.2]; c1 = [-0.1 0.55]; sigma = 0.12;
centre = [repmat(c0, 2000, 1); repmat(c1, 2000, 1)];
shots = centre + sigma * [r' .* cos(a') r' .* sin(a')];    % (shot, I/Q)

bins = floor((shots + 0.5) / 0.02);                 % 80 × 80 bins of 0.02 mV from -0.5 mV
inside = all(bins >= 0 & bins < 80, 2);
counts = accumarray(bins(inside, [2 1]) + 1, 1, [80 80]);   % rows: Q, columns: I
centres_mv = -0.5 + 0.02 * ((0:79) + 0.5);

d = lbd.Dataset("Single-shot readout");
d.addAxis("I", centres_mv * 1e-3, Unit="V");        % stored in volts
d.addAxis("Q", centres_mv * 1e-3, Unit="V");
d.addValue("counts", counts, ["Q" "I"], Label="Counts");

% ---- the figure, saved with the data: annotations in the units shown on the axes (mV) ----
middle = (c0 + c1) / 2;
slope = -(c1(1) - c0(1)) / (c1(2) - c0(2));         % the threshold is perpendicular to c0 -> c1
white = struct("color", "white");
annotations = {
    struct("method", "plot", "args", {{[c0(1) c1(1)], [c0(2) c1(2)]}}, ...
           "kwargs", struct("marker", "x", "ls", "", "color", "white"))
    struct("method", "text", "args", {{c0(1) + 0.05, c0(2) + 0.05, "$|0\rangle$"}}, "kwargs", white)
    struct("method", "text", "args", {{c1(1) + 0.05, c1(2) + 0.05, "$|1\rangle$"}}, "kwargs", white)
    struct("patch", "Circle", "args", {{c0, 2 * sigma}}, "kwargs", struct("fill", false, "ec", "white", "ls", "--"))
    struct("patch", "Circle", "args", {{c1, 2 * sigma}}, "kwargs", struct("fill", false, "ec", "white", "ls", "--"))
    struct("method", "axline", "args", {{middle}}, "kwargs", struct("slope", slope, "color", "white", "lw", 0.8))
    struct("method", "annotate", "args", {{"2000 shots per state"}}, ...
           "kwargs", struct("xy", [0.03 0.04], "xycoords", "axes fraction", "color", "white"))
};
d.Plot = struct("kind", "heatmap", "values", {{"counts"}}, "annotations", {annotations});
d.Style = struct("quantities", struct("I", struct("prefix", "m"), "Q", struct("prefix", "m")));
d.save("single_shot.lbd");
