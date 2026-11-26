# Data types

Which types each language stores in a file, and what it reads back, for values and for
metadata.

## Values

Values keep their numeric type. These types are allowed:

| LBD type | Python (NumPy) | MATLAB | Julia |
|---|---|---|---|
| `float64` | `float64` | `double` | `Float64` |
| `float32` | `float32` | `single` | `Float32` |
| `int8` … `int64` | `int8` … `int64` | `int8` … `int64` | `Int8` … `Int64` |
| `uint8` … `uint64` | `uint8` … `uint64` | `uint8` … `uint64` | `UInt8` … `UInt64` |
| `complex128` | `complex128` | complex `double` | `ComplexF64` |
| `complex64` | `complex64` | complex `single` | `ComplexF32` |
| `bool` | `bool` | `logical` | `Bool` |

- *Complex data* is stored the way h5py and HDF5.jl store it natively (an HDF5 compound with
  members `r` and `i`). You don't have to split it into two arrays.
- *Booleans* (masks, flags) are stored as 0/1 bytes with a flag, and come back as booleans.
- *Missing values* are `NaN`, which works for floating-point types only; integers and booleans
  filled by `write` get a [measured mask](../getting-started/writing-while-measuring.md#points-not-measured).
- *Axes* must be real numbers (integer or floating point).
- By default every writer keeps the type of the data you pass in. You can force one, for example
  to store `float32` and halve the file size; a type that would drop the imaginary part of
  complex data, or change a number, is refused.

=== "Python"

    | You pass | Stored as | Read back as |
    |---|---|---|
    | float, integer, complex and bool arrays | as in the table | the same type |
    | float16 | float32 | float32 |
    | long double | float64 (with a warning) | float64 |
    | a Python number | 0-D array | 0-D array (`float(d["x"].data)` gives the number) |
    | strings, objects | refused | — |

=== "MATLAB"

    | You pass | Stored as | Read back as |
    |---|---|---|
    | `double`, `single`, `int8` … `uint64`, `logical` | as in the table | the same class |
    | complex `double` / `single` | complex128 / complex64 | complex, even if every imaginary part is 0 |

    1-D data always arrives as a column vector.

=== "Julia"

    | You pass | Stored as | Read back as |
    |---|---|---|
    | `Float64`, `Float32`, integers, `ComplexF64`, `ComplexF32`, `Bool` | as in the table | the same type |
    | `Float16` | float32 | `Float32` |
    | a single number (no axes) | scalar | the number itself (not a 0-d array) |

Arrays keep their shape across languages:
[Dimension order](../getting-started/concepts.md#dimension-order-is-the-same-in-every-language).

## Metadata

Metadata can be text, numbers (integer, floating point or complex), numeric arrays, lists of
text, or nested groups. True/false values are stored as the integers 1/0. What can't be stored is
refused when it is set: see [Metadata](../getting-started/concepts.md#metadata) for that rule and
the 64 KB limit.

=== "Python"

    | You put in `meta` | Stored as | Read back as |
    |---|---|---|
    | `str` | UTF-8 text | `str` |
    | `int` | int64 | `int` |
    | `float` | float64 | `float` |
    | `complex` | complex | `complex` |
    | `bool` | int64 0/1 | `int` |
    | NumPy scalar | its type | int64, float64, complex128: a Python number; any other type (`np.int32`, `np.uint64`, `np.float32` …): that NumPy scalar, so saving again keeps the type |
    | list/tuple/array of numbers | array (any number of dimensions) | `numpy.ndarray` |
    | list of `str` | text array | `list[str]` |
    | `dict` | sub-group | `dict` |
    | `None` | refused when set | — |

=== "MATLAB"

    | You put in `Meta` | Stored as | Read back as |
    |---|---|---|
    | string, char row | UTF-8 text | string |
    | string array, cellstr (1-D) | text array | string row |
    | `double`, `single`, integers | same class | same class |
    | `logical` | int64 0/1 | `int64` |
    | complex numbers | complex | complex |
    | vectors | 1-D array | column vector |
    | matrices, N-D arrays | array (logical order kept) | same size |
    | `datetime` | ISO-8601 text | string |
    | nested struct | sub-group | struct |
    | `[]`, struct arrays, cells, objects | refused when set | — |

    - *Integers from other languages:* Python and Julia write whole numbers as 64-bit integers,
      so `averages = 4` written in Python is `int64(4)` in MATLAB. Arithmetic with `double` then
      gives `int64` results; convert with `double(d.Meta.averages)` when you need a double.
      MATLAB itself writes numbers as `double` unless you pass an integer type.
    - *Keys that aren't MATLAB names* are read under a field name of their own
      (`matlab.lang.makeValidName`, made unique when two keys would give one; warning
      `lbd:metaKey`), and a save writes them back under their own key.
    - *Saving a loaded file again keeps its metadata as stored*: each key, and the shape of an
      entry whose class and size you didn't change (a list of one number stays a list, a 1-by-3
      matrix stays a matrix).
    - *Plot, Style and StyleBase* are read back as structs, through `jsondecode`. Lists of text
      become cell arrays; use `string(d.Plot.values)` to get a string array. Keys that aren't
      MATLAB names are renamed in the struct (`"signal.db"` is `d.Style.quantities.signal_db`,
      `"xtick.major.pad"` is `xtick_major_pad`), and a one-item list can show as a single value.
      The file still gets them back exactly: LBD keeps the saved view's text as it was read,
      writes it back unchanged when you didn't change it, and when you did, changes only what you
      changed (keys keep their written names, lists stay lists, settings this LBD doesn't know
      are kept).

=== "Julia"

    | You put in `meta` | Stored as | Read back as |
    |---|---|---|
    | `String`, `Symbol` | UTF-8 text | `String` |
    | `Int`, `Float64`, other reals | same type | same type |
    | `Complex` | complex | `Complex` |
    | `Bool` | Int64 0/1 | `Int64` |
    | arrays of numbers (any dimensions) | array | `Array` of the same size |
    | `Vector{String}` | text array | `Vector{String}` |
    | `Tuple` | array | `Vector` |
    | `AbstractDict`, `NamedTuple` | sub-group | `OrderedDict{String,Any}` |
    | `BigFloat` | Float64 | `Float64` |
    | `BigInt`, `Rational`, `Irrational` (`π`) | refused ("can't store value of type BigInt in meta"): convert it first, e.g. `Float64(x)` or `string(x)` | — |
    | `nothing`, `missing` | refused when set | — |

    `d.meta = Dict(...)` and `w.meta = ...` are checked at once; an entry put into the `Dict` by
    hand (`d.meta["x"] = nothing`) is checked at the save, and left out there with a warning.
    The saved view (`plot`, `style`, `style_base`) is read as an `OrderedDict`, so a save writes
    its keys back in the same order, every setting kept.

## Next

[Recipes](recipes.md): short answers to common tasks.
