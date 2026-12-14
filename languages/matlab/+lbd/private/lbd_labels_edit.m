function L = lbd_labels_edit(path, what, change)
%LBD_LABELS_EDIT  Change the labels of an existing file : CHANGE(L) returns the new
%labels; they get the time now. The data is not touched. A file being written is refused.
path = string(path);
[~, name, ext] = fileparts(path);
base = name + ext;
if endsWith(lower(path), ".writing")
    error('lbd:writing', ['%s is still being written: %s can''t change it. Labels given to the ' ...
        'lbd.Writer (w.Labels) are written when it finishes; or change the finished file'], base, what);
end
if lower(ext) ~= ".lbd"
    warning('lbd:extension', '%s: LBD files should use the .lbd extension', base);
end
if ~isfile(path)
    error('lbd:notFound', 'no such file: %s', path);
end
if lbd_superblock("marked", path)       % skipped, naming the repair (spec 7.1)
    throw(lbd_marked_error(path));
end
readOnly = lbd_cant_write(path, 0, []);     % a read-only file says so, before HDF5 is asked
if ~isempty(readOnly), throw(readOnly); end
L = [];
lbd_edit_file(path, @editLabels);       % completely, or not at all (spec 7.1)

    function editLabels(target)
        fid = H5F.open(target, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
        closer = onCleanup(@() H5F.close(fid));
        lbd_crash_point("edit.opened");
        if lbd_attr_or(fid, 'lbd_format', "") ~= "LBD"
            error('lbd:invalid', '%s is not an LBD file (missing lbd_format="LBD")', base);
        end
        lbd_check_version(string(lbd_attr_or(fid, 'lbd_version', "")), base);
        old = lbd_labels_read(fid, base);
        L = change(old);
        fmt = "yyyy-MM-dd'T'HH:mm:ss.SSS'Z'";
        t = datetime('now', 'TimeZone', 'UTC', 'Format', fmt);
        try                             % later than the change it replaces, also when that computer's clock is ahead
            was = datetime(old.Written, 'InputFormat', fmt, 'TimeZone', 'UTC', 'Format', fmt);
            if was >= t, t = was + milliseconds(1); end
        catch                           % none, or written another way
        end
        L.Written = string(t);
        lbd_labels_write(fid, L, true);
        lbd_crash_point("edit.changed", fid);
        clear closer                    % closed
    end
end
