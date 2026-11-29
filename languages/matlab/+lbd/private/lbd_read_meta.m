function [s, info] = lbd_read_meta(gid, where)
% Read attributes and sub-groups of a group into a (nested) struct.
% Keys that are not valid MATLAB names get a field name of their own (warning lbd:metaKey), also
% when two keys would give the same one; INFO remembers each field's key, its value as read and
% how it was stored (lbd_write_meta writes them back so: same key, same shape). HDF5 datasets
% inside /meta (LBD stores metadata as attributes) give a warning instead of being lost silently.
if nargin < 2, where = "/meta"; end
s = struct();
info = struct();
for name = lbd_attr_names(gid)
    try
        [value, nd] = lbd_read_attr(gid, name);
    catch err
        warning('lbd:metaUnreadable', '%s/%s can''t be read (%s); it is skipped', where, name, err.message);
        continue
    end
    if isempty(value)
        warning('lbd:metaUnreadable', '%s/%s holds no value (an empty HDF5 attribute); it is skipped', where, name);
        continue
    end
    [s, info] = put(s, info, name, value, struct('Key', name, 'Value', value, 'Nd', nd, 'Sub', []), where);
end
for name = lbd_link_names(gid)
    oid = H5O.open(gid, char(name), 'H5P_DEFAULT');
    oinfo = H5O.get_info(oid);
    H5O.close(oid);
    if oinfo.type == H5ML.get_constant_value('H5O_TYPE_GROUP')
        sub = H5G.open(gid, char(name));
        [value, subInfo] = lbd_read_meta(sub, where + "/" + name);
        H5G.close(sub);
        [s, info] = put(s, info, name, value, struct('Key', name, 'Value', [], 'Nd', [], 'Sub', subInfo), where);
    else
        warning('lbd:metaDataset', '%s/%s is a dataset; LBD metadata are attributes, so it is skipped', ...
            where, name);
    end
end
end

function [s, info] = put(s, info, name, value, entry, where)
f = matlab.lang.makeValidName(char(name));
if isfield(s, f)                              % two keys, one field name: each gets its own
    f = char(matlab.lang.makeUniqueStrings(f, fieldnames(s), namelengthmax));
end
if ~strcmp(f, char(name))
    warning('lbd:metaKey', ['%s: the key "%s" is not a valid MATLAB field name (or another key has it); ' ...
        'read as "%s", and saved back as "%s"'], where, name, f, name);
end
s.(f) = value;
info.(f) = entry;
end
