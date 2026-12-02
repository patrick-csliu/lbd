function varargout = lbd_edited(action, varargin)
%LBD_EDITED  The file's "edited" note (root attribute, plan 31): a JSON list with one entry per
%   deliberate change of measured data, {"when": ISO-8601, "by": writer, "changed": ["values/S21"]}.
%   In MATLAB a cell row of structs with fields When, By, Changed (a string row); an entry
%   {"more": n} (n entries left out by the cap) is struct("More", n). Keys this LBD doesn't know
%   are kept as they are.
%   [list, raw] = lbd_edited("read", fid, base)   the file's list ({} without one); a note that
%       isn't such a list: {} and its text in RAW (warned, written back unchanged)
%   list = lbd_edited("add", list, changed)       a new entry now, by this LBD, capped
%   text = lbd_edited("json", list)               the attribute's text
%   lbd_edited("write", fid, list)                (re)writes the attribute on the root FID
%   The cap: an HDF5 attribute holds about 64 KB, so the first 10 and the last 40 entries are
%   kept, with {"more": n} between them (n counts every entry left out, also earlier).
switch action
    case "read"
        [varargout{1}, varargout{2}] = readNote(varargin{:});
    case "add"
        varargout{1} = addEntry(varargin{:});
    case "json"
        varargout{1} = toJson(varargin{1});
    case "write"
        fid = varargin{1};
        if any(lbd_attr_names(fid) == "edited"), H5A.delete(fid, 'edited'); end
        lbd_write_attr(fid, 'edited', toJson(varargin{2}));
end
end

function [list, raw] = readNote(fid, base)
list = {};
raw = "";
if ~any(lbd_attr_names(fid) == "edited"), return; end
text = lbd_read_attr(fid, 'edited');
try
    if ~isstring(text) || ~isscalar(text), error('lbd:badEdited', 'not a text'); end
    decoded = jsondecode(char(text));
    if isempty(decoded), return; end
    if isstruct(decoded), decoded = num2cell(decoded); end
    if ~iscell(decoded), error('lbd:badEdited', 'not a list'); end
    list = cell(1, numel(decoded));
    for k = 1:numel(decoded)
        list{k} = fromJson(decoded{k});
    end
catch
    warning('lbd:badEdited', ['%s: its "edited" note isn''t a list of edits; it is kept as it is ' ...
        '(an edit of its measured data with Overwrite=true starts a new list)'], base);
    list = {};
    raw = string(text);
end
end

function e = fromJson(s)
if ~isstruct(s) || ~isscalar(s), error('lbd:badEdited', 'not an object'); end
e = struct();
for f = string(fieldnames(s))'
    v = s.(f);
    switch f
        case "when", e.When = string(v);
        case "by", e.By = string(v);
        case "changed", e.Changed = reshape(string(v), 1, []);
        case "more", e.More = double(v);
        otherwise, e.(f) = v;
    end
end
end

function list = addEntry(list, changed)
v = lbd.version();
entry = struct('When', string(datetime('now', 'TimeZone', 'local', 'Format', "yyyy-MM-dd'T'HH:mm:ssxxx")), ...
    'By', "matlab lbd " + v.package, 'Changed', reshape(string(changed), 1, []));
list = [reshape(list, 1, []) {entry}];
isMore = cellfun(@(e) isfield(e, 'More'), list);
entries = list(~isMore);
if numel(entries) <= 50, return; end
more = sum(cellfun(@(e) e.More, list(isMore))) + numel(entries) - 50;
list = [entries(1:10) {struct('More', more)} entries(end-39:end)];
end

function text = toJson(list)
items = cell(1, numel(list));
for k = 1:numel(list)
    e = list{k};
    s = struct();
    for f = string(fieldnames(e))'
        switch f
            case "When", s.when = char(e.When);
            case "By", s.by = char(e.By);
            case "Changed", s.changed = cellstr(e.Changed);
            case "More", s.more = e.More;
            otherwise, s.(f) = e.(f);
        end
    end
    items{k} = s;
end
if isempty(items)
    text = "[]";
else
    text = string(jsonencode(items));
end
end
