function out = lbd_superblock(action, path, bytes)
%LBD_SUPERBLOCK  A file stopped while being finished (spec section 7).
%   tf = lbd_superblock("finishing", path)   flagged "open for writing" outside SWMR?
%   lbd_superblock("clear", path)            clear those flags and fix the checksum (h5clear -s)
%   h = lbd_superblock("hash", bytes)        the lookup3 hash HDF5 uses for its checksums
%   tf = lbd_superblock("marked", path)      any write flag set (a finished file a program has
%                                            open to write, or stopped while it had: spec 7.1)
%   b = lbd_superblock("head", path)         the file's first 64 bytes (to put a mark back)
%   lbd_superblock("restore", path, b)       write them back (recover: reading failed after all)
%
%   A Writer finishes by opening the file outside SWMR (to rewrite the description and
%   metadata). A program stopped right then leaves the superblock (version 2 or 3) flagged
%   "open for writing" without the SWMR flag, and HDF5 refuses to open the file in any mode. The
%   data is all there: clearing the flags (what HDF5's h5clear -s does) makes it readable again.
WRITE_ACCESS = 1;
SWMR_WRITE_ACCESS = 4;
switch action
    case "hash"
        out = lookup3(uint8(path));
    case "finishing"
        out = false;
        try
            body = superblock(path);
        catch
            return
        end
        if isempty(body), return; end
        flags = double(body(12));
        out = bitand(flags, WRITE_ACCESS) ~= 0 && bitand(flags, SWMR_WRITE_ACCESS) == 0;
    case "marked"
        out = false;
        try
            body = superblock(path);
        catch
            return
        end
        if isempty(body), return; end
        out = bitand(double(body(12)), WRITE_ACCESS + SWMR_WRITE_ACCESS) ~= 0;
    case "head"
        fid = fopen(path, 'r');
        if fid < 0, error('lbd:notFound', 'no such file: %s', path); end
        out = fread(fid, 64, '*uint8')';
        fclose(fid);
    case "restore"
        fid = fopen(path, 'r+');
        if fid < 0, error('lbd:write', 'can''t open %s to put its mark back', path); end
        closer = onCleanup(@() fclose(fid));
        fwrite(fid, bytes, 'uint8');
        out = [];
    case "clear"
        body = superblock(path);
        if isempty(body)
            [~, n, e] = fileparts(path);
            error('lbd:invalid', '%s: its HDF5 header can''t be repaired here', n + e);
        end
        body(12) = 0;
        h = lookup3(body);
        fid = fopen(path, 'r+');
        if fid < 0, error('lbd:write', 'can''t open %s to repair it', path); end
        closer = onCleanup(@() fclose(fid));
        fwrite(fid, body, 'uint8');
        fwrite(fid, h, 'uint32', 0, 'ieee-le');
        out = [];
end
end

function body = superblock(path)
% The superblock at offset 0 up to its checksum, or [] (not HDF5, a version without these flags,
% a checksum that doesn't fit: left alone).
body = [];
fid = fopen(path, 'r');
if fid < 0, return; end
head = fread(fid, 64, '*uint8')';
fclose(fid);
if numel(head) < 12 || ~isequal(head(1:8), uint8([137 72 68 70 13 10 26 10])) || ~any(head(9) == [2 3])
    return
end
n = 12 + 4 * double(head(10));
if numel(head) < n + 4, return; end
stored = typecast(head(n+1:n+4), 'uint32');      % little-endian, as on every computer LBD runs on
if lookup3(head(1:n)) == stored
    body = head(1:n);
end
end

function c = lookup3(data)
% Bob Jenkins' lookup3 hash (hashlittle), as HDF5's H5_checksum_lookup3. 32-bit arithmetic done in
% uint64 and cut to 32 bits (MATLAB's uint32 saturates instead of wrapping).
M = uint64(4294967295);
n = numel(data);
a = bitand(uint64(3735928559) + uint64(n), M);            % 0xdeadbeef + length
b = a; c = a;
i = 1;
while n > 12
    a = add(a, word(data, i)); b = add(b, word(data, i + 4)); c = add(c, word(data, i + 8));
    [a, b, c] = mix(a, b, c);
    n = n - 12; i = i + 12;
end
if n == 0
    c = uint32(c);
    return
end
tail = [data(i:end) zeros(1, 12, 'uint8')];              % the missing bytes count as zero
a = add(a, word(tail, 1)); b = add(b, word(tail, 5)); c = add(c, word(tail, 9));
c = sub(bitxor(c, b), rot(b, 14));
a = sub(bitxor(a, c), rot(c, 11));
b = sub(bitxor(b, a), rot(a, 25));
c = sub(bitxor(c, b), rot(b, 16));
a = sub(bitxor(a, c), rot(c, 4));
b = sub(bitxor(b, a), rot(a, 14));
c = sub(bitxor(c, b), rot(b, 24));
c = uint32(c);
end

function [a, b, c] = mix(a, b, c)
a = sub(a, c); a = bitxor(a, rot(c, 4));  c = add(c, b);
b = sub(b, a); b = bitxor(b, rot(a, 6));  a = add(a, c);
c = sub(c, b); c = bitxor(c, rot(b, 8));  b = add(b, a);
a = sub(a, c); a = bitxor(a, rot(c, 16)); c = add(c, b);
b = sub(b, a); b = bitxor(b, rot(a, 19)); a = add(a, c);
c = sub(c, b); c = bitxor(c, rot(b, 4));  b = add(b, a);
end

function w = word(v, j)
w = uint64(v(j)) + bitshift(uint64(v(j+1)), 8) + bitshift(uint64(v(j+2)), 16) + bitshift(uint64(v(j+3)), 24);
end

function x = add(x, y)
x = bitand(x + y, uint64(4294967295));
end

function x = sub(x, y)
x = bitand(x + uint64(4294967296) - y, uint64(4294967295));
end

function r = rot(x, k)
r = bitand(bitor(bitshift(x, k), bitshift(x, k - 32)), uint64(4294967295));
end
