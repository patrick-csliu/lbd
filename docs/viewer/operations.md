# Operations and equations

Changing the data you see in Explore with operations and equations, without changing the file.
Back to [Explore](explore.md).

Both are in the controls' **Processing** section and work on the active panel. They are Explore
only: remembered with the view on this computer, never written into the file; **Figure** always
shows the stored data.

## Operations

![Operations: a background removed along the vertical axis](img/operations.png)

1. **The operations**, in order; here one: the mean along the map's vertical axis subtracted from
   each column, which removes the background and leaves what changes along that axis.
2. *The plot* shows the result; its colour bar says what (the value − mean, in dB).

**+ Add operation** adds one, in any order and as many as you like; each runs on the result of the
ones above it.

*On complex values*, these work on the complex numbers themselves, before **Complex values**
(magnitude, dB, phase …) turns them into numbers to plot. They stay at the top of the list:

| Operation | What it does |
|---|---|
| **Electrical delay** τ | × e^(i·2π·f·τ) along the horizontal axis (a frequency): removes the phase slope of a cable. **Calculate** finds τ from the phase slope between the two cursors (else in view), on cursor 1's trace (else all shown traces). |
| **Rotation** φ | × e^(iφ). **Calculate** finds the angle that puts the spread of the I/Q points onto the real axis (between the cursors, or in view). |
| **Auto-rotate each trace** | turns each trace by its own such angle, so they line up. |
| **I/Q histogram** | counts the complex points of all shown traces in the I/Q plane (N × N bins): a map, with I and Q as its axes. It is the last operation; ones after it say so. |

*On the values as shown:*

| Operation | What it does | Unit |
|---|---|---|
| **Subtract the mean** | each trace minus its mean; *along* a map's other axis it removes a background that changes from row to row | as before |
| **Normalize** | (value − mean) / standard deviation | none (σ) |
| **Scale 0 to 1** | (value − lowest) / (highest − lowest) of each trace, so curves of very different heights can be compared by their shape. A constant trace has no shape: it is left out, and a note counts them | none |
| **Derivative** | d/dx, with the real steps (uneven ones too) | none: the label says what it is (d signal/d Frequency) |
| **Smooth** | a **running mean** over N points; a **Gaussian** of width σ points (it reaches ±3σ); or the **median** of N points (N odd: a one-point spike goes, a step stays sharp). Missing points are skipped and stay missing | as before |
| **Subtract the first trace** / **Subtract the previous trace** | across the traces (or a map's rows) | as before |
| **Average of the traces** / **Std of the traces** | one curve from the shown traces | as before |
| **FFT** | amplitude spectrum, positive frequencies (a sine of amplitude A peaks at A, also at the highest frequency); needs evenly spaced points without gaps | as before; the new axis: Frequency in Hz from a time in s, Time in s from a frequency in Hz (with the usual prefix); from any other unit none (its label says 1/…) |
| **Histogram** | counts of the values, in N bins; the value becomes the horizontal axis | counts |

- Each operation runs *along* an axis: the horizontal axis (within each trace, or each row of a
  map), or *across the traces* (the curves of one curve per …, or along a map's vertical axis).
  Operations across traces use only the traces you chose.
- ▲ ▼ move an operation, **×** removes it, its box turns it off; **on** at the top turns them
  all off, to compare with the stored data.
- An operation that can't apply where it is (an FFT on uneven steps, "subtract the previous
  trace" after averaging) turns red with the reason; the plot shows the result of the operations
  above it. A complex-only operation kept on a real value says *on complex values only*.
- Under the list: what the plot shows now, and in which unit. Units aren't worked out: an
  operation that keeps the unit keeps it, one that changes it shows none.
- *Nothing is hidden silently.* Points a log scale can't show are counted in a note ("57 points
  ≤ 0 aren't shown on the log vertical axis"); a log scale with no value above 0 stays linear and
  says so; when an operation leaves nothing to show (Normalize of a constant trace), the plot says
  why.

### Cursors after operations

Cursors read the values as shown and, while each shown point is still one stored point, also the
stored value: `signal − mean = 1.07 dB … (stored: signal = 0.19 dB)`. After an average, an FFT or
a histogram the points are new ones, so only the shown value is read, and a cut can't be saved
(turn the operations off to save the stored data).

### Which operations each plot type offers

**+ Add operation** lists only these:

| Plot type | Operations |
|---|---|
| Curves, Heat map | all of them |
| Matrix, Bars, 3D bars | Subtract the mean, Normalize, Scale 0 to 1 |
| Histogram | Electrical delay, Rotation, Auto-rotate, Subtract the mean, Normalize, Scale 0 to 1, Derivative, Smooth: on the numbers, before they are counted |
| Scatter | Rotation and Auto-rotate (they turn the I/Q plane's points; Auto-rotate turns all shown points together), Subtract the mean (each axis minus its mean); the side histograms follow |
| A variable sweep's map | none yet |

The list stays when you choose another plot type (and a view saved on one type keeps it on
another). An operation this type doesn't offer is left out, and its row says so ("left out:
Smooth (not offered on Bars)"); the others run. A type that takes no operations shows the stored
data, with a line at the top of **Processing**. The panel's toolbar shows **⚠ N operations not
applied** (click it to open Processing), and the section's title counts them. Back on the first
type, everything runs again; your ticks are never changed. Equations are kept the same way for
the types that use them (Curves, Heat map).

## Equations

![Equations, with the names they can use](img/equations.png)

1. *The legend:* what each name stands for, in stored units.
2. **An equation:** here each row of the map divided by its own maximum.

Below the operations are the fields `x =` and `y =` (for a map also `z =`). They work on the data
after the operations; an empty field leaves that part as it is. Type a formula and press Enter
(Esc puts the old one back).

**Names and functions**, above the fields, says what each name stands for and in which unit, then
the functions in groups and a few examples. Click a name, a function or an example to put it into
the field you used last, at its text cursor.

- `x`, `y`: the horizontal axis and the value as shown (after the complex mode and the
  operations); for a map `x`, `y` are its axes and `z` its value.
- Every other value of the file with the same axes, as stored (complex values stay complex:
  `abs(reference)`), and every axis, by name. An axis held by a slider is its one value. Names
  that aren't plain words go in backticks: `` `signal (ref)` ``.
- `pi`, `e`; `+ − * / **` and parentheses; the functions `sin cos tan arcsin arccos arctan
  arctan2 sinh cosh tanh exp log log10 log2 sqrt abs real imag angle conj floor ceil round clip`,
  and per trace `mean median std min max` (so `y - mean(y)` subtracts each trace's mean).

Examples: `y - 0.5 * voltage`, `abs(signal) / abs(reference)`, `x * 1e-9`, `10 * log10(y)`.

- The numbers are in *stored units*: Hz, not GHz, so `x * 1e-9` gives GHz. The result has no
  unit; the axis is labelled with the equation.
- A new equation shows that axis whole: its old limits were in the old numbers. The other axis
  keeps its zoom; the cursors are removed. A new `z =` clears typed colour limits. The same for
  an operation that changes what an axis measures (FFT, derivative, normalize); one that keeps
  the axes (smoothing, subtract the mean) keeps the zoom.
- Only formulas are read: LBD checks every part itself and never runs what is typed as a program.
- A field that can't be used turns red and says why (a typing mistake and where, a name that
  doesn't exist with the names that do, a complex result: take `abs()`, `real()` …); the plot
  leaves that field out.
- Points without a value (`sqrt` of a negative number, `log` of 0, 0/0) become gaps, and a note
  counts them.
- Every number is worked out as a decimal, so `y * 10**-3` and `2**70 * y` give what they say.
  A typed number beyond about 1.8e308 is refused; a result that large becomes a gap. `round(y, n)`
  takes a whole number `n`.
- `x =` may give each trace its own x, or an unsorted order (curves are then drawn point after
  point). A map's axes must stay sorted.
- A plot shown from a summary (data larger than the memory free, or than
  [**Use at most**](settings.md#memory)) has no names: equations need the full data.
- Equations are turned off with the operations' **on** switch.

Next: [Getting data out](data-out.md).
