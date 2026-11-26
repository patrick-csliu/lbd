% Uses: lbd.open, lbd.OnDisk, close
% A file to read from: 200 voltages × 5000 frequencies (8 MB; yours may be many GB).
voltage = linspace(0, 1, 200);
freq = linspace(1e6, 2e6, 5000);
d = lbd.Dataset("Signal over frequency and voltage");
d.addAxis("voltage", voltage, Unit="V");
d.addAxis("freq", freq, Unit="Hz");
d.addValue("signal", cos(voltage' * freq / 1e5), ["voltage" "freq"], Unit="V");
d.save("large.lbd");

d = lbd.open("large.lbd");                            % the structure now; the data stays in the file
s = d.Values.signal.Data;                             % an lbd.OnDisk: reads only what you index
fprintf("shape: %s - nothing read yet\n", mat2str(size(s)));
row = s(101, :);                                      % one voltage: 5000 numbers read
fprintf("row at %.3f V: %s first %.3f\n", d.Axes.voltage.Data(101), mat2str(size(row)), row(1));
fprintf("one point: %.3f\n", s(101, 2501));
d.close();                                            % what was read stays usable
