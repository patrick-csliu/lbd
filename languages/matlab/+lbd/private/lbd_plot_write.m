function lbd_plot_write(fid, d)
% The saved view (/plot) of D written into the file FID (which has no /plot group): spec, style
% and the complete style (style_base) as JSON losing nothing read from a file (lbd_plot_json),
% the style's name, the matplotlib version, and attributes this LBD doesn't know, as they were read.
if isempty(d.Plot) && isempty(d.Style) && isempty(d.StyleBase) && isempty(d.StyleName) && isempty(d.PlotExtras)
    return
end
gid = H5G.create(fid, 'plot', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
closer = onCleanup(@() H5G.close(gid));
if ~isempty(d.Plot), lbd_write_attr(gid, 'spec', lbd_plot_json(d.Plot, d.PlotFromFile.spec, "Plot")); end
if ~isempty(d.Style), lbd_write_attr(gid, 'style', lbd_plot_json(d.Style, d.PlotFromFile.style, "Style")); end
if ~isempty(d.StyleName), lbd_write_attr(gid, 'style_name', d.StyleName); end
if ~isempty(d.StyleBase)
    lbd_write_attr(gid, 'style_base', lbd_plot_json(d.StyleBase, d.PlotFromFile.style_base, "StyleBase"));
end
if ~isempty(d.Matplotlib) && strlength(d.Matplotlib) > 0
    lbd_write_attr(gid, 'matplotlib', d.Matplotlib);
end
for e = d.PlotExtras
    lbd_write_attr(gid, e.Name, e.Value, e.AsArray);
end
end
