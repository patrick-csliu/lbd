function tmp = lbd_temporary_name(path)
%LBD_TEMPORARY_NAME  The name of a temporary copy of PATH beside it: ~<name>.<pid>.tmp, which sync tools
%   (Synology Drive, OneDrive) leave alone and LBD Viewer names when a stopped program left one.
[folder, n, e] = fileparts(string(path));
if folder == "", folder = "."; end        % (a name that starts with ~ alone could be taken for a home folder)
tmp = fullfile(folder, "~" + n + e + "." + string(feature('getpid')) + ".tmp");
end
