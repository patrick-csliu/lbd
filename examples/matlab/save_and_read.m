% Uses: lbd.Dataset, addAxis, addValue, save, lbd.info, lbd.load
voltage = [0 0.5 1];                                  % V
freq = linspace(1e6, 2e6, 101);                       % Hz: store base units, not MHz
signal = exp(-((freq - 1.4e6 - 0.2e6 * voltage') / 1e5) .^ 2);   % (voltage, freq)

d = lbd.Dataset("Signal over frequency and voltage");
d.addAxis("voltage", voltage, Unit="V", Label="Voltage");
d.addAxis("freq", freq, Unit="Hz", Label="Frequency");
d.addValue("signal", signal, ["voltage" "freq"], Unit="V", Label="Signal");
d.Meta.sample = "A";                                  % settings: numbers, text, lists, groups
d.Meta.amplifier = struct("gain_dB", 20, "bandwidth_Hz", 1e6);
d.save("signal.lbd");

header = lbd.info("signal.lbd");                      % names, units, metadata: no data read
disp(header.Title)
fprintf("axes: %s  values: %s\n", strjoin(string(fieldnames(header.Axes))), ...
        strjoin(string(fieldnames(header.Values))));
fprintf("gain: %g dB\n", header.Meta.amplifier.gain_dB);

d = lbd.load("signal.lbd");                           % everything, data included
s = d.Values.signal;
fprintf("signal: %s in %s over %s\n", mat2str(size(s.Data)), s.Unit, strjoin(s.Axes));
[~, k] = max(s.Data(3, :));
fprintf("highest at %g Hz for 1 V\n", d.Axes.freq.Data(k));
