function read_live(path)
% Read a measurement while it is written (tests/crosslang/README.md, "Reading while measuring").
path = string(path);
writing = path + ".writing";
% Warm up before saying "ready": MATLAB's first lbd.load (classes, HDF5) can take longer than the
% whole measurement on a busy computer, and then no read would see it grow.
warmup = tempname + ".lbd";
w = lbd.Dataset("warm-up"); w.addAxis("t", [1 2 3]); w.addValue("v", [1 2 3], "t"); w.save(warmup);
lbd.load(warmup); delete(warmup);
fclose(fopen(fullfile(fileparts(path), "ready-matlab"), 'w'));
started = tic;
while ~isfile(writing) && ~isfile(path)
    if toc(started) > 120
        error('crosslang:live', 'matlab: %s never appeared', writing);
    end
    pause(0.05);
end
state = warning('off', 'lbd:writing');
restore = onCleanup(@() warning(state));
rows = [];
failures = 0;
lastError = "";                            % said when no read succeeded, so a refusal isn't hidden
while isfile(writing)
    try
        d = lbd.load(writing);
    catch err                              % opened before SWMR started, or renamed meanwhile
        failures = failures + 1;
        lastError = string(err.identifier) + ": " + string(err.message);
        if failures > 50 && isfile(writing), rethrow(err); end
        pause(0.05);
        continue
    end
    failures = 0;
    rows(end+1) = check(d, false); %#ok<AGROW>
    pause(0.1);
end
n = check(lbd.load(path), true);
growing = rows(rows > 0 & rows < n);
if numel(growing) < 2
    error('crosslang:live', 'only %d live reads; the measurement wasn''t seen while it grew (last refusal: %s)', ...
        numel(rows), lastError);
end
fprintf('  matlab read a Python measurement live: %d reads, %d ... %d rows, then %d: OK\n', ...
    numel(rows), min(growing), max(growing), n);
end

function n = check(d, final)
s = d.Values.S21.Data;
measured = ~all(isnan(s), 2)';
if ~issorted(fliplr(measured))
    error('crosslang:live', 'measured rows are not a run from the start');
end
for i = find(measured)
    if ~all(s(i, :) == complex(i, i))
        error('crosslang:live', 'row %d is wrong', i);
    end
end
n = numel(d.Axes.time.Data);
if ~isequal(d.Values.T.Data(:), 10 * (0:n-1)')
    error('crosslang:live', 'T is wrong');
end
c = d.coords("gv");                       % the group: each point right, or not yet measured
gv = d.Values.gv.Data(:);
if ~all(isnan(gv) | gv == 10 * c.gi + c.gj)
    error('crosslang:live', 'a point of the group is wrong');
end
if final && ~all(measured)
    error('crosslang:live', 'not every row in the finished file');
end
if final && (numel(gv) ~= sum(mod(0:size(s, 1) - 1, 3) + 1) || any(isnan(gv)))
    error('crosslang:live', 'group points missing');
end
end
