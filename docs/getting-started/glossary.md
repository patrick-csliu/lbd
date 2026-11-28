---
search:
  boost: 1.2        # a word's meaning is found here, below the page that explains its task
---

# Glossary

The words these docs use, one line each, A–Z, with the page that explains it. Words in **bold**
elsewhere in the docs are names the viewer shows.

## Annotation

A line, band, text, arrow or shape drawn on a figure: a matplotlib call, saved with the view. [Plot settings](../styles/plot-settings.md#calls)

## Automatic view

How a file is plotted when nothing is saved in it: chosen from its axes and values. [Figure](../viewer/plotting.md#the-view-line)

## Axis

What was swept, such as a voltage or a frequency: its points, unit and label. [Concepts](concepts.md)

## Axis group

Axes swept together, for a variable sweep whose inner axis changes with the outer one. [Concepts](concepts.md)

## Category

A value whose numbers stand for names (0 is `A`, 1 is `B`); plots and tables show the names. [Concepts](concepts.md)

## Copies, copies that differ

Files that hold the same measurement (the same id), with the same or different labels and views. [Copies and missing files](../viewer/copies.md)

## Cursor

A mark in Explore that snaps to a stored point and reads its values. [Reading values](../viewer/reading-values.md)

## Cut

The curve through a map along a cursor's row or column. [Reading values](../viewer/reading-values.md)

## Data point

One measured result at each place of a sweep: one number, or a vector or matrix. [Concepts](concepts.md)

## Dataset

What one file holds: title, axes, values, metadata, and optionally a saved view and labels. [Concepts](concepts.md)

## Element

A name for a position of an axis or a data point (devices `D1`, `D2`; a vector's `x`, `y`, `z`). [Concepts](concepts.md)

## Equation

A formula in Explore (`x =`, `y =`, `z =`) applied after the operations. [Operations and equations](../viewer/operations.md)

## Explore

The viewer's page for looking into a file: plots, cursors, cuts, operations, panels. [Explore](../viewer/explore.md)

## Explore state

What Explore remembers about a file (panels, zoom, cursors), kept in LBD's database, never in the file. [Explore](../viewer/explore.md)

## Figure

The viewer's page for figures in a shared style, to save and export. [Figure](../viewer/plotting.md)

## File (`.lbd`)

One measurement: plain HDF5 with axes, values, metadata, and optionally labels and a saved view. [Concepts](concepts.md)

## File being written (`.lbd.writing`)

A file still being measured; the Library and Explore show it as **Measuring**. Also called a live file. [Writing while measuring](writing-while-measuring.md)

## File contents

The Figure page's list of a file's values, axes and metadata. [Figure](../viewer/plotting.md)

## Files sidebar

The list of files beside Explore and Figure. [The Files sidebar](../viewer/files-sidebar.md)

## Fixed parameter

An axis with one point: a setting that wasn't swept, shown but not plotted. [Concepts](concepts.md)

## Fixed scale per quantity

Limits, colour map and unit a style gives one quantity in every figure. [Fixed scales and unit prefixes](../styles/scales-and-units.md)

## Follow the data

An Explore panel that shows all of the data after each change, instead of keeping its zoom. [Explore](../viewer/explore.md)

## Format version

The version of the file format a file needs; each module reads older ones. [File format](../format.md)

## Grid

Axes swept independently, every combination measured: the usual sweep. [Concepts](concepts.md)

## Heartbeat (`.lbd.live`)

A small file beside a file being written that tells other computers the measurement is running. [Writing while measuring](writing-while-measuring.md)

## Id

A file's identity: one per measurement, kept by every copy. [Concepts](concepts.md)

## Label

A star, project, users, tags or comment on a file, also written into the file. [Labels](../viewer/labels.md)

## Label file (`.lbd-library.json`)

The file in each folder that keeps the labels of its data files. [Labels](../viewer/labels.md)

## Language module

The small library that lets your programs in one language write and read `.lbd` files. [Language modules](language-modules.md)

## Library

The viewer's page that lists every data file under your folders. [Library](../viewer/library.md)

## Look

The style a figure is drawn with, shown on the Figure page's View line. [Figure](../viewer/plotting.md#the-view-line)

## Metadata

Anything else worth keeping with a measurement, such as a temperature or an instrument setting. [Concepts](concepts.md)

## Operation

A step applied to the data in Explore, such as subtract the mean or a derivative; the file isn't changed. [Operations and equations](../viewer/operations.md)

## Page

One browser tab of the viewer, numbered; a file is open in one page at a time. [Tabs and browser tabs](../viewer/tabs.md)

## Panel

One plot inside an Explore tab; several panels show side by side. [Explore](../viewer/explore.md)

## Plot settings

What to plot and how: LBD's data choices (plot type, values, axes) and matplotlib's settings for this one plot (limits, labels, a curve's look, calls). [Plot settings](../styles/plot-settings.md)

## Plot type

Curves, Heat map, Scatter, Histogram, Matrix, Bars or 3D bars. [Plot types](../viewer/plot-types.md)

## Preset

A named style on your computer, shared by LBD Viewer and Python. [How styles work](../styles/index.md)

## Preview

The small picture of a file's data in the Library. [Previews](../viewer/previews.md)

## Print size

The screen calibrated so that 100 % shows a figure at its printed size. [Settings](../viewer/settings.md#print-size-calibrate-the-screen)

## Recover

Turning a file whose writing stopped into a finished file, keeping what was measured. [Writing while measuring](writing-while-measuring.md)

## Repair

Putting right a finished file that HDF5 still marks as open. [Writing while measuring](writing-while-measuring.md)

## Saved view

Plot settings and the complete style stored inside a file, so it opens the same everywhere. [Saving views and exporting](../viewer/saving-and-exporting.md)

## Single number

A value with no axes, such as a fitted result; shown, not plotted. [Concepts](concepts.md)

## Style

Every visual setting of a figure: size, fonts, lines, colours, scales, mostly matplotlib's own settings (rcParams). [How styles work](../styles/index.md)

## Style file (`.lbd.json`)

A style as a file, to keep with a paper's data or send to someone. [Style files and export](../styles/files-and-export.md)

## Styles

The viewer's page for editing presets. [Styles](../viewer/styles-page.md)

## Tab

One open file inside a page (Explore or Figure). [Tabs and browser tabs](../viewer/tabs.md)

## Unit, unit prefix

A value's or axis's unit as stored (Hz); the prefix is added when drawn (GHz). [Fixed scales and unit prefixes](../styles/scales-and-units.md)

## Value

What was measured on the axes, such as a signal at every voltage and frequency. [Concepts](concepts.md)

## View

What the Figure page shows: saved in the file, automatic, or taken from Explore. [Figure](../viewer/plotting.md#the-view-line)

## Writer

The call that writes a file point by point while measuring. [Writing while measuring](writing-while-measuring.md)
