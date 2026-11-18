function lbd_plot_read(gid, d, base)
% The saved view (/plot) of a file into D. Plot and Style are decoded for reading; their raw JSON
% text is kept (d.PlotFromFile) so that writing loses nothing (lbd_plot_json). Attributes this
% LBD doesn't know are kept as they are (d.PlotExtras) and written back.
from = struct('spec', [], 'style', []);
for key = ["spec" "style"]
    text = lbd_attr_or(gid, key, "");
    value = lbd_from_json(text, base, key);
    if ~isempty(value)
        from.(key) = struct('Text', text, 'Read', value);
    end
    if key == "spec", d.Plot = value; else, d.Style = value; end
end
d.PlotFromFile = from;
d.StyleName = lbd_attr_or(gid, 'style_name', string.empty);
if d.StyleName == "", d.StyleName = string.empty; end
d.Matplotlib = lbd_attr_or(gid, 'matplotlib', string.empty);
if d.Matplotlib == "", d.Matplotlib = string.empty; end
extras = struct('Name', {}, 'Value', {}, 'AsArray', {});
for name = setdiff(lbd_attr_names(gid), ["spec" "style" "style_name" "matplotlib"], 'stable')
    a = H5A.open(gid, char(name));
    sp = H5A.get_space(a);
    asArray = H5S.get_simple_extent_ndims(sp) > 0;
    H5S.close(sp); H5A.close(a);
    extras(end+1) = struct('Name', name, 'Value', lbd_read_attr(gid, name), 'AsArray', asArray); %#ok<AGROW>
end
d.PlotExtras = extras;
end
