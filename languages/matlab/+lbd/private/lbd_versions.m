function out = lbd_versions(what, value, key)
%LBD_VERSIONS The versions of the saved view and the style (spec 1.5): a view carries
%   "lbd_view": 2, a style (/plot style, style_base and style files) "lbd_style": 4. One without
%   its version (or with a lower one) was made by an older LBD: it is not read and never converted.
%
%   lbd_versions("view")                 2, the view version this LBD writes
%   lbd_versions("style")                4, the style version this LBD writes
%   lbd_versions("older", s, key)        whether S (a decoded /plot KEY: "spec", "style" or
%                                        "style_base"; or "file" for a style file) is older
%   lbd_versions("words", s, key)        its version in words: "no view version", "style version 3"
%   lbd_versions("stamp", v, name)       V (a struct or JSON text) set by the user as the property
%                                        NAME ("Plot", "Style", "StyleBase"), with this LBD's
%                                        version first when it gives none. A Plot that gives an
%                                        older view version is refused (older views are not
%                                        written); a style keeps the version it gives (as Python's).
VIEW = 2;
STYLE = 4;
switch what
    case "view"
        out = VIEW;
    case "style"
        out = STYLE;
    case "older"
        [field, version] = fieldFor(key == "spec");
        out = ~(isfield(value, field) && isWhole(value.(field)) && value.(field) >= version);
    case "words"
        [field, ~] = fieldFor(key == "spec");
        kind = extractAfter(string(field), "lbd_");      % "view" or "style"
        if isfield(value, field)
            out = sprintf('%s version %s', kind, jsonencode(value.(field)));
        else
            out = sprintf('no %s version', kind);
        end
    case "stamp"
        out = stamp(value, key == "Plot", VIEW, STYLE);
end
end

function [field, version] = fieldFor(isView)
if isView
    field = 'lbd_view'; version = 2;
else
    field = 'lbd_style'; version = 4;
end
end

function ok = isWhole(x)
ok = isnumeric(x) && isscalar(x) && isreal(x) && isfinite(x) && x == round(x);
end

function v = stamp(v, isView, VIEW, STYLE)
if isView
    field = 'lbd_view'; version = VIEW; name = "Plot";
else
    field = 'lbd_style'; version = STYLE; name = "Style";
end
if ischar(v) || isstring(v)
    decoded = jsondecode(char(v));               % checked as JSON already (lbd_to_json)
else
    decoded = v;
end
if isfield(decoded, field)
    given = decoded.(field);
    if isView && ~isWhole(given)
        error('lbd:invalid', '%s: lbd_view is the view''s version, a whole number (%d), not %s', ...
            name, VIEW, jsonencode(given));
    end
    if isView && given < VIEW
        error('lbd:invalid', ['%s: lbd_view %d is a view of an older LBD, which this LBD doesn''t write; ' ...
            'leave lbd_view out (it is set to %d) and give the settings of LBD''s plot settings page'], ...
            name, given, VIEW);
    end
    return
end
if ischar(v) || isstring(v)                      % JSON text: the version put in front, the rest as given
    text = char(v);
    k = find(text == '{', 1);
    rest = strtrim(text(k+1:end));
    sep = ',';
    if startsWith(rest, '}'), sep = ''; end
    v = string([text(1:k) '"' field '":' sprintf('%d', version) sep text(k+1:end)]);
    return
end
s = struct(field, version);
for f = fieldnames(v)'
    s.(f{1}) = v.(f{1});
end
v = s;
end
