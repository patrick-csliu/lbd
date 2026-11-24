function tf = lbd_on_network_share(path, mounts)
%LBD_ON_NETWORK_SHARE Whether PATH (a file or folder) is on a network share: on Windows a UNC
%   path or a network drive; on Linux and macOS a mount of a network file system (NFS, SMB, ...;
%   the list LBD Viewer uses). Only for a warning: never fails (unknown: false).
%   lbd_on_network_share(path, mounts): with the mount table given (N x 2 strings: mount point,
%   file system), for the tests.
tf = false;
try
    p = char(path);
    if ispc && nargin < 2
        if startsWith(p, '\') || startsWith(p, '//')        % \server\share\...
            tf = true;
            return
        end
        if numel(p) < 2 || p(2) ~= ':'                       % relative: from the current folder
            p = fullfile(pwd, p);
            if startsWith(p, '\')
                tf = true;
                return
            end
        end
        drive = System.IO.DriveInfo(p(1:2));
        tf = string(drive.DriveType) == "Network";
        return
    end
    if nargin < 2, mounts = mountTable(); end
    if ~startsWith(p, '/'), p = fullfile(pwd, p); end
    p = string(p);
    best = "";
    fs = "";
    for k = 1:size(mounts, 1)
        point = mounts(k, 1);
        inside = point == "/" || p == point || startsWith(p, strip(point, 'right', '/') + "/");
        if inside && strlength(point) > strlength(best)
            best = point;
            fs = lower(mounts(k, 2));
        end
    end
    tf = any(fs == networkFileSystems());
catch
    tf = false;
end
end

function names = networkFileSystems()
% As LBD Viewer's library_watch.NETWORK_FILE_SYSTEMS.
names = ["nfs" "nfs4" "cifs" "smb3" "smbfs" "afpfs" "webdav" "davfs" "fuse.davfs2" "sshfs" "fuse.sshfs" ...
    "afs" "9p" "ncpfs" "ceph" "fuse.ceph" "glusterfs" "fuse.glusterfs" "lustre" "fuse.rclone"];
end

function mounts = mountTable()
% (mount point, file system) of every mount: /proc/mounts on Linux, `mount` on macOS.
mounts = strings(0, 2);
if ismac
    [status, out] = system('/sbin/mount');
    if status ~= 0, return; end
    for line = splitlines(string(out))'               % "//user@nas/share on /Volumes/share (smbfs, ...)"
        if contains(line, " on ") && contains(line, " (")
            rest = extractAfter(line, " on ");
            at = strfind(rest, " (");
            point = extractBefore(rest, at(end));
            fs = strtrim(extractBefore(extractAfter(rest, at(end) + 1) + ",", ","));
            mounts(end+1, :) = [point strip(fs, ')')]; %#ok<AGROW>
        end
    end
else
    text = fileread('/proc/mounts');
    for line = splitlines(string(text))'
        parts = split(strtrim(line));
        if numel(parts) >= 3
            mounts(end+1, :) = [replace(parts(2), "\040", " ") parts(3)]; %#ok<AGROW>
        end
    end
end
end
