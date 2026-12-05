# Read any .lbd file whole (`lbd plugin check`: a converter's output read in every language): FILE
# loaded and each value's data read; one line per value, `<name> <shape>`. A file that can't be read
# ends with an error and a non-zero exit code.
using LBD

d = LBD.load(ARGS[1])
for (name, v) in d.values
    shape = size(v.data)
    println(name, " ", isempty(shape) ? "1" : join(shape, "x"))
end
