function computer = lbd_measured_elsewhere(src)
%LBD_MEASURED_ELSEWHERE  Whether the .writing file SRC may still be measured on another computer
%   (spec section 7): its heartbeat name.lbd.live names another computer, or names none, or
%   can't be read. Returns that computer ("another computer" when the heartbeat doesn't name
%   one), or "" when there is no heartbeat or it is this computer's (then the guard tells).
%   Never judged by the heartbeat file's time: a sync tool may deliver it late, and the
%   computers' clocks differ. When in doubt, the file is kept.
computer = "";
beat = extractBefore(src, strlength(src) - strlength(".writing") + 1) + ".live";
if ~isfile(beat), return; end
named = "";
try
    s = jsondecode(fileread(beat));
    if isstruct(s) && isfield(s, 'computer') && (ischar(s.computer) || isstring(s.computer)) && isscalar(string(s.computer))
        named = strtrim(string(s.computer));
    end
catch
end
if strlength(named) == 0
    computer = "another computer";
elseif ~isThisComputer(named)
    computer = named;
end
end

function tf = isThisComputer(name)
% NAME is this computer's: as the heartbeat writes it (lbd_live_beat), or as other programs do
% (the system's name; "LAB-PC" and "lab-pc.local" are one computer).
mine = strings(1, 0);
try
    mine(end+1) = string(java.net.InetAddress.getLocalHost().getHostName());
catch
end
mine = [mine string(getenv('COMPUTERNAME')) string(getenv('HOSTNAME'))];
mine = mine(strlength(mine) > 0);
short = @(n) lower(extractBefore(n + ".", "."));
tf = any(short(strtrim(mine)) == short(name));
end
