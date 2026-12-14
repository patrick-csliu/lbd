function done = lbd_replace(tmp, path, forced, changed)
%LBD_REPLACE  Put the finished temporary file TMP in place of PATH (spec section 7.1): forced to the disk,
%   renamed, the folder forced. On Windows the file can't be replaced while another program has it open, even
%   for a moment (LBD Viewer reading the new version, a sync client, an antivirus scan): tried again for up to 3 s.
%   FORCED (default false): TMP is on the disk already.
%   CHANGED (default: none): asked just before every try, since the program that had the file open may have changed it.
%   When it says true nothing is replaced, TMP stays, and DONE is false.
%   Refused: lbd:readOnly, lbd:held, lbd:write, TMP removed and PATH as it was.
if nargin < 3, forced = false; end
if nargin < 4, changed = @() false; end
done = false;
try
    if ~forced, lbd_force_to_disk(tmp); end
    started = tic;
    while true
        if changed(), return; end
        [ok, msg] = movefile(tmp, path, 'f');
        if ok, break; end
        if ~ispc || toc(started) > 3
            why = lbd_cant_write(path, 0, MException('lbd:write', '%s', msg), false);
            if isempty(why)
                [~, n, e] = fileparts(path);
                why = MException('lbd:write', '%s', sprintf('couldn''t write %s: %s. Nothing was replaced.', n + e, msg));
            end
            throw(why);
        end
        pause(0.05);
    end
    done = true;
catch err
    if isfile(tmp), delete(tmp); end
    rethrow(err);
end
end
