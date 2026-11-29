function err = lbd_marked_error(path)
%LBD_MARKED_ERROR  What a reader says about a finished file HDF5 refuses because of its "open for
%   writing" mark (spec 7.1; the words of tests/crosslang/README.md), or [] when it has no mark.
%   A program that has it open to write now: lbd:held; one that stopped while it had: lbd:marked,
%   naming the repair.
err = [];
if ~lbd_superblock("marked", path), return; end
[~, n, e] = fileparts(path);
who = lbd_held_by(path, 0);
if who ~= ""
    err = MException('lbd:held', '%s', sprintf('%s is open for writing in %s; close it there, then read it again', ...
        n + e, who));
    return
end
err = MException('lbd:marked', '%s', sprintf(['%s was being changed when its program stopped, so HDF5 still ' ...
    'marks it as open for writing. Its data is most likely intact: lbd.recover("%s") (or Repair in LBD Viewer) ' ...
    'repairs it.'], n + e, path));
end
