function lbd_write_meta(gid, s, where, info)
% Write a struct as attributes of group GID; nested structs become sub-groups.
% INFO (optional, from lbd_read_meta): for the fields read from a file, the key each was read
% from and how it was stored. Such a field is written back under its own key (also one that
% isn't a MATLAB name), and with the same shape while its class and size are unchanged (a list of
% one item stays a list, a 1-by-3 matrix stays a matrix). Two fields that would be written
% under one key are refused, naming both. An entry over 64 KB is refused (spec 1.4), except one
% read from the file (an older writer's) and unchanged: written back as it was.
if nargin < 4 || ~isstruct(info), info = struct(); end
fields = fieldnames(s);
keys = strings(1, numel(fields));
for k = 1:numel(fields)
    keys(k) = string(fields{k});
    if isfield(info, fields{k}), keys(k) = string(info.(fields{k}).Key); end
end
for k = 1:numel(fields)
    same = find(keys == keys(k));
    if numel(same) > 1
        error('lbd:metaCollision', ['%s: the fields "%s" and "%s" would both be saved as the key "%s"; ' ...
            'rename or remove one of them'], where, fields{same(1)}, fields{same(2)}, keys(k));
    end
end
for k = 1:numel(fields)
    field = fields{k};
    key = char(keys(k));
    v = s.(field);
    here = where + "/" + key;
    entry = [];
    if isfield(info, field), entry = info.(field); end
    if isstruct(v)
        if ~isscalar(v)
            error('lbd:invalid', '%s: struct arrays can''t be stored in meta', here);
        end
        subInfo = struct();
        if ~isempty(entry) && isstruct(entry.Sub), subInfo = entry.Sub; end
        sub = lbd_meta_group(gid, key, v, subInfo);   % the name in UTF-8, as every LBD writes it
        lbd_write_meta(sub, v, here, subInfo);
        H5G.close(sub);
        continue
    end
    nd = [];                                 % how it was stored, while it has the same class and size
    if ~isempty(entry) && ~isempty(entry.Nd) && strcmp(class(v), class(entry.Value)) && isequal(size(v), size(entry.Value))
        nd = entry.Nd;
    end
    lbd_meta_limit(v, key, here, lbd_meta_as_read(v, entry));
    if isdatetime(v)
        lbd_write_attr(gid, key, string(v, "yyyy-MM-dd'T'HH:mm:ss"));
    elseif ischar(v) || isstring(v) || iscellstr(v)
        if ~ischar(v) && ~isvector(string(v))
            error('lbd:invalid', '%s: string arrays in meta must be 1-D', here);
        end
        if isstring(v) && any(ismissing(v))
            error('lbd:invalid', '%s: missing strings can''t be stored', here);
        end
        lbd_write_attr(gid, key, v, false, nd);
    elseif isnumeric(v) || islogical(v)
        if isempty(v)
            error('lbd:invalid', '%s: empty values can''t be stored; remove the field instead', here);
        end
        lbd_write_attr(gid, key, v, false, nd);
    else
        error('lbd:invalid', '%s: can''t store value of class %s in meta', here, class(v));
    end
end
end
