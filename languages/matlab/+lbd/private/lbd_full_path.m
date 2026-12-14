function full = lbd_full_path(path)
%LBD_FULL_PATH  The whole path of a file, as a string, a link followed. Java writes a relative path out from the folder MATLAB
%   started in, not from the one a later CD went to, so it is made whole from PWD first.
p = char(path);
if ispc
    whole = startsWith(p, {'\', '/'}) || (numel(p) > 2 && p(2) == ':');
else
    whole = startsWith(p, '/');
end
if ~whole, p = fullfile(pwd, p); end
full = string(java.io.File(p).getCanonicalPath());
end
