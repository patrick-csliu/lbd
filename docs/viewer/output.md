# Messages and the Output panel

LBD says what happened in words, where you are looking, and keeps every message in its log, which
the Output panel shows. This page says where messages show on a plot, what their cause means, and
how to use the Output panel.

## Messages on a plot

In [Explore](explore.md) and [Figure](plotting.md):

| A problem… | Shows | Goes |
|---|---|---|
| that leaves nothing to draw | in the plot area itself, where the picture would be: what happened and what to do | when its cause is gone (another value chosen, the file fixed) |
| that leaves the plot drawn (a note, a warning) | in a box floating at the top right of the panel, over the plot: it takes none of the plot's room | with its **×**, or by itself after about 8 seconds (longer for a long text) |

- The countdown waits while the pointer is on the box or a button in it has the keyboard focus,
  and goes on when they leave. A thin line at the box's bottom shows the time left.
- A message that asks you to do something doesn't count down: for example *This change can't be
  drawn … Undo it* on the Figure page stays until you undo the change or close it.
- In Explore with several panels, each panel has its own box; several notes of one panel are in
  one box.
- A closed box doesn't come back to the plot. Its messages are in the Output panel, and the status
  bar's **Output** counts new warnings and errors, so a missed one is still seen.

## Whose problem: the cause

Every error and warning carries its cause, written in the log with it:

| Cause | For example |
|---|---|
| *your action* | a setting out of range; a plot type that doesn't fit the data |
| *your file* | the file breaks a rule of the file format; it was cut short; a newer LBD made it |
| *the computer* | the disk is full; the file is open in another program; a folder is missing; little free memory |
| *a bug in LBD* | anything LBD didn't expect: please report it |
| *a plugin* | a plugin failed or broke a rule (its line names the plugin); see [A plugin's view](#a-plugins-view) |

LBD's own lines (started, settings read, folders opened) say *LBD* where the cause stands: they
are about LBD itself, not a problem anyone caused.

A message about your file ends with the rule of the [file format](../format.md) it
breaks, e.g. *its id 'hello' is not a UUID; reading it without one (the file format's rule: §1.1)*,
so it can be checked.

### Think the file is fine? Report it

If LBD refuses or warns about a file you think is fine, the message offers **Think the file is
fine? Report it**. It shows a text for a bug report: the message, the file's structure (the names,
shapes, types and units of its axes and values) and LBD's version. Never its data, its metadata
values or its title. Nothing is sent: **Copy** puts the text on the clipboard, for your report.

## The Output panel

≣ **Output** at the left end of the status bar, at the bottom of every page, opens it (also
☰ → **Output**); while the panel is open, a click on **Output** closes it. The status bar counts
only warnings (⚠) and errors (⊗): those not yet shown in the panel. It is red when an error is new.

Next to it, **Jobs** appears while long work runs in the background (such as Explore's Save as CSV),
with the number running. It opens the list of jobs: each one's progress, what it does now and
**Stop**. A job that ended stays listed for two minutes, saying whether it was done, stopped or
failed (with the reason).

The panel lies over the lower part of the page, above the status bar (over the Inspector placed at
the bottom too), without moving the page. Drag its top edge to change its height (it is
remembered); maximize it or close it with the buttons at the right of its bar.

Its bar, from the left:

- The view: *Your files and actions* (your action, your file, the computer), *LBD* (LBD's own
  lines: started, settings read, folders opened; and bugs), one view per plugin (below), or *All*
  (everything, in time order).
- The filter box: shows the lines with the text; `!text` leaves the lines with it out; several,
  separated by commas.
- **Levels** ▾: which levels show: Trace, Debug, Info, Warning, Error (Info and up at first); the
  button says how many are hidden. LBD writes from Info up.
- **Clear** (⌫): hides the lines so far, to watch only new ones; the log keeps them, and **Show
  them again** brings them back.
- **Follow new lines** (⤓): stays at the end as new lines come. Scrolling up stops it; scrolling
  to the end starts it again.
- Copy the shown lines (⧉), open the log's folder (📂), and **Report** (✉): a text with the shown
  lines and LBD's version, shown before you copy it. File paths are in it: take out what you
  don't want to share.

A line shows its time, level (errors red, warnings amber), cause and message; a traceback is
folded under its line (**details**).

### Opening it, and what counts as seen

While the panel is open, LBD never changes your choices (view, levels, search, one call): new
lines appear in the list when your choices show them. When you don't follow new lines, a small
**↓ N new** button at the bottom says how many came below; a click scrolls there and follows.

Opening the closed panel:

- **With new warnings or errors** (those the status bar counts), it shows them all. It keeps your
  view if it holds them all, else takes the view that does (*All* when they are in several);
  turns on Warning and Error under **Levels** ▾ (other levels stay as you chose); and empties the
  search box or leaves one call only when that hides one of them. Lines hidden by **Clear**
  before them stay hidden. It scrolls to the first of them and marks them for a few seconds
  (a thin bar at their left).
- **With nothing new**, it opens as you left it: the same view, levels, search and place (at the
  end if it was following new lines).

A warning or error counts as seen, and leaves the status bar's count, only once the open panel
showed it. One that your view, levels or search hide stays counted, so the next opening shows it.

### A plugin's view

Each plugin with a log has a view of its own, named as the plugin: its own log, which LBD writes
(what each call was asked, how long it took and how it ended, what the plugin wrote and printed;
when it was added, turned on or off). A line there shows the plugin and its version, who wrote it
(`[plugin]`: the plugin; `[LBD]`: LBD about it) and its call, `[call 17]`: a click on the call
shows only that call's lines, and **Show every call** shows all again. After a plugin's failure,
**Show in Output** opens its view on that call.

On a plugin's view, **Levels** ▾ also has **Write Debug**: the plugin's Debug and Trace lines are
written into its log from then on (for the plugin's author, when looking for a problem; kept in
your settings). The folder button opens the plugin's log folder. A plugin's log is
`plugin.log` in its own folder of LBD's data, removed with the plugin; at most 1 MB plus one older
file. More for plugin authors: [The log, and debugging](../developers/plugins/log-and-debugging.md).

The log is the file `viewer.log` in LBD's data folder ([Where things are
stored](settings.md#where-things-are-stored)): plain text, one line per message, readable in any
editor. It holds at most 1 MB plus one older file, and never the contents of data files.
