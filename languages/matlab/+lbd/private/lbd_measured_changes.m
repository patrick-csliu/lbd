function changed = lbd_measured_changes(t, n, withData)
%LBD_MEASURED_CHANGES  What of T's measured data N would change (plan 31: measured data is
%   write-once): a string row like ["values/S21" "axes/power" "axes/scan"], values first, empty
%   when nothing would. T: the existing file, opened with lbd.open; N: the new file, opened with
%   lbd.open (WITHDATA true: the data is compared too, block by block), or a dataset in memory
%   (WITHDATA false: the structure only, for save's DryRun).
%   Compared as a reader sees both files, so every writer's way of storing (masks, logicals,
%   number types, old-form files, MATLAB's order) counts as what it means:
%   - structure: every value and axis of T is in N; an axis's coordinates, elements, unit,
%     group and parents (._parent) keep T's points (more points after them: a grown axis); a
%     group's order; a value's axes (in order), type, unit, categories, data point shape and
%     data point elements. Titles, labels (display names), metadata and views are free.
%   - data: only points measured in T count (not NaN; for an integer or logical value, marked
%     in its measured mask, or every point without one). Such a point changes when N holds
%     another number there (NaN equals NaN; complex numbers part by part) or doesn't count it
%     measured (mask 1 -> 0). N's further points are free (filled, or a grown axis).
%   How long it takes: 0.4 - 0.6 s for a 76 MB file (one complex128 value of 1000 x 4750 random
%   points, not compressed, both files in the disk cache), measured 2026-12-03 on Windows with
%   MATLAB R2026a; read block by block (about 32 MB at a time), stopping at the first difference.
values = strings(1, 0);
axs = strings(1, 0);
for a = string(fieldnames(t.Axes))'
    if ~isfield(n.Axes, a) || ~sameAxis(t.Axes.(a), n.Axes.(a))
        axs(end+1) = "axes/" + a; %#ok<AGROW>
    end
end
for g = string(fieldnames(t.Groups))'
    if ~isfield(n.Groups, g) || ~isequal(row(t.Groups.(g).Order), row(n.Groups.(g).Order))
        axs(end+1) = "axes/" + g; %#ok<AGROW>
    end
end
for v = string(fieldnames(t.Values))'
    if ~isfield(n.Values, v) || ~sameValue(t.Values.(v), n.Values.(v)) || ...
            (withData && dataChanged(t.Values.(v), n.Values.(v)))
        values(end+1) = "values/" + v; %#ok<AGROW>
    end
end
changed = [sort(values) sort(axs)];
end

function same = sameAxis(a, b)
same = row(a.Unit) == row(b.Unit) && row(a.Group) == row(b.Group) && ...
    keepsPoints(double(a.Data), double(b.Data)) && ...
    isempty(a.Elements) == isempty(b.Elements) && keepsPoints(row(a.Elements), row(b.Elements)) && ...
    keepsPoints(double(a.Parent), double(b.Parent));
end

function same = keepsPoints(a, b)
% B holds A's points first (and maybe more after them).
a = a(:);
b = b(:);
same = numel(b) >= numel(a) && isequaln(b(1:numel(a)), a);
end

function same = sameValue(a, b)
same = isequal(row(a.Axes), row(b.Axes)) && a.Dtype == b.Dtype && row(a.Unit) == row(b.Unit) && ...
    isequal(row(a.Categories), row(b.Categories)) && ...
    isequal(reshape(double(a.PointShape), 1, []), reshape(double(b.PointShape), 1, [])) && ...
    numel(a.Elements) == numel(b.Elements) && ...
    all(cellfun(@(x, y) isequal(row(x), row(y)), a.Elements, b.Elements));
end

function x = row(x)
x = reshape(string(x), 1, []);
if isempty(x), x = strings(1, 0); end
end

function changed = dataChanged(a, b)
ts = a.Shape;
ns = b.Shape;
changed = true;
if numel(ts) ~= numel(ns) || any(ns < ts), return; end      % points dropped
changed = false;
if prod(ts) == 0, return; end
nd = numel(ts);
if nd == 0
    changed = blockChanged(a, b, {});
    return
end
rowBytes = prod(ts(2:end)) * 16;
rows = max(1, floor(32e6 / rowBytes));
rest = arrayfun(@(k) 1:ts(k), 2:nd, 'UniformOutput', false);
for r0 = 1:rows:ts(1)
    idx = [{r0:min(ts(1), r0 + rows - 1)} rest];
    if blockChanged(a, b, idx)
        changed = true;
        return
    end
end
end

function changed = blockChanged(a, b, idx)
x = readOf(a.Data, idx);
y = readOf(b.Data, idx);
changed = any(measuredOf(a, idx, x) & (~measuredOf(b, idx, y) | ~lbd_same_points(x, y)), 'all');
end

function x = readOf(data, idx)
if isempty(idx)
    x = data.read();
else
    x = data.readPart(idx);
end
end

function m = measuredOf(v, idx, x)
if isa(v.Measured, 'lbd.OnDisk')
    m = reshape(readOf(v.Measured, idx), size(x));
elseif startsWith(v.Dtype, ["float" "complex"])
    m = ~isnan(x);
else
    m = true(size(x));
end
end
