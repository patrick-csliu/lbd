function path = recover(path, opts)
%LBD.RECOVER  Make a stopped .writing file into an .lbd file with everything it holds.
%   lbd.recover("rabi.lbd.writing")   % returns "rabi.lbd"
%   A Writer that stopped before finishing (a crash, an error, a script ended without close)
%   leaves "name.lbd.writing"; this copies what was written into "name.lbd" (or "name (2).lbd"
%   ... if that is taken), checks the copy, and removes the .writing file and its heartbeat
%   "name.lbd.live". Points never measured stay NaN (or masked). The file keeps its Id. Refused
%   while it is still measuring.
%
%   lbd.recover("rabi.lbd.writing", Keep=true)   % returns "rabi (recovered).lbd"
%   Makes the copy and leaves the .writing and .live files as they are. recover does this by
%   itself, saying why, when the heartbeat names another computer, or none: the file may still
%   be measured there (it was synced here), and removing it would travel back through the sync.
%   This is never judged by the heartbeat file's time (spec section 7). Only this computer's
%   own heartbeat lets recover remove the file.
%
%   A file stopped while its writer was finishing it has its HDF5 header marked "open for
%   writing", which HDF5 refuses to read; recover clears that mark first (as HDF5's h5clear -s
%   does; on a copy when the file is kept), so the data in it is recovered too.
%
%   s = lbd.recover("rabi.lbd.rescue")
%   A rescue file is written by save when the data can't make a valid file (an axis with NaN):
%   everything given, as it was. recover returns it as a struct (error, title, description,
%   created, meta, plot, style, and axes and values as name -> struct(data, unit, axes)), to fix
%   and save as a new dataset.
arguments
    path (1,1) string
    opts.Keep (1,1) logical = false
end
if endsWith(lower(path), ".rescue")         % a save's rescue file: what it holds, as a struct
    path = lbd_rescue("read", path);
    return
end
src = lbd_writing_path(path);
if lbd.writingStatus(src) == "measuring"
    error('lbd:held', '%s is still being written (its writer holds it); recover it only after the measurement stopped', src);
end
keep = opts.Keep;
[~, n, e] = fileparts(src);
srcName = n + e;
there = lbd_measured_elsewhere(src);
if strlength(there) > 0 && ~keep
    keep = true;
    warning('lbd:elsewhere', ['%s may still be measured on %s (its heartbeat %s says so), so it is kept, ' ...
        'with its heartbeat, and the recovered copy is named "(recovered)"; removing it here would travel ' ...
        'back through a sync. Recover it again on %s once it has stopped there, or remove it by hand once ' ...
        'you know it stopped.'], srcName, there, n + ".live", there);
end
folder = fileparts(src);                 % the copy is made beside it: room for all of it
if strlength(folder) == 0, folder = string(pwd); end
listing = dir(src);
free = java.io.File(char(folder)).getUsableSpace();
if free < listing.bytes
    error('lbd:diskFull', '%s', sprintf('recovering %s needs room for a whole copy (%s); the disk has %s free.', ...
        srcName, lbd_cant_write("bytes", listing.bytes), lbd_cant_write("bytes", free)));
end
readFrom = src;
scratch = "";
if lbd_superblock("finishing", src)
    if keep                                      % the file stays as it is: repair a copy
        scratch = string(tempname);
        mkdir(scratch);
        readFrom = fullfile(scratch, srcName);
        copyfile(src, readFrom);
    end
    lbd_superblock("clear", readFrom);
    warning('lbd:repaired', ['%s was being finished when its program stopped, so HDF5 marked it "open for ' ...
        'writing" and refused to read it; that mark was cleared (as h5clear -s does) and the data is read as it is'], srcName);
end
state = warning('off', 'lbd:writing');
restore = onCleanup(@() warning(state));
try
    d = lbd.load(readFrom);
catch err
    if strlength(scratch) > 0, rmdir(scratch, 's'); end
    rethrow(err);
end
if strlength(scratch) > 0, rmdir(scratch, 's'); end
clear restore
name = extractBefore(src, strlength(src) - strlength(".writing") + 1);
if keep
    [folder, stem, ext] = fileparts(name);
    target = lbd_free_name(fullfile(folder, stem + " (recovered)" + ext));
else
    target = lbd_free_name(name);
end
d.keepIdentityAt(target);
d.save(target);
check = lbd.info(target);
if check.Id ~= d.Id || ~isequal(sort(string(fieldnames(check.Values))), sort(string(fieldnames(d.Values))))
    error('lbd:invalid', 'recovering %s: the copy %s doesn''t match; %s is kept', src, target, src);
end
path = target;
if keep, return; end
started = tic;
while isfile(src)
    try
        delete(src);
    catch err
        if toc(started) > 10, rethrow(err); end
    end
    if isfile(src)
        if toc(started) > 10
            who = lbd_who_has_open(src);
            if who == "", who = "another program"; end
            error('lbd:held', 'recovered %s, but can''t remove %s: %s keeps it open', target, src, who);
        end
        pause(0.1);
    end
end
beat = name + ".live";                   % its heartbeat, left by the crash
if isfile(beat), delete(beat); end
end
