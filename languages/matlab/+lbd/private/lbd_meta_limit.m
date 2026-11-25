function lbd_meta_limit(v, key, here, asRead)
%LBD_META_LIMIT Refuse a metadata entry over 64 KB (spec section 1.4): HDF5 keeps an attribute in
%its object's header, whose messages hold at most 64 KiB, so one entry holds at most 64 000 bytes,
%counted as the spec says: its key, numbers by their bytes, a text by its UTF-8 bytes, each text
%of a list 16 bytes more. ASREAD true: an entry read from a file (an older writer's), written
%back as it was, is not refused.
if nargin >= 4 && asRead, return; end
n = lbd_meta_bytes(v, key);
if n <= 64000, return; end
name = char(here);
if startsWith(name, "meta/"), name = name(6:end); end
error('lbd:invalid', 'metadata ''%s'' is %s KB; metadata holds at most 64 KB: store it as a value', ...
    name, kbText(n));
end

function t = kbText(n)
% bytes as KB (1000 bytes), with as many decimals as show it is over 64 KB
for digits = 0:3
    t = sprintf('%.*f', digits, n / 1000);
    if str2double(t) > 64, return; end
end
end
