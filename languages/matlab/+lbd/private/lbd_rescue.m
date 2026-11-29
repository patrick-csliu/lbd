function out = lbd_rescue(action, varargin)
%LBD_RESCUE  A save that can't make a valid file loses nothing: everything given is kept, as it
%   is, in "name.lbd.rescue" (the same layout as Python's and Julia's rescue files).
%   target = lbd_rescue("write", d, path, problem)   returns the rescue file's path
%   s = lbd_rescue("read", path)                     what it holds, as a struct (lbd.recover)
switch action
    case "write"
        out = writeRescue(varargin{:});
    case "read"
        out = readRescue(varargin{:});
end
end

function target = writeRescue(d, path, problem)
target = path + ".rescue";
k = 2;
while isfile(target)
    target = path + "." + k + ".rescue";
    k = k + 1;
end
fid = H5F.create(char(target), 'H5F_ACC_EXCL', 'H5P_DEFAULT', 'H5P_DEFAULT');
closer = onCleanup(@() H5F.close(fid));
lbd_write_attr(fid, 'lbd_rescue', int64(1));
lbd_write_attr(fid, 'error', string(problem));
created = d.Created;
if isempty(created), created = ""; end
lbd_write_attr(fid, 'title', d.Title);
lbd_write_attr(fid, 'description', d.Description);
lbd_write_attr(fid, 'created', string(created));
lbd_write_attr(fid, 'meta', jsonText(d.Meta));
lbd_write_attr(fid, 'plot', jsonText(d.Plot));
lbd_write_attr(fid, 'style', jsonText(d.Style));
for kind = ["axes" "values"]
    gid = H5G.create(fid, char(kind), 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
    items = d.Axes;
    if kind == "values", items = d.Values; end
    names = string(fieldnames(items))';
    for i = 1:numel(names)
        item = items.(names(i));
        data = item.Data;
        if isa(data, 'lbd.OnDisk'), data = data(:); end
        if islogical(data), data = uint8(data); end
        if isempty(data) || ~isnumeric(data), data = NaN; end
        did = lbd_write_dataset(gid, string(i), data, max(1, ndims(data) - (isvector(data))), false);
        lbd_write_attr(did, 'name', names(i));
        lbd_write_attr(did, 'unit', item.Unit);
        if kind == "values", lbd_write_attr(did, 'axes', string(jsonencode(cellstr(item.Axes)))); end
        H5D.close(did);
    end
    H5G.close(gid);
end
end

function t = jsonText(x)
if isempty(x)
    t = "null";
    return
end
try
    t = string(jsonencode(x));
catch
    t = string(jsonencode(evalc('disp(x)')));
end
end

function s = readRescue(path)
fid = H5F.open(char(path), 'H5F_ACC_RDONLY', 'H5P_DEFAULT');
closer = onCleanup(@() H5F.close(fid));
if ~any(lbd_attr_names(fid) == "lbd_rescue")
    [~, n, e] = fileparts(path);
    error('lbd:invalid', '%s is not a rescue file written by LBD', n + e);
end
s = struct();
for key = ["error" "title" "description" "created"]
    s.(key) = string(lbd_attr_or(fid, key, ""));
end
for key = ["meta" "plot" "style"]
    s.(key) = jsondecode(char(lbd_attr_or(fid, key, "null")));
end
for kind = ["axes" "values"]
    items = struct();
    gid = H5G.open(fid, char(kind));
    for i = lbd_link_names(gid)
        did = H5D.open(gid, char(i));
        name = string(lbd_attr_or(did, 'name', i));
        item = struct('data', lbd_read_dataset(did), 'unit', string(lbd_attr_or(did, 'unit', "")), 'axes', strings(1, 0));
        if any(lbd_attr_names(did) == "axes"), item.axes = string(jsondecode(char(lbd_attr_or(did, 'axes', "[]"))))'; end
        H5D.close(did);
        items.(matlab.lang.makeValidName(name)) = item;
    end
    H5G.close(gid);
    s.(kind) = items;
end
end
