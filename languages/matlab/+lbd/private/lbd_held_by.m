function who = lbd_held_by(path, wait)
%LBD_HELD_BY  Whether a program (also this MATLAB) has PATH open now: "" if none does, else who
%   (its name, or "another program"). A program that has it open only for a moment (an antivirus
%   scan, a reader) is waited for up to WAIT seconds (default 1).
%   Windows: the file can't be opened without sharing it (any other open handle refuses that).
%   Elsewhere: lsof lists a program.
if nargin < 2, wait = 1; end
started = tic;
while true
    busy = isBusy(path);
    if ~busy
        who = "";
        return
    end
    if toc(started) >= wait
        who = lbd_who_has_open(path);
        if who == "", who = "another program"; end
        return
    end
    pause(0.05);
end
end

function busy = isBusy(path)
if ispc
    try
        p = char(path);
        if numel(p) < 2 || (p(2) ~= ':' && ~startsWith(p, '\')), p = fullfile(pwd, p); end
        f = System.IO.File.Open(p, System.IO.FileMode.Open, System.IO.FileAccess.Read, System.IO.FileShare.None);
        f.Close();
        busy = false;
    catch
        busy = isfile(path);              % gone: nobody holds it
    end
else
    busy = lbd_who_has_open(path) ~= "";
end
end
