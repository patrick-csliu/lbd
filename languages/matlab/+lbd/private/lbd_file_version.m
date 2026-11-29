function out = lbd_file_version(path, before)
%LBD_FILE_VERSION  A file's version, as a save back to it compares it (spec section 7.1).
%   v = lbd_file_version(path)           struct(Size, Time, Hash): its size in bytes, its
%                                        modification time (ms) and a CRC-32 of its content
%   changed = lbd_file_version(path, v)  whether it changed since V: its size differs, or its
%                                        time differs and so does its content (a program that
%                                        only touched its time didn't change it)
f = java.io.File(char(path));
if nargin < 2
    out = struct('Size', f.length(), 'Time', f.lastModified(), 'Hash', checksum(path));
    return
end
if f.length() ~= before.Size
    out = true;
elseif f.lastModified() == before.Time
    out = false;
else
    try
        out = checksum(path) ~= before.Hash;
    catch
        out = true;                 % can't be read now: when in doubt, both kept
    end
end
end

function h = checksum(path)
% CRC-32 of the whole file, read in pieces by Java (nothing is copied into MATLAB).
raf = java.io.RandomAccessFile(char(path), 'r');
closer = onCleanup(@() raf.close());
ch = raf.getChannel();
buf = java.nio.ByteBuffer.allocateDirect(4 * 1024^2);
crc = java.util.zip.CRC32();
while ch.read(buf) > 0
    buf.flip();
    crc.update(buf);
    buf.clear();
end
h = crc.getValue();
end
