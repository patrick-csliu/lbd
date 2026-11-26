# How LBD works

The idea behind LBD in five minutes: one file format for your data, and a viewer in three parts.
Read it to decide whether LBD is for you.

![Your programs write .lbd files; the Library manages them, Explore looks into them, Figure makes the figures](../assets/three-parts.svg)

Lab data comes from many programs: measurement scripts, notebooks, simulations, instrument
software. Over months it piles up in folders, on several computers, each file in its own shape.
Finding last week's measurement, looking into it, and making a figure that matches last year's
all take work. LBD gives all of it one home.

## Your data: one file format

Your programs save their data as `.lbd` files, written with the small LBD module for their
programming language ([Language modules](language-modules.md)), also while they are still
measuring ([Writing while measuring](writing-while-measuring.md)). A file holds the axes you
swept, the values you measured, units, labels and metadata; the same file reads back the same in
every language. Inside it is plain HDF5. [Concepts](concepts.md) has the details.

LBD Viewer runs on your computer and shows your data in the browser. It has three parts.

## 1. Library: manage your data

Every data file under your folders, in one list:

- find it: search names, values and metadata; filter by folder, date, project, users and tags;
  sort by any column, or see the files as pictures;
- label it: a star, a project, users, tags and a comment, kept with the folder and written into
  the file itself, so they travel with it;
- keep track: new files appear by themselves, each with a preview; a measurement still being
  written shows how far it is; copies of one measurement and files that went missing are shown
  as such.

![The Library: every data file under your folders, with filters, labels and a preview](../viewer/img/page-library.png)

More in [Library](../viewer/library.md).

## 2. Explore: look into your data

Open a file and look into it interactively:

- plot it: curves, maps, scatter (also the complex plane), histograms, matrices and bars, with
  sliders for the other axes;
- read it: cursors that snap to the stored values, cuts through a map, the maximum, minimum or a
  peak; save a cut as CSV or as a new `.lbd` file;
- work on it: operations (mean, normalize, d/dx, FFT, smoothing, background, rotation, …) and
  equations, without changing the file;
- compare: several panels side by side, following each other's zoom and cursors. A file being
  measured grows on screen.

![Explore: a map with a cursor reading the stored values](../viewer/img/page-explore.png)

More in [Explore](../viewer/explore.md).

## 3. Figure: figures that always match

When a plot is right, **Open in Figure** makes the figure for a paper or a talk, exported at its
real size. Each program plots in its own way, so figures from two programs, or from two years,
rarely match. LBD's figures match because of the idea below.

![The Figure page: a heat map in the shared style, ready to export](../viewer/img/page-figure.png)

![A data file plus a style makes a figure; the same style with any data file makes figures that match](../assets/concept.svg)

### The idea: keep the data and the look apart

LBD keeps two things separate, and puts them together only when a figure is drawn.

The data file (`.lbd`)
:   What you measured: the axes you swept (a voltage, a frequency, time…) and the values on them,
    with units and labels; metadata, anything else worth keeping. Optionally a saved view: what
    to plot by default (which value, curves or a heat map, in dB or not) and the complete style it
    was saved with, so the file draws the same figure on any computer.

The style
:   How figures look: size, fonts, line widths, ticks, colours, colour maps, and fixed scales per
    quantity (a quantity always drawn from −20 to 0 dB, say). A *preset* is a named style on your
    computer, shared by LBD Viewer and Python. A *style file* (`*.lbd.json`) is the same as a
    file, to keep next to a paper's data or send to a colleague.

The figure
:   The two put together. LBD Viewer and Python's `lbd.plot` draw the data file with the style,
    with the same matplotlib code. So the same file and the same style give the same figure, on
    screen and exported to PDF, SVG or PNG at its real size.

### Why it's useful

- Figures that match: every data file drawn with the same style looks the same, whichever
  program or language wrote it, and in whichever year.
- Comparable colours and scales: with fixed scales per quantity, the same colour means the same
  value in every heat map.
- Change the look once: edit the preset, for example a larger font for slides. New figures use
  it, and the Styles page offers to bring the files saved with it up to date (**Choose files…**,
  then **Update N files**). No plotting scripts to rerun.
- One look everywhere: your own matplotlib figures can use the same style
  ([Consistent figures in your own code](../styles/consistent-figures.md)).
- Ready for print: figures export at their real size with fonts embedded. The built-in `default`
  style follows the figure rules of APS and AIP journals.
- The data stays untouched: a style never changes data; saving a view only adds the plot settings
  and the style to the file.

### How the pieces combine

When a figure is drawn, the settings are applied in this order; a later one wins:

1. The style: the one saved in the data file, when it has one; otherwise the preset the file
   names, if it exists on this computer; otherwise your default preset. A style file or preset
   you choose replaces it.
2. The data file's own style changes, if it has any, such as "this figure is 120 mm wide".
3. What you changed in the viewer and haven't saved yet.

So the shared look stays in one place (the style), and an exception for one figure is stored with
that figure's data.

## Next

[Install](install.md) LBD Viewer (10 minutes), then the module for your language.
