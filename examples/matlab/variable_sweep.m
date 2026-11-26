% Uses: addGroup, addAxis, addValue, write, rows, toDense
d = lbd.Dataset("A frequency window that follows the voltage");
d.addGroup("sweep");                                  % its axes follow, outer to inner
d.addAxis("voltage", [], Group="sweep", Unit="V");
d.addAxis("freq", [], Group="sweep", Unit="Hz");
d.addValue("signal", [], ["voltage" "freq"], Unit="V");   % one entry per (voltage, freq) point

voltages = [0 0.5 1];
for k = 1:numel(voltages)
    centre = 1.4e6 + 0.2e6 * voltages(k);             % the frequencies are chosen per voltage:
    freq = centre + linspace(-1e5, 1e5, 1 + 2 * k);   % around the peak, more points each time
    d.write(voltage=voltages(k), freq=freq, signal=exp(-((freq - centre) / 1e5) .^ 2));   % coordinates
end
d.save("window.lbd");

d = lbd.load("window.lbd");
fprintf("stored: %d points\n", numel(d.Values.signal.Data));     % only what was measured
r = d.rows("signal", By="voltage");                   % {voltage, dataset; ...}
for k = 1:size(r, 1)
    f = r{k, 2}.Axes.freq.Data;
    fprintf("at %g V: %d frequencies from %g Hz\n", r{k, 1}, numel(f), f(1));
end
m = d.toDense("signal");
fprintf("as a rectangle: %s (gaps are NaN)\n", mat2str(size(m.Values.signal.Data)));
