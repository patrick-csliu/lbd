"""Read any .lbd file whole (`lbd plugin check`: a converter's output read in every language):
FILE loaded and each value's data read; one line per value, `<name> <shape>`. A file that can't be
read ends with an error and a non-zero exit code."""

import sys

import lbd

d = lbd.load(sys.argv[1])
for name, v in d.values.items():
    print(name, "x".join(str(n) for n in v.data.shape) or "1")
