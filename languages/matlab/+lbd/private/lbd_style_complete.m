function [name, text] = lbd_style_complete(file)
% A style file (.lbd.json) made complete, as a file stores it (spec 1.5): NAME for /plot
% style_name (the file's "name", else the file name without .lbd.json) and TEXT, the JSON for
% /plot style_base: the file's settings merged over LBD's built-in defaults, "name" left out.
%
% The defaults are builtin-style.json next to this function, a copy of Python's Style model
% written by scripts/write_builtin_style.py. Merged as in Python: objects key by key (deeply),
% lists and single values replaced. The merge works on the JSON text itself (lbd_json_nodes), so
% keys that aren't MATLAB names ("xtick.major.pad") and one-item lists are kept exactly.
% Settings are not checked here; LBD checks them when it draws the file. A style file of an older
% LBD (without "lbd_style": 4) is refused (lbd:olderStyle): older styles are not converted.
file = string(file);
if ~isscalar(file) || strlength(file) == 0
    error('lbd:invalid', 'the style file must be one file name, e.g. "thesis.lbd.json"');
end
if ~isfile(file)
    error('lbd:notFound', 'style file not found: %s', file);
end
[~, stem, ext] = fileparts(file);
fileName = stem + ext;
over = readText(file);
try
    decoded = jsondecode(over);
catch err
    error('lbd:invalid', '%s is not a valid style file (JSON): %s', fileName, err.message);
end
if ~isstruct(decoded) || ~isscalar(decoded)
    error('lbd:invalid', '%s: a style file must contain a JSON object, e.g. {"lbd_style": 4, "rcparams": {"font.size": 9}}', fileName);
end
if lbd_versions("older", decoded, "file")      % older styles are not read, never converted (spec 1.5)
    error('lbd:olderStyle', ['%s: this style was made by an older LBD (%s; this LBD reads version %d) ' ...
        'and is not read: older styles are not converted. Make it again on LBD Viewer''s Styles page'], ...
        fileName, lbd_versions("words", decoded, "file"), lbd_versions("style"));
end

name = string.empty;
if isfield(decoded, 'name') && ~isempty(decoded.name)
    if ~ischar(decoded.name)
        error('lbd:invalid', '%s: "name" must be text', fileName);
    end
    name = string(decoded.name);
end
if isempty(name) || strlength(strtrim(name)) == 0
    if endsWith(fileName, ".lbd.json")
        name = extractBefore(fileName, strlength(fileName) - strlength(".lbd.json") + 1);
    else
        name = stem;
    end
end

here = fileparts(mfilename('fullpath'));
base = readText(fullfile(here, 'builtin-style.json'));
text = merge(lbd_json_nodes(base), lbd_json_nodes(over), true);
% every quantity complete too: its settings over a quantity's defaults, as Python's lbd does
quantity = lbd_json_nodes(readText(fullfile(here, 'builtin-quantity.json')));
text = string(completeQuantities(lbd_json_nodes(text), quantity));
bytes = numel(unicode2native(char(text), 'UTF-8'));
if bytes > 60000
    error('lbd:invalid', ['%s makes a style of %d KB as text; a file holds at most 60 KB of it ' ...
        '(an HDF5 attribute''s limit): use fewer settings (e.g. fewer quantities or colours)'], ...
        fileName, floor(bytes / 1000));
end
end

function t = completeQuantities(style, quantity)
% STYLE (the merged style's nodes) as compact JSON text, each entry of its "quantities" merged
% over QUANTITY (one quantity's defaults).
parts = cell(1, numel(style.Keys));
for k = 1:numel(style.Keys)
    child = style.Children{k};
    if keyNames(style, k) == "quantities" && child.Kind == "object"
        entries = cell(1, numel(child.Keys));
        for q = 1:numel(child.Keys)
            if child.Children{q}.Kind == "object"
                entries{q} = [char(child.Keys(q)) ':' merge(quantity, child.Children{q}, false)];
            else
                entries{q} = [char(child.Keys(q)) ':' compact(child.Children{q})];
            end
        end
        parts{k} = [char(style.Keys(k)) ':{' strjoin(entries, ',') '}'];
    else
        parts{k} = [char(style.Keys(k)) ':' compact(child)];
    end
end
t = ['{' strjoin(parts, ',') '}'];
end

function t = merge(base, over, top)
% OVER merged into BASE (both objects), as compact JSON text; at the TOP, "name" is left out.
overKeys = keyNames(over);
parts = {};
for k = 1:numel(base.Keys)
    key = keyNames(base, k);
    if top && key == "name", continue; end
    j = find(overKeys == key, 1);
    if isempty(j)
        child = compact(base.Children{k});
    elseif base.Children{k}.Kind == "object" && over.Children{j}.Kind == "object"
        child = merge(base.Children{k}, over.Children{j}, false);
    else
        child = compact(over.Children{j});
    end
    parts{end+1} = [char(base.Keys(k)) ':' child]; %#ok<AGROW>
end
baseKeys = keyNames(base);
for j = 1:numel(over.Keys)
    if any(baseKeys == overKeys(j)) || (top && overKeys(j) == "name"), continue; end
    parts{end+1} = [char(over.Keys(j)) ':' compact(over.Children{j})]; %#ok<AGROW>
end
t = ['{' strjoin(parts, ',') '}'];
end

function names = keyNames(node, k)
% An object's keys as text (quotes and escapes resolved), or its K-th key.
if nargin < 2, k = 1:numel(node.Keys); end
names = strings(1, numel(k));
for i = 1:numel(k)
    names(i) = string(jsondecode(char(node.Keys(k(i)))));
end
end

function t = compact(node)
% A node's JSON text without the spaces and line breaks between its parts.
switch node.Kind
    case "object"
        parts = cell(1, numel(node.Keys));
        for k = 1:numel(node.Keys)
            parts{k} = [char(node.Keys(k)) ':' compact(node.Children{k})];
        end
        t = ['{' strjoin(parts, ',') '}'];
    case "array"
        t = ['[' strjoin(cellfun(@compact, node.Children, 'UniformOutput', false), ',') ']'];
    otherwise
        t = char(node.Text);
end
end

function text = readText(file)
fid = fopen(file, 'r', 'n', 'UTF-8');
if fid < 0
    error('lbd:notFound', 'can''t read the style file %s', file);
end
closer = onCleanup(@() fclose(fid));
text = string(fread(fid, [1 Inf], '*char'));
if startsWith(text, char(65279)), text = extractAfter(text, 1); end   % a byte order mark
end
