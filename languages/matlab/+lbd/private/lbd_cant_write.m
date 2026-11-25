function err = lbd_cant_write(path, needed, cause, folderAlso)
%LBD_CANT_WRITE  Why PATH couldn't be written, in the words every LBD uses (tests/crosslang/
%   README.md, "File safety"): its folder doesn't exist, the disk is full, the file or its
%   folder is read-only, or another program has it open. Returns an MException to throw
%   (lbd:noFolder, lbd:diskFull, lbd:readOnly, lbd:held), or [] when none of these is why.
%   NEEDED  the bytes the write needs, as far as known (0: unknown)
%   CAUSE   the error met (an MException), or [] when asked before anything is written: then
%           only a missing folder and a read-only file are looked for (nothing is created to
%           find out more)
%   FOLDERALSO  (default true) also look at the folder: read-only, full. False after a rename
%           failed: the new file was written, so the folder isn't why; then a file that isn't
%           read-only is held by another program (Windows; elsewhere [] is returned).
%   lbd_cant_write("bytes", n) is N as text, e.g. "1.2 GB" (for the tests).
if isequal(path, "bytes")
    err = bytesText(needed);
    return
end
if nargin < 4, folderAlso = true; end
err = [];
path = string(path);
[folder, n, e] = fileparts(path);
name = n + e;
if strlength(folder) == 0, folder = string(pwd); end
if ~isfolder(folder)
    err = MException('lbd:noFolder', '%s', sprintf('couldn''t write %s: the folder %s doesn''t exist; make it first, or save elsewhere.', ...
        name, folder));
    return
end
if isfile(path) && ~java.io.File(char(path)).canWrite()
    err = MException('lbd:readOnly', '%s', sprintf('couldn''t write %s: it is read-only. Nothing was replaced.', name));
    return
end
if isempty(cause), return; end
if folderAlso
    if isfolder(folder) && ~canMakeFileIn(folder)
        err = MException('lbd:readOnly', '%s', sprintf('couldn''t write %s: the folder %s is read-only. Nothing was replaced.', ...
            name, folder));
        return
    end
    free = java.io.File(char(folder)).getUsableSpace();
    if isfolder(folder) && (free < max(needed, 1024^2))     % less than needed, or less than 1 MiB left
        err = MException('lbd:diskFull', '%s', sprintf('couldn''t write %s: the disk is full (%s free; %s needed). Nothing was replaced.', ...
            name, bytesText(free), bytesText(max(needed, 1024^2))));
        return
    end
    return
end
if ~ispc, return; end                 % elsewhere a rename isn't refused for a file held open
who = lbd_who_has_open(path);
if who == "", who = "another program"; end
err = MException('lbd:held', '%s', sprintf('couldn''t write %s: it is open in %s; close it there and save again.', name, who));
end

function ok = canMakeFileIn(folder)
% Whether a file can be made in FOLDER (an empty one, removed at once).
try
    probe = java.io.File.createTempFile('lbd-', '.probe', java.io.File(char(folder)));
    probe.delete();
    ok = true;
catch
    ok = false;
end
end

function t = bytesText(n)
units = ["bytes" "kB" "MB" "GB" "TB"];
k = 1;
n = double(n);
while n >= 1000 && k < numel(units)
    n = n / 1000;
    k = k + 1;
end
if k == 1
    t = sprintf('%d bytes', round(n));
elseif n < 10
    t = sprintf('%.1f %s', n, units(k));
else
    t = sprintf('%d %s', round(n), units(k));
end
end
