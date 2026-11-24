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
% the whole dataset back to this file compares it (Dataset/save).
version = [];
if loadAll && isfile(path) && ~endsWith(lower(path), ".writing")
    version = lbd_file_version(path);
end
d = lbd.Dataset.fromFile(path, loadAll, names);
d.Version = version;
end
