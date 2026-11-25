function n = lbd_meta_bytes(v, key)
%LBD_META_BYTES  A metadata entry's size as the spec counts it (section 1.4): its key, numbers by
%their bytes (a logical as an int64), a text by its UTF-8 bytes, each text of a list 16 bytes more.
n = numel(unicode2native(char(key), 'UTF-8'));
if isdatetime(v)
    n = n + 19 * numel(v);
elseif ischar(v)
    n = n + numel(unicode2native(v(:)', 'UTF-8'));
elseif isstring(v) && isscalar(v)
    n = n + numel(unicode2native(char(v), 'UTF-8'));
elseif isstring(v) || iscellstr(v)
    s = string(v);
    for k = 1:numel(s)
        n = n + 16 + numel(unicode2native(char(s(k)), 'UTF-8'));
    end
elseif islogical(v)
    n = n + 8 * numel(v);
elseif isnumeric(v)
    w = whos('v');                    % complex numbers: both parts
    n = n + w.bytes;
end
end
