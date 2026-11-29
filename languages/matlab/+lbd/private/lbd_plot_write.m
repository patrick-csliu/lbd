function lbd_plot_write(fid, d)
% The saved view (/plot) of D written into the file FID (which has no /plot group): spec, style
% and the complete style (style_base) as JSON losing nothing read from a file (lbd_plot_json),
% the style's name, the matplotlib version, and attributes this LBD doesn't know, as they were read.
% A view or style of an older LBD read from the file (d.OlderTexts) is written back unchanged.
texts = struct('spec', "", 'style', "", 'style_base', "");
if ~isempty(d.Plot), texts.spec = lbd_plot_json(d.Plot, d.PlotFromFile.spec, "Plot"); end
if ~isempty(d.Style), texts.style = lbd_plot_json(d.Style, d.PlotFromFile.style, "Style"); end
if ~isempty(d.StyleBase)
    texts.style_base = lbd_plot_json(d.StyleBase, d.PlotFromFile.style_base, "StyleBase");
end
for key = ["spec" "style" "style_base"]
    if texts.(key) == "", texts.(key) = d.OlderTexts.(key); end
end
if texts.spec == "" && texts.style == "" && texts.style_base == "" && isempty(d.StyleName) && isempty(d.PlotExtras)
    return
end
gid = H5G.create(fid, 'plot', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
closer = onCleanup(@() H5G.close(gid));
if texts.spec ~= "", lbd_write_attr(gid, 'spec', texts.spec); end
if texts.style ~= "", lbd_write_attr(gid, 'style', texts.style); end
if ~isempty(d.StyleName), lbd_write_attr(gid, 'style_name', d.StyleName); end
if texts.style_base ~= "", lbd_write_attr(gid, 'style_base', texts.style_base); end
if ~isempty(d.Matplotlib) && strlength(d.Matplotlib) > 0
    lbd_write_attr(gid, 'matplotlib', d.Matplotlib);
end
for e = d.PlotExtras
    lbd_write_attr(gid, e.Name, e.Value, e.AsArray);
end
end
