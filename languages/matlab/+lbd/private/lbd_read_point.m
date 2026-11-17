function [point, elements, labels, found] = lbd_read_point(did, name, base, shape)
%LBD_READ_POINT  A value's data point as format 3.0 stores it (spec section 1.3): its size, the
%texts of each dimension's positions (string.empty: numbered) and each dimension's name ("": none).
%FOUND false: one number per point, or a file of 1.2 - 2.1 (its data point dimensions are axes).
%A wrong point_shape is an error; names that don't fit are left out with a warning.
names = lbd_attr_names(did);
found = any(names == "point_shape");
point = zeros(1, 0); elements = {}; labels = strings(1, 0);
if ~found
    for key = ["point_elements" "point_labels"]
        if any(names == key)
            warning('lbd:badPoint', '%s: value "%s" has %s but no point_shape; it is ignored', base, name, key);
        end
    end
    return
end
raw = lbd_read_attr(did, 'point_shape');
point = reshape(double(raw), 1, []);
if ~isnumeric(raw) || any(point < 1 | point ~= round(point))
    error('lbd:invalid', '%s: value "%s" has point_shape %s; it must be a list of whole numbers of at least 1 (the shape of one data point)', ...
        base, name, mat2str(point));
end
n = numel(point);
if n > numel(shape) || ~isequal(shape(end-n+1:end), point)
    error('lbd:invalid', ['%s: value "%s" has size %s, which doesn''t end with its point_shape %s: the data must ' ...
        'be the swept dimensions, then the data point'], base, name, mat2str(shape), mat2str(point));
end
elements = repmat({string.empty}, 1, n);
labels = strings(1, n);
got = listed('point_elements');
for k = 1:numel(got)
    e = got{k};
    if isempty(e), continue; end
    if iscell(e) && numel(e) == point(k) && all(cellfun(@ischar, e))
        elements{k} = reshape(string(e), 1, []);
    else
        warning('lbd:badPoint', '%s: value "%s": point_elements of dimension %d isn''t one text per position; it is ignored', base, name, k);
    end
end
got = listed('point_labels');
for k = 1:numel(got)
    e = got{k};
    if isempty(e), continue; end
    if ischar(e)
        labels(k) = string(e);
    else
        warning('lbd:badPoint', '%s: value "%s": point_labels of dimension %d isn''t a text; it is ignored', base, name, k);
    end
end

    function out = listed(key)
        % the JSON list of KEY, one entry per dimension ([] for null), or {} when absent or wrong
        out = {};
        if ~any(names == key), return; end
        try
            got = jsondecode(char(lbd_read_attr(did, key)));
        catch
            got = 'wrong';
        end
        if isnumeric(got) && numel(got) == n && all(isnan(got(:)) | isempty(got))   % [null, null]
            out = repmat({[]}, 1, n);
        elseif iscell(got) && numel(got) == n
            out = reshape(got, 1, []);
        else
            warning('lbd:badPoint', ['%s: value "%s" has %s that isn''t a list with one entry per dimension of ' ...
                'its data point (%d); it is ignored'], base, name, key, n);
        end
    end
end
