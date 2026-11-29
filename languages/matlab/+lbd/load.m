function d = load(path, opts)
%LBD.LOAD  Read an LBD (.lbd) file.
%   d = lbd.load("sweep.lbd")
%   d = lbd.load("sweep.lbd", Values="S21")   % read data of listed values only;
%                                             % the others are described, Data = []
arguments
    path (1,1) string
    opts.Values string = string(missing)
end
loadAll = isscalar(opts.Values) && ismissing(opts.Values);
names = opts.Values;
if loadAll, names = string.empty; end
% The file's version before it is read (a change while reading counts as a change): a save of
% the whole dataset back to this file compares it (Dataset/save). It never makes a load fail: a
% file this can't open has no version (no check at its save).
version = [];
if loadAll && isfile(path) && ~endsWith(lower(path), ".writing")
    try
        version = lbd_file_version(path);
    catch
        version = [];     % can't be read now (held by another program): HDF5 reads or refuses it as before
    end
end
d = lbd.Dataset.fromFile(path, loadAll, names);
d.Version = version;
end
