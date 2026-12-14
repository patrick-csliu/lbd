function lbd_refuse_half_changed(path)
%LBD_REFUSE_HALF_CHANGED  Refuse a finished file that a stopped program left half changed (lbd:halfChanged): what would be read may
%   be wrong. LBD Viewer and LBD's Python module write a note before they change a file, and put the file right with it
%   (languages/python/src/lbd/_safe_edit.py says what a note is). A note that goes within a second was a change going on.
folder = notesFolder();
if ~isfolder(folder), return; end
started = tic;
while isNoted(folder, path)
    if toc(started) > 1
        [~, n, e] = fileparts(string(path));
        error('lbd:halfChanged', ['%s may be half changed: a program was stopped while it changed this file. Open it once in LBD ' ...
            'Viewer, or with lbd in Python: that puts it right. Then try again. Nothing was read or written.'], n + e);
    end
    pause(0.05);
end
end

function yes = isNoted(folder, path)
yes = false;
found = dir(fullfile(folder, '*.undo'));
if isempty(found), return; end
wanted = plain(java.io.File(char(path)).getCanonicalPath());
for k = 1:numel(found)
    fid = fopen(fullfile(folder, found(k).name), 'r');
    if fid < 0, continue; end
    closer = onCleanup(@() fclose(fid));
    start = fread(fid, 20, '*uint8')';       % (nothing: its program has it locked, so the data file too)
    if numel(start) < 20 || ~isequal(char(start(1:8)), 'LBDUNDO1'), continue; end
    n = double(typecast(start(9:16), 'uint64'));
    if n > found(k).bytes, continue; end
    try
        info = jsondecode(native2unicode(fread(fid, n, '*uint8')', 'UTF-8'));
    catch
        continue                             % cut off while it was written: the file wasn't touched
    end
    fseek(fid, -8, 'eof');
    if isequal(char(fread(fid, 8, '*uint8')'), 'FINISHED'), continue; end
    if isunix && isfile('/etc/machine-id') && strtrim(string(fileread('/etc/machine-id'))) ~= string(info.computer)
        continue                             % another computer's (a home folder they share)
    end
    yes = yes || plain(info.path) == wanted;
end
end

function p = plain(p)
p = string(p);
if ispc, p = replace(lower(p), '/', '\'); end
end

function folder = notesFolder()
% As notes_folder in _safe_edit.py
home = string(java.lang.System.getProperty('user.home'));
folder = string(getenv('LBD_CONFIG_DIR'));
if folder ~= ""
    folder = fullfile(folder, 'undo');
    return
end
if ispc
    base = string(getenv('LOCALAPPDATA'));
    if base == "", base = fullfile(home, 'AppData', 'Local'); end
elseif ismac
    base = fullfile(home, 'Library', 'Application Support');
else
    base = string(getenv('XDG_STATE_HOME'));
    if base == "", base = fullfile(home, '.local', 'state'); end
end
folder = fullfile(base, 'lbd', 'undo');
end
