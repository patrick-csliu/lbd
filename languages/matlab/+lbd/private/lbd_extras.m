function out = lbd_extras(action, varargin)
%LBD_EXTRAS  What a file holds beyond what LBD reads (spec: /extra, groups and attributes this
%   LBD doesn't know), kept so that a load -> save loses nothing (plan 23, F-102).
%   ex = lbd_extras("read", fid, base, copyObjects)
%       the unknown attributes of the root, the axes, the axis groups and the values (read as
%       values, with how they were stored), and the names of the root's unknown objects (/extra,
%       other groups and datasets). copyObjects: copy those objects into a file in memory now
%       (ex.Store), so they can be written later without the file.
%   lbd_extras("write", fid, ex, source)
%       write them into the new file FID: the attributes onto their objects (an attribute the
%       object already has, e.g. copied with it, is left as it is), the objects copied from
%       ex.Store, or from SOURCE (lbd.LazySource of a file opened with lbd.open) when there is
%       no store. What can't be kept is said with a warning (lbd:extraLost), never dropped silently.
%   lbd_extras("close", ex)   frees the store
switch action
    case "read"
        out = readExtras(varargin{:});
    case "write"
        writeExtras(varargin{:});
        out = [];
    case "close"
        ex = varargin{1};
        if ~isempty(ex.Store)
            try, H5F.close(ex.Store); catch, end
        end
        out = [];
end
end

function ex = readExtras(fid, base, copyObjects)
ex = struct('Attrs', struct('Where', {}, 'Name', {}, 'Value', {}, 'Nd', {}), 'Objects', strings(1, 0), 'Store', []);
ex.Attrs = unknownAttrs(fid, "/", ["lbd_format" "lbd_version" "title" "description" "created" "writer" "edited" ...
    "id" "parent_id"], ex.Attrs, base);
known = ["axes" "values" "meta" "plot" "labels" "measured"];
for name = lbd_link_names(fid)
    if ~any(known == name), ex.Objects(end+1) = name; end
end
if H5L.exists(fid, 'axes', 'H5P_DEFAULT')
    gid = H5G.open(fid, 'axes');
    for name = lbd_link_names(gid)
        where = "/axes/" + name;
        oid = H5O.open(gid, char(name), 'H5P_DEFAULT');
        isGroup = H5I.get_type(oid) == H5ML.get_constant_value('H5I_GROUP');
        if isGroup
            ex.Attrs = unknownAttrs(oid, where, "order", ex.Attrs, base);
            for a = lbd_link_names(oid)
                if endsWith(a, "._parent"), continue; end
                sub = H5O.open(oid, char(a), 'H5P_DEFAULT');
                ex.Attrs = unknownAttrs(sub, where + "/" + a, ["unit" "label"], ex.Attrs, base);
                H5O.close(sub);
            end
        else
            ex.Attrs = unknownAttrs(oid, where, ["unit" "label" "elements" "role"], ex.Attrs, base);
        end
        H5O.close(oid);
    end
    H5G.close(gid);
end
if H5L.exists(fid, 'values', 'H5P_DEFAULT')
    gid = H5G.open(fid, 'values');
    for name = lbd_link_names(gid)
        oid = H5O.open(gid, char(name), 'H5P_DEFAULT');
        ex.Attrs = unknownAttrs(oid, "/values/" + name, ["unit" "label" "axes" "point_shape" ...
            "point_elements" "point_labels" "categories" "lbd_bool"], ex.Attrs, base);
        H5O.close(oid);
    end
    H5G.close(gid);
end
if copyObjects && ~isempty(ex.Objects)
    fapl = H5P.create('H5P_FILE_ACCESS');
    H5P.set_fapl_core(fapl, 1024 * 1024, false);          % in memory only
    ex.Store = H5F.create(char(string(tempname) + ".h5"), 'H5F_ACC_TRUNC', 'H5P_DEFAULT', fapl);
    H5P.close(fapl);
    for name = ex.Objects
        H5O.copy(fid, char(name), ex.Store, char(name), 'H5P_DEFAULT', 'H5P_DEFAULT');
    end
end
end

function list = unknownAttrs(oid, where, known, list, base)
for name = lbd_attr_names(oid)
    if any(known == name), continue; end
    try
        [value, nd] = lbd_read_attr(oid, name);
        list(end+1) = struct('Where', where, 'Name', name, 'Value', value, 'Nd', nd); %#ok<AGROW>
    catch err
        warning('lbd:extraLost', ['%s: the attribute "%s" of %s has a type MATLAB can''t read (%s); ' ...
            'a save leaves it out'], base, name, where, err.message);
    end
end
end

function writeExtras(fid, ex, source)
for name = ex.Objects
    if H5L.exists(fid, char(name), 'H5P_DEFAULT')
        continue                              % e.g. /extra written by this save
    end
    if ~isempty(ex.Store)
        H5O.copy(ex.Store, char(name), fid, char(name), 'H5P_DEFAULT', 'H5P_DEFAULT');
    elseif ~isempty(source)
        source.run(@(src) H5O.copy(src, char(name), fid, char(name), 'H5P_DEFAULT', 'H5P_DEFAULT'));
    else
        warning('lbd:extraLost', ['/%s isn''t saved: this dataset was read without it (lbd.info, or ' ...
            'lbd.load with Values=); load the file whole to keep it'], name);
    end
end
for k = 1:numel(ex.Attrs)
    a = ex.Attrs(k);
    try
        oid = H5O.open(fid, char(a.Where), 'H5P_DEFAULT');
    catch
        warning('lbd:extraLost', 'the attribute "%s" of %s isn''t saved: %s is no longer in the dataset', ...
            a.Name, a.Where, a.Where);
        continue
    end
    if ~any(lbd_attr_names(oid) == a.Name)
        lbd_write_attr(oid, a.Name, a.Value, false, a.Nd);
    end
    H5O.close(oid);
end
end
