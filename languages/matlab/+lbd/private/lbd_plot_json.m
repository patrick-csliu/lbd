function s = lbd_plot_json(value, fromFile, what)
% The JSON text to write for a saved view attribute (/plot spec or style), losing nothing the file
% had. jsondecode renames keys to MATLAB names ("S21.db" -> S21_db, "xtick.major.pad" ->
% xtick_major_pad, "-20" -> x_20) and jsonencode writes a one-item list as a single value
% (["signal"] -> "signal"), so encoding d.Plot again would change the file. Instead:
%   - FROMFILE is the attribute as read: struct('Text', raw JSON text, 'Read', the decoded
%     struct), or [] when it didn't come from a file;
%   - VALUE unchanged since it was read: the raw text is written back exactly as read;
%   - VALUE changed: the raw text stays the truth for every part the user didn't change. The
%     struct is walked together with the raw text: an unchanged part is copied from the raw text;
%     an object's keys keep their written names (matched to the struct's fields by the names
%     jsondecode gave them); a list stays a list; keys the user added are written by their field
%     name, and keys the user removed are left out. Only the changed parts use jsonencode.
% Keys this LBD doesn't know are kept like any other (spec §1.5: readers preserve them).
lbd_to_json(value, what);                         % checks VALUE (errors name WHAT)
if ischar(value) || isstring(value)
    s = string(value);                            % JSON text given by the user: written as given
elseif isempty(fromFile)
    s = string(jsonencode(value));
elseif isequal(value, fromFile.Read)
    s = string(fromFile.Text);
else
    s = string(merge(value, true, fromFile.Read, lbd_json_nodes(fromFile.Text)));
end
end

function t = merge(new, hasOld, old, node)
% NEW as JSON text; OLD is what was read at this place (HASOLD false: nothing was), NODE its raw
% JSON (or [] where the file had nothing).
if isempty(node)
    t = jsonencode(new);
    return
end
if hasOld && isequal(new, old) && strcmp(class(new), class(old))
    t = node.Text;                                % unchanged: exactly as written
    return
end
if node.Kind == "object" && isstruct(new) && isscalar(new)
    parts = {};
    for f = string(fieldnames(new))'
        k = find(node.Fields == f, 1);
        if isempty(k)                             % a key the user added
            parts{end+1} = [jsonencode(char(f)) ':' jsonencode(new.(f))]; %#ok<AGROW>
            continue
        end
        had = hasOld && isstruct(old) && isscalar(old) && isfield(old, f);
        oldv = [];
        if had, oldv = old.(f); end
        parts{end+1} = [char(node.Keys(k)) ':' merge(new.(f), had, oldv, node.Children{k})]; %#ok<AGROW>
    end
    t = ['{' strjoin(parts, ',') '}'];
    return
end
if node.Kind == "array"
    [items, ok] = listItems(new, node);
    if ok
        [oldItems, oldOk] = listItems(old, node);
        oldOk = hasOld && oldOk;
        parts = cell(1, numel(items));
        for i = 1:numel(items)
            child = [];
            if i <= numel(node.Children), child = node.Children{i}; end
            had = oldOk && i <= numel(oldItems);
            oldv = [];
            if had, oldv = oldItems{i}; end
            parts{i} = merge(items{i}, had, oldv, child);
        end
        t = ['[' strjoin(parts, ',') ']'];
        return
    end
end
t = jsonencode(new);                              % a new kind of value here
end

function [items, ok] = listItems(x, node)
% The items of X where the file has a list: what jsondecode makes of a list (a cell, a struct
% array, a column of numbers, one item as a single value) back as one cell per item. A matrix
% (a list of lists of numbers) is left to jsonencode, which writes it as nested lists.
ok = true;
if iscell(x)
    items = x(:)';
elseif isstruct(x) || (isstring(x) && ~isscalar(x))
    items = num2cell(x(:)');
elseif ischar(x) || isstring(x)
    items = {x};                                  % one text where the file had a list
elseif (isnumeric(x) || islogical(x)) && isvector(x) && ...
        all(cellfun(@(c) c.Kind ~= "array", node.Children))
    items = num2cell(x(:)');
elseif (isnumeric(x) || islogical(x)) && isempty(x)
    items = {};
else
    items = {};
    ok = false;
end
end
