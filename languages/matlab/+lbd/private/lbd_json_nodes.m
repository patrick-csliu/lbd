function node = lbd_json_nodes(text)
% The shape of a JSON text, kept exactly as written, so a saved view can be written back without
% the changes jsondecode/jsonencode make (keys renamed to MATLAB names, one-item lists turned
% into single values). A node is a struct:
%   Kind      "object", "array" or "value" (a string, number, true, false or null)
%   Text      the node's own JSON text, exactly as in TEXT
%   Keys      for an object: each key as written, quotes included (in order)
%   Fields    for an object: the MATLAB field name jsondecode gives each key (same order)
%   Children  for an object or array: the nodes of its items (a cell, in order)
% TEXT must be valid JSON (checked by jsondecode before this is called).
text = char(text);
[node, ~] = parseValue(text, skipSpace(text, 1));
end

function [node, i] = parseValue(t, i)
start = i;
switch t(i)
    case '{'
        keys = strings(1, 0);
        children = {};
        i = skipSpace(t, i + 1);
        if t(i) ~= '}'
            while true
                keyEnd = stringEnd(t, i);
                keys(end+1) = string(t(i:keyEnd)); %#ok<AGROW>
                i = skipSpace(t, keyEnd + 1);      % at ':'
                i = skipSpace(t, i + 1);
                [children{end+1}, i] = parseValue(t, i); %#ok<AGROW>
                i = skipSpace(t, i);
                if t(i) == ',', i = skipSpace(t, i + 1); else, break; end
            end
        end
        node = makeNode("object", t(start:i), keys, children);
        i = i + 1;                                 % past '}'
        % The field names jsondecode gives these keys, so a struct field can be matched to its key.
        decoded = jsondecode(node.Text);
        names = string(fieldnames(decoded))';
        if numel(names) == numel(keys)
            node.Fields = names;
        else
            node.Fields = strings(1, numel(keys)) + missing;   % duplicate keys: no match by name
        end
    case '['
        children = {};
        i = skipSpace(t, i + 1);
        if t(i) ~= ']'
            while true
                [children{end+1}, i] = parseValue(t, i); %#ok<AGROW>
                i = skipSpace(t, i);
                if t(i) == ',', i = skipSpace(t, i + 1); else, break; end
            end
        end
        node = makeNode("array", t(start:i), strings(1, 0), children);
        i = i + 1;                                 % past ']'
    case '"'
        i = stringEnd(t, i);
        node = makeNode("value", t(start:i), strings(1, 0), {});
        i = i + 1;
    otherwise                                      % a number, true, false or null
        while i <= numel(t) && ~any(t(i) == ', ]}') && ~isspace(t(i))
            i = i + 1;
        end
        node = makeNode("value", t(start:i-1), strings(1, 0), {});
end
end

function node = makeNode(kind, text, keys, children)
node = struct('Kind', kind, 'Text', text, 'Keys', keys, 'Fields', strings(1, 0), 'Children', {children});
end

function i = stringEnd(t, i)
% The index of the closing quote of the string that starts at I.
i = i + 1;
while t(i) ~= '"'
    if t(i) == '\', i = i + 1; end
    i = i + 1;
end
end

function i = skipSpace(t, i)
while i <= numel(t) && isspace(t(i))
    i = i + 1;
end
end
