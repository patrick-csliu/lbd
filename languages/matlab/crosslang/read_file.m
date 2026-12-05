function read_file(file)
%READ_FILE  Read any .lbd file whole (`lbd plugin check`: a converter's output read in every
%language): FILE loaded and each value's data read; one line per value, `<name> <shape>`. A file
%that can't be read ends with an error (and `matlab -batch` with a non-zero exit code).
d = lbd.load(file);
for name = string(fieldnames(d.Values))'
    fprintf('%s %s\n', name, strjoin(string(size(d.Values.(name).Data)), "x"));
end
end
