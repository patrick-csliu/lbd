function out = lbd_force_to_disk(path, what)
%LBD_FORCE_TO_DISK  Make a file durable before it replaces another, or after it was changed in
%   place (spec section 7.1): a power cut afterwards leaves the old file or the new one, whole.
%   lbd_force_to_disk(path)            the file's data and size are forced to the disk
%   lbd_force_to_disk(path, "folder")  the folder of PATH, after a rename into it (macOS and
%                                      Linux; on Windows a rename is durable with the file)
%   forced = lbd_force_to_disk("log")  what was forced since the last call (at most the last
%                                      100), oldest first, for the tests: "file: <path>",
%                                      "folder: <path>"
%   Java's FileChannel.force: fsync, FlushFileBuffers on Windows. The folder is forced where the
%   system allows it; a folder that can't be opened (some network file systems) is left as it is.
persistent forced
if isempty(forced), forced = strings(1, 0); end
forced = forced(max(1, end - 99):end);       % the last 100 only: a long session keeps no more
if nargin == 1 && isequal(path, "log")
    out = forced;
    forced = strings(1, 0);
    return
end
if nargin < 2, what = "file"; end
if what == "folder"
    if ispc, return; end
    folder = fileparts(char(path));
    if isempty(folder), folder = pwd; end
    try
        opts = javaArray('java.nio.file.OpenOption', 1);
        opts(1) = java.nio.file.StandardOpenOption.READ;
        ch = java.nio.channels.FileChannel.open(java.io.File(folder).toPath(), opts);
        closer = onCleanup(@() ch.close());
        ch.force(true);
        forced(end+1) = "folder: " + string(folder);
    catch
    end
    return
end
if ~isfile(path)                 % 'rw' would make an empty file
    error('lbd:notFound', 'no such file: %s', path);
end
raf = java.io.RandomAccessFile(char(path), 'rw');
closer = onCleanup(@() raf.close());
raf.getChannel().force(true);
forced(end+1) = "file: " + string(path);
end
