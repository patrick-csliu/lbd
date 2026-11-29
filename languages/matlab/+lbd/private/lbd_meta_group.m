function gid = lbd_meta_group(loc, name, s, info)
%LBD_META_GROUP  Create the metadata group NAME (its name in UTF-8) in LOC for the struct S. When S
%holds an entry over 64 KB read from a file and unchanged since (INFO, from lbd_read_meta), the
%group is made so it can hold it (attribute creation order tracked: HDF5's dense attribute
%storage), so a load and a save keep that entry as it was (spec section 1.4).
if nargin < 4 || ~isstruct(info), info = struct(); end
gcpl = H5P.create('H5P_GROUP_CREATE');
gcplCloser = onCleanup(@() H5P.close(gcpl));
if holdsLargeAsRead(s, info)
    H5P.set_attr_creation_order(gcpl, H5ML.get_constant_value('H5P_CRT_ORDER_TRACKED'));
end
lcpl = H5P.create('H5P_LINK_CREATE');
lcplCloser = onCleanup(@() H5P.close(lcpl));
H5P.set_char_encoding(lcpl, H5ML.get_constant_value('H5T_CSET_UTF8'));
gid = H5G.create(loc, char(name), lcpl, gcpl, 'H5P_DEFAULT');
end

function yes = holdsLargeAsRead(s, info)
yes = false;
if ~isstruct(s), return; end
for f = fieldnames(s)'
    field = f{1};
    if isfield(info, field) && ~isstruct(s.(field)) && lbd_meta_as_read(s.(field), info.(field)) ...
            && lbd_meta_bytes(s.(field), info.(field).Key) > 64000
        yes = true;
        return
    end
end
end
