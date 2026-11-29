function path = recover(path, opts)
%LBD.RECOVER  Make a stopped .writing file into an .lbd file with everything it holds.
%   lbd.recover("rabi.lbd.writing")   % returns "rabi.lbd"
%   A Writer that stopped before finishing (a crash, an error, a script ended without close)
%   leaves "name.lbd.writing"; this copies what was written into "name.lbd" (or "name (2).lbd"
%   ... if that is taken), checks the copy, and removes the .writing file and its heartbeat
%   "name.lbd.live". Points never measured stay NaN (or masked). The file keeps its Id, and its
%   Writer stays the program that measured; its attribute recovered_by names this one. Refused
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
%   lbd.recover("rabi.lbd")   % a finished file left with HDF5's mark: repaired in place
%   A program stopped while it changed a finished file in place (a label, the saved view,
%   lbd.open(..., Mode="r+")) leaves HDF5's "open for writing" mark in it, and every reader
%   refuses it (lbd:marked); its data is most likely intact. recover copies it beside it
%   ("name.lbd.tmp-<pid>"), clears the mark on the copy, checks that the copy reads, and puts it
%   in the file's place, forced to the disk (spec 7.1). It refuses while a program has the file
%   open (lbd:held), when the file changed during the repair (lbd:changed: nothing is replaced),
%   and a file without the mark (nothing to repair). Keep=true: the repaired copy is
%   "name (repaired).lbd", and the file stays as it is. A "name.lbd" without the mark whose
%   "name.lbd.writing" exists means that file being written.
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
[~, ~, ext] = fileparts(path);
if lower(ext) == ".lbd" && isfile(path) && (lbd_superblock("marked", path) || ~isfile(path + ".writing"))
    path = repair(path, opts.Keep);          % a finished file with HDF5's mark (spec 7.1)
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
mark = [];                                      % the superblock's bytes before the mark was cleared in src
if lbd_superblock("finishing", src)
    if keep                                      % the file stays as it is: repair a copy
        scratch = string(tempname);
        mkdir(scratch);
        readFrom = fullfile(scratch, srcName);
        copyfile(src, readFrom);
    else
        mark = lbd_superblock("head", src);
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
    if isempty(mark), rethrow(err); end
    lbd_superblock("restore", src, mark);        % as it was: readers refuse it at once, saying why
    if ~isfile(extractBefore(src, strlength(src) - strlength(".writing") + 1) + ".live")   % it comes with the first write
        why = MException('lbd:invalid', '%s', sprintf(['%s: its program stopped while the file was being made, ' ...
            'before anything was measured into it, and HDF5 had written only part of it (HDF5: %s). There is ' ...
            'nothing to recover; the file can be deleted'], srcName, err.message));
    else
        why = MException('lbd:damaged', '%s', sprintf(['%s was being finished when its program stopped, and HDF5 ' ...
            'had written only part of the file''s description then, so it can''t be read back (HDF5: %s). The ' ...
            'file is kept as it is; a copy or backup of the folder may hold it whole'], srcName, err.message));
    end
    throw(why.addCause(err));
end
lbd_crash_point("recover.copied");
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
d.Recovering = true;                         % Writer stays the program that measured (F-1224)
d.save(target);
d.Recovering = false;
check = lbd.info(target);
if check.Id ~= d.Id || ~isequal(sort(string(fieldnames(check.Values))), sort(string(fieldnames(d.Values))))
    error('lbd:invalid', 'recovering %s: the copy %s doesn''t match; %s is kept', src, target, src);
end
lbd_crash_point("recover.saved");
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

function target = repair(path, keep)
% A finished file left with HDF5's mark (spec 7.1): a copy beside it, the mark cleared on the
% copy, the copy read back, then put in the file's place (KEEP: beside it, "(repaired)").
[folder, n, e] = fileparts(path);
name = n + e;
refuseHeld(path, name);                  % first: a program holding it may keep others from reading it
if ~lbd_superblock("marked", path)
    error('lbd:invalid', '%s has no HDF5 "open for writing" mark: HDF5 opens it as it is, so there is nothing to repair', name);
end
before = version(path);
tmp = path + ".tmp-" + string(feature('getpid'));
cleanup = onCleanup(@() deleteIfThere(tmp));
copyfile(path, tmp, 'f');
lbd_crash_point("repair.copied");
lbd_superblock("clear", tmp);
lbd_crash_point("repair.cleared");
try
    state = warning('off', 'all');       % only "does it read": its warnings come when it is read
    restore = onCleanup(@() warning(state));
    lbd.info(tmp);
    h5info(tmp);                         % every object's header, not only the description's
    clear restore
catch err
    why = MException('lbd:damaged', '%s', sprintf(['%s was being changed when its program stopped, and HDF5 had ' ...
        'written only part of it then, so it can''t be read back even without the mark (%s). The file is kept ' ...
        'as it is; a copy or backup of it may hold it whole'], name, err.message));
    throw(why.addCause(err));
end
refuseHeld(path, name);
if ~isequal(version(path), before)
    error('lbd:changed', '%s changed while it was repaired; nothing was replaced. Try again.', name);
end
if keep
    target = lbd_free_name(fullfile(folder, n + " (repaired)" + e));
else
    target = path;
end
lbd_force_to_disk(tmp);                  % on the disk before it replaces the file (spec 7.1)
started = tic;
while true
    [ok, msg] = movefile(tmp, target, 'f');
    if ok, break; end
    if ~ispc || toc(started) > 3
        error('lbd:held', '%s', sprintf('couldn''t repair %s: %s. Nothing was replaced.', name, msg));
    end
    pause(0.05);
end
lbd_force_to_disk(target, "folder");
end

function refuseHeld(path, name)
who = lbd_held_by(path);
if who ~= ""
    error('lbd:held', '%s is open in %s; close it there, then repair it.', name, who);
end
end

function v = version(path)
f = java.io.File(char(path));
v = [f.length() f.lastModified()];
end

function deleteIfThere(p)
if isfile(p), delete(p); end
end
