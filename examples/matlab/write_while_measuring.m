% Uses: lbd.Writer, addAxis, addValue, write, close, abort, lbd.writingStatus, lbd.recover, lbd.load
voltage = linspace(0, 1, 11);                         % V
measure = @(v) 0.5 + 2 * v^2;                         % your instrument here

w = lbd.Writer("ramp.lbd", Title="Signal over voltage");   % ramp.lbd.writing until it ends
w.addAxis("voltage", voltage, Unit="V");
w.addValue("signal", [], "voltage", Unit="V");        % no data yet: filled point by point
for i = 1:numel(voltage)
    w.write(voltage=i, signal=measure(voltage(i)));   % in the file within half a second
end
w.close();
d = lbd.load("ramp.lbd");
fprintf("finished: %g\n", d.Values.signal.Data(end));

% The same measurement stopped halfway: abort() in the catch keeps what was written.
w = lbd.Writer("ramp2.lbd", Title="Signal over voltage");
w.addAxis("voltage", voltage, Unit="V");
w.addValue("signal", [], "voltage", Unit="V");
try
    for i = 1:numel(voltage)
        if i == 7, error("the instrument stopped answering"); end
        w.write(voltage=i, signal=measure(voltage(i)));
    end
    w.close();
catch problem
    w.abort();
    fprintf("stopped: %s\n", problem.message);
end
fprintf("status: %s\n", lbd.writingStatus("ramp2.lbd.writing"));

lbd.recover("ramp2.lbd.writing");                     % -> ramp2.lbd, with every point written
d = lbd.load("ramp2.lbd");
fprintf("recovered: %d of %d points\n", nnz(~isnan(d.Values.signal.Data)), numel(voltage));
