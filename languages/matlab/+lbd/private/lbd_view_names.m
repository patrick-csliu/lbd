function out = lbd_view_names(what, varargin)
%LBD_VIEW_NAMES The names of a saved view (spec 1.5). A view the user sets (d.Plot = ...) has
%   only these top-level names: another name is refused, naming it, with the name it probably
%   means. A view read from a file keeps names this LBD doesn't know (a newer LBD or a program
%   wrote them) and writes them back unchanged; reading it says so.
%
%   lbd_view_names("names")                the view's top-level names (a string row)
%   lbd_view_names("hint", name)           the name NAME probably means, or "" (none is close)
%   lbd_view_names("check", v, current)    refuse V (a struct or JSON text, as set to Plot) if it
%                                          has a name a view doesn't have; a name CURRENT (the
%                                          view held now: read from the file) has with the same
%                                          value is kept, so a view read, changed and set again
%                                          keeps it
%   lbd_view_names("warning", base, text)  the words for a view read from the file BASE (its JSON
%                                          TEXT) with names this LBD doesn't know, or "" if none
%
%   The names are in view-names.json beside this file, a copy written by
%   scripts/write_view_names.py from Python's lbd.plot.view (the tests check it is up to date):
%   names, the top-level names; paths, the names inside the groups as paths (axes.title), used
%   only for the "did you mean". Python, MATLAB and Julia give the same words.
switch what
    case "names"
        [names, ~] = viewNames();
        out = names;
    case "hint"
        out = hint(string(varargin{1}));
    case "check"
        check(varargin{1}, varargin{2});
        out = [];
    case "warning"
        out = readWords(varargin{1}, varargin{2});
end
end

function [names, paths] = viewNames()
% read once per MATLAB session
persistent cache
if isempty(cache)
    data = jsondecode(fileread(fullfile(fileparts(mfilename('fullpath')), 'view-names.json')));
    cache = struct('names', string(data.names)', 'paths', string(data.paths)');
end
names = cache.names;
paths = cache.paths;
end

function [keys, values] = topLevel(v)
% The top-level keys of a view as written (not MATLAB's field names) and their values.
if ischar(v) || isstring(v)
    decoded = jsondecode(char(v));
    node = lbd_json_nodes(v);
    keys = strings(1, numel(node.Keys));
    values = cell(1, numel(node.Keys));
    for k = 1:numel(node.Keys)
        keys(k) = string(jsondecode(char(node.Keys(k))));   % the key's own text, quotes removed
        values{k} = decoded.(node.Fields(k));
    end
else
    keys = string(fieldnames(v))';
    values = cellfun(@(f) v.(f), fieldnames(v)', 'UniformOutput', false);
end
end

function check(v, current)
[names, ~] = viewNames();
[keys, values] = topLevel(v);
held = [];                                         % the view held now, by key
if ~isempty(current)
    [heldKeys, heldValues] = topLevel(current);
    if ~isempty(heldKeys), held = containers.Map(cellstr(heldKeys), heldValues); end
end
unknown = strings(1, 0);
for k = 1:numel(keys)
    if any(names == keys(k)), continue; end
    if isa(held, 'containers.Map') && isKey(held, char(keys(k))) && isequal(held(char(keys(k))), values{k})
        continue                                   % read from the file with this view: kept
    end
    unknown(end+1) = keys(k); %#ok<AGROW>
end
if ~isempty(unknown)
    error('lbd:invalid', '%s', sprintf('plot: unknown plot setting(s) %s; a view''s names are %s (see Plot settings)', ...
        namesText(unknown), strjoin(names, ', ')));
end
end

function w = readWords(base, text)
[names, ~] = viewNames();
keys = topLevel(text);
unknown = keys(~ismember(keys, names));
w = "";
if ~isempty(unknown)
    w = sprintf(['%s: the saved view has setting(s) this LBD doesn''t know: %s. They are kept in the file ' ...
        'but not used. If a program wrote them, see Plot settings for the names LBD reads; if a newer LBD ' ...
        'wrote them, update LBD.'], base, namesText(unknown));
end
end

function t = namesText(unknown)
% sorted, each with its "did you mean" where one is close: 'title' (did you mean 'axes.title'?), 'annotations'
parts = strings(1, 0);
for name = sort(unknown)
    h = hint(name);
    if h == ""
        parts(end+1) = "'" + name + "'"; %#ok<AGROW>
    else
        parts(end+1) = "'" + name + "' (did you mean '" + h + "'?)"; %#ok<AGROW>
    end
end
t = char(strjoin(parts, ', '));
end

function best = hint(name)
% The closest of the view's names and its groups' members (a member matched by its own name,
% ylabel, given as its path, axes.ylabel), with a ratio of at least 0.6 (Python's difflib); of
% equally close ones, the first. No list of known mistakes: a name close to none gets no hint.
[names, paths] = viewNames();
best = "";
bestRatio = -1;
for path = [names paths]
    last = path;
    if contains(path, "."), last = extractAfter(path, "."); end
    r = ratio(double(char(last)), double(char(name)));
    if r >= 0.6 && r > bestRatio
        best = path;
        bestRatio = r;
    end
end
end

function r = ratio(a, b)
% Python's difflib.SequenceMatcher(None, a, b, autojunk=False).ratio(): twice the matching
% characters over both lengths
total = numel(a) + numel(b);
if total == 0
    r = 1;
else
    r = 2 * matching(a, b, 1, numel(a), 1, numel(b)) / total;
end
end

function n = matching(a, b, alo, ahi, blo, bhi)
% The matching characters as difflib counts them: the longest common run (of equally long ones,
% the first in a, then the first in b), then the same on each side of it, added up.
n = 0;
if alo > ahi || blo > bhi, return; end
besti = alo; bestj = blo; bestsize = 0;
run = zeros(1, numel(b) + 1);                     % run(j+1): matches ending at (i-1, j)
for i = alo:ahi
    next = zeros(1, numel(b) + 1);
    for j = blo:bhi
        if a(i) ~= b(j), continue; end
        k = run(j) + 1;                           % run(j) is the run ending at j-1
        next(j + 1) = k;
        if k > bestsize
            besti = i - k + 1; bestj = j - k + 1; bestsize = k;
        end
    end
    run = next;
end
if bestsize == 0, return; end
n = bestsize + matching(a, b, alo, besti - 1, blo, bestj - 1) ...
    + matching(a, b, besti + bestsize, ahi, bestj + bestsize, bhi);
end
