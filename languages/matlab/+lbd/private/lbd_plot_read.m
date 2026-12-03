function lbd_plot_read(gid, d, base)
% The saved view (/plot) of a file into D. Plot, Style and StyleBase are decoded for reading;
% their raw JSON text is kept (d.PlotFromFile) so that writing loses nothing (lbd_plot_json).
% A view or style of an older LBD (no "lbd_view" 2 / "lbd_style" 4, spec 1.5) is not read: its
% text is kept (d.OlderTexts) and written back unchanged until a new one replaces it, and a
% warning says so (lbd:olderView, lbd:olderStyle). A view with names this LBD doesn't know is read,
% keeping them, and a warning names them (lbd:unknownView, lbd_view_names).
% Attributes this LBD doesn't know are kept as they are (d.PlotExtras) and written back.
d.StyleName = lbd_attr_or(gid, 'style_name', string.empty);
if d.StyleName == "", d.StyleName = string.empty; end
from = struct('spec', [], 'style', [], 'style_base', []);
older = struct('spec', "", 'style', "", 'style_base', "");
for key = ["spec" "style" "style_base"]
    text = lbd_attr_or(gid, key, "");
    value = lbd_from_json(text, base, key);
    if ~isempty(value) && lbd_versions("older", value, key)
        older.(key) = string(text);
        warnOlder(base, key, value, d.StyleName);
        value = [];
    end
    if key == "spec" && ~isempty(value)          % names this LBD doesn't know: kept, said
        words = lbd_view_names("warning", base, text);
        if words ~= "", warning('lbd:unknownView', '%s', words); end
    end
    if ~isempty(value)
        from.(key) = struct('Text', text, 'Read', value);
    end
    switch key
        case "spec", d.Plot = value;
        case "style", d.Style = value;
        otherwise, d.StyleBase = value;
    end
end
d.PlotFromFile = from;
d.OlderTexts = older;
d.Matplotlib = lbd_attr_or(gid, 'matplotlib', string.empty);
if d.Matplotlib == "", d.Matplotlib = string.empty; end
extras = struct('Name', {}, 'Value', {}, 'AsArray', {});
for name = setdiff(lbd_attr_names(gid), ["spec" "style" "style_base" "style_name" "matplotlib"], 'stable')
    a = H5A.open(gid, char(name));
    sp = H5A.get_space(a);
    asArray = H5S.get_simple_extent_ndims(sp) > 0;
    H5S.close(sp); H5A.close(a);
    extras(end+1) = struct('Name', name, 'Value', lbd_read_attr(gid, name), 'AsArray', asArray); %#ok<AGROW>
end
d.PlotExtras = extras;
end

function warnOlder(base, key, value, styleName)
% The words for a /plot attribute of an older LBD, which is not read (spec 1.5).
if key == "spec"
    warning('lbd:olderView', '%s', sprintf(['%s: its saved view was made by an older LBD (%s; this LBD ' ...
        'reads version %d) and is not read: d.Plot is empty, and LBD draws the file as one without a ' ...
        'saved view. The older view stays in the file until a new one replaces it (d.Plot = ..., or ' ...
        'Save view in LBD Viewer)'], base, lbd_versions("words", value, key), lbd_versions("view")));
    return
end
made = sprintf('(%s; this LBD reads version %d)', lbd_versions("words", value, key), lbd_versions("style"));
if key == "style"
    warning('lbd:olderStyle', '%s', sprintf(['%s: its own style changes (/plot style) were made by an ' ...
        'older LBD %s and are not read: d.Style is empty; older styles are not converted. They stay in ' ...
        'the file until d.Style is set'], base, made));
    return
end
if isempty(styleName)
    drawn = "the default style";
else
    drawn = sprintf('the style named by StyleName ("%s") if there is one, else the default style', styleName);
end
warning('lbd:olderStyle', '%s', sprintf(['%s: its complete style (/plot style_base) was made by an older ' ...
    'LBD %s and is not read: d.StyleBase is empty, and LBD draws the file with %s. It stays in the file ' ...
    'until setStyle replaces it'], base, made, drawn));
end
