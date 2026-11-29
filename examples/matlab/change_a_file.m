% Uses: lbd.open, save, lbd.setLabels, lbd.labels, lbd.info
d = lbd.Dataset("Signal over frequency");             % a file measured earlier
d.addAxis("freq", linspace(1e6, 2e6, 101), Unit="Hz");
d.addValue("signal", linspace(0, 1, 101), "freq", Unit="V");
d.save("measured.lbd");

d = lbd.open("measured.lbd", Mode="r+");              % "r+": change it in place
d.Meta.checked_by = "B";                              % metadata ...
d.Plot = struct("kind", "curve", "values", {{"signal"}}, "axes", struct("title", "Checked"));   % ... and a saved view
d.save();                                             % writes those; the data is not rewritten
d.close();

lbd.setLabels("measured.lbd", Star=true, Tags="checked");   % labels, as the Library shows them

header = lbd.info("measured.lbd");
fprintf("meta: checked_by = %s\n", header.Meta.checked_by);
fprintf("saved view: %s %s\n", header.Plot.kind, strjoin(string(header.Plot.values)));
L = lbd.labels("measured.lbd");
fprintf("labels: star %d tags %s\n", L.Star, strjoin(L.Tags));
