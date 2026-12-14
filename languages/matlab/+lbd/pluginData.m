function r = pluginData(path, pluginId)
%LBD.PLUGINDATA  The results a plugin of LBD Viewer saved in a file (its group
%/plugins/<pluginId>, spec 1.10): a struct of everything in the group, or [] if the file has
%none from that plugin.
%   r = lbd.pluginData("sweep.lbd", "lbd-fit"); r.version
%   Fields plugin, version, written (texts) and from (what made the results: the JSON object read
%   as a struct), then the results: attributes as metadata are read, datasets as arrays (in
%   MATLAB's order, as values are), groups as structs of the same. A name that isn't a valid
%   MATLAB field name gets one of its own, with a warning (lbd:metaKey). Reads only that group,
%   not the file's data.
arguments
    path (1,1) string
    pluginId (1,1) string
end
if pluginId == "" || contains(pluginId, "/") || any(pluginId == [".", ".."])
    error('lbd:invalid', 'pluginId must be a plugin''s id, such as "lbd-fit" (no "/"), not "%s"', pluginId);
end
[~, name, ext] = fileparts(path);
base = name + ext;
if ~isfile(path)
    error('lbd:notFound', 'no such file: %s', path);
end
lbd_refuse_half_changed(path);
try
    fid = H5F.open(path, 'H5F_ACC_RDONLY', 'H5P_DEFAULT');
catch err
    marked = lbd_marked_error(path);          % HDF5's "open for writing" mark (spec 7.1)
    if isempty(marked), rethrow(err); end
    throw(marked.addCause(err));
end
closer = onCleanup(@() H5F.close(fid));
if lbd_attr_or(fid, 'lbd_format', "") ~= "LBD"
    error('lbd:invalid', '%s is not an LBD file (missing lbd_format="LBD")', base);
end
lbd_check_version(string(lbd_attr_or(fid, 'lbd_version', "")), base);
r = [];
where = "/plugins/" + pluginId;
if ~H5L.exists(fid, 'plugins', 'H5P_DEFAULT') || ~H5L.exists(fid, char(where), 'H5P_DEFAULT')
    return
end
oid = H5O.open(fid, char(where), 'H5P_DEFAULT');
oinfo = H5O.get_info(oid);
H5O.close(oid);
if oinfo.type ~= H5ML.get_constant_value('H5O_TYPE_GROUP')
    error('lbd:invalid', ['%s: %s is a dataset, not a group, so it isn''t a plugin''s results (spec 1.10); ' ...
        'it is left as it is'], base, where);
end
gid = H5G.open(fid, char(where));
closeG = onCleanup(@() H5G.close(gid));
r = readGroup(gid, base + ": " + where);
if isfield(r, 'from') && (isstring(r.from) || ischar(r.from))
    try
        r.from = jsondecode(char(r.from));
    catch
        warning('lbd:pluginFrom', '%s: %s@from is not valid JSON; it is given as its text', base, where);
    end
end
end

function s = readGroup(gid, where)
% The group's attributes (read as metadata are), datasets (arrays) and groups (the same).
s = struct();
for name = lbd_attr_names(gid)
    [value, ~] = lbd_read_attr(gid, name);
    if isempty(value)
        warning('lbd:metaUnreadable', '%s@%s holds no value (an empty HDF5 attribute); it is skipped', where, name);
        continue
    end
    s = put(s, name, value, where);
end
for name = lbd_link_names(gid)
    oid = H5O.open(gid, char(name), 'H5P_DEFAULT');
    oinfo = H5O.get_info(oid);
    H5O.close(oid);
    if oinfo.type == H5ML.get_constant_value('H5O_TYPE_GROUP')
        sub = H5G.open(gid, char(name));
        value = readGroup(sub, where + "/" + name);
        H5G.close(sub);
        kind = "group";
    else
        did = H5D.open(gid, char(name));
        value = lbd_read_dataset(did);
        H5D.close(did);
        if iscell(value), value = string(value); end     % texts
        kind = "dataset";
    end
    if isfield(s, matlab.lang.makeValidName(char(name)))
        warning('lbd:pluginName', '%s has an attribute and a %s both named "%s"; the %s is given', ...
            where, kind, name, kind);
        s = rmfield(s, matlab.lang.makeValidName(char(name)));
    end
    s = put(s, name, value, where);
end
end

function s = put(s, name, value, where)
f = matlab.lang.makeValidName(char(name));
if isfield(s, f)                              % two names, one field name: each gets its own
    f = char(matlab.lang.makeUniqueStrings(f, fieldnames(s), namelengthmax));
end
if ~strcmp(f, char(name))
    warning('lbd:metaKey', '%s: the name "%s" is not a valid MATLAB field name (or another has it); read as "%s"', ...
        where, name, f);
end
s.(f) = value;
end
