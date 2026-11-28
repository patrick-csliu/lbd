# matplotlib's settings

Every matplotlib setting (*rcParam*) a style's `rcparams` may set, by group, and below them the
ones it can't, each with why ([Style settings](settings.md#matplotlibs-settings-rcparams) says
how they are checked). This is the list the Styles page's form and **All style settings…** are
made from: their help is matplotlib's own, from its `matplotlibrc` template, and LBD's words where
that has none (a matplotlib installed without that template is said once, and the forms then
show LBD's words only). Search the page (Ctrl+F) for a setting's name.

Values are written as JSON, in matplotlib's units: the figure size in inches, widths and font
sizes in points, colours as names or `#RRGGBB`.

{{ rcparams_table() }}
