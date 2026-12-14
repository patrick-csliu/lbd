function lbd_edit_file(path, change)
%LBD_EDIT_FILE  Change a finished file completely, or not at all (spec section 7.1). CHANGE(target) opens the file
%   TARGET with HDF5, changes and closes it.
%   HDF5 changes a file in many places; a full disk, a kill or a power cut between two of them can leave a file nothing
%   opens. So CHANGE works on a copy, which then takes the file's place. A file over 200 MB, or one without room for a copy
%   beside it, is changed itself, when the disk has some room left: a kill or a power cut at that moment can still
%   damage it (LBD's Python module and LBD Viewer change files of any size safely).
LARGEST = 200e6;
path = string(java.io.File(char(path)).getCanonicalPath());      % a link: the file it leads to
[~, n, e] = fileparts(path);
for again = [true false]
    file = java.io.File(char(path));
    before = [double(file.length()) double(file.lastModified())];
    free = double(file.getAbsoluteFile().getParentFile().getUsableSpace());
    tmp = lbd_temporary_name(path);
    copied = false;
    if before(1) <= LARGEST && free >= before(1) + 2 * 1024^2
        copied = copyfile(path, tmp, 'f');                       % (false: a folder nothing can be made in)
        if copied && ispc, fileattrib(tmp, '+w'); end
    end
    if ~copied
        if isfile(tmp), delete(tmp); end
        if free < 1024^2
            throw(MException('lbd:diskFull', '%s', sprintf('couldn''t write %s: the disk is full (%s free; %s needed). Nothing was replaced.', ...
                n + e, lbd_cant_write("bytes", free), lbd_cant_write("bytes", 1024^2))));
        end
        change(path);
        lbd_force_to_disk(path);
        return
    end
    try
        change(tmp);
    catch err
        if isfile(tmp), delete(tmp); end
        rethrow(err);
    end
    file = java.io.File(char(path));
    if isequal(before, [double(file.length()) double(file.lastModified())])
        lbd_replace(tmp, path);
        lbd_force_to_disk(path, "folder");
        return
    end
    delete(tmp);                                                 % another program changed it meanwhile: once more, on that
end
error('lbd:changed', '%s was changed by another program at the same time; nothing was written. Try again.', n + e);
end
