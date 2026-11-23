function text = lbd_measured_elsewhere(src)
%LBD_MEASURED_ELSEWHERE  Whether the .writing file SRC may still be measured on another computer
%   (spec section 7): its heartbeat name.lbd.live names another computer and changed lately (as
%   this computer's clock sees the file's time; a time ahead of it counts as lately). Returns what
%   to say about it, or "" when it may not. A heartbeat that can't be read but changed lately
%   counts too: when in doubt, the file is kept.
ALIVE_MIN = 600;      % seconds: a heartbeat changed within this may still be measuring
text = "";
beat = extractBefore(src, strlength(src) - strlength(".writing") + 1) + ".live";
if ~isfile(beat), return; end
listing = dir(beat);
age = (now - listing.datenum) * 86400;
try
    s = jsondecode(fileread(beat));
    if ~isstruct(s), error('lbd:live', 'not an object'); end
catch
    if age < ALIVE_MIN
        [~, n, e] = fileparts(beat);
        text = sprintf('its heartbeat %s can''t be read but changed %s', n + e, agoText(age));
    end
    return
end
computer = "";
if isfield(s, 'computer') && (ischar(s.computer) || isstring(s.computer)), computer = strtrim(string(s.computer)); end
if strlength(computer) == 0 || strcmpi(computer, strtrim(thisComputer())), return; end
every = number(s, 'beat_every');
if every <= 0, every = 30; end
alive = max(ALIVE_MIN, 3 * number(s, 'longest_gap') + 2 * every);
if age < alive
    text = sprintf('its heartbeat says it is measured on %s (changed %s)', computer, agoText(age));
end
end

function x = number(s, key)
x = 0;
if isfield(s, key) && isnumeric(s.(key)) && isscalar(s.(key)) && isfinite(s.(key)), x = double(s.(key)); end
end

function name = thisComputer()
% As the heartbeat writes it (lbd_live_beat).
try
    name = string(java.net.InetAddress.getLocalHost().getHostName());
catch
    name = string(getenv('COMPUTERNAME'));
end
end

function t = agoText(age)
if age < 0
    t = 'with a time ahead of this computer''s clock';
elseif age < 90
    t = sprintf('%d s ago', round(age));
else
    t = sprintf('%d min ago', round(age / 60));
end
end
