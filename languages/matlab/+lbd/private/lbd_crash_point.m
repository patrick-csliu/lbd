function lbd_crash_point(name, varargin)
%LBD_CRASH_POINT  For the tests (plan 24): end this MATLAB at the step NAME, as a kill does.
%   With the environment variable LBD_CRASH_AT=<name> the process ends at once when it reaches
%   that step; otherwise nothing happens. The names are the same in every language
%   (tests/crosslang/README.md, "File safety"). VARARGIN: open HDF5 files (ids) to flush first,
%   so the step's changes are in the file as a kill right after them would leave them.
%   The process is killed, not exited: an exit lets HDF5 close its files cleanly, which clears
%   the "open for writing" mark a kill leaves. (So the exit code is the system's for a kill,
%   not 3: Windows -1, elsewhere a SIGKILL.)
%   LBD_WAIT_AT=<name> makes it wait at that step instead, while another program acts: it makes the
%   file "waiting" in the folder LBD_WAIT_DIR and goes on when there is a file "go" in it.
if strcmp(getenv('LBD_WAIT_AT'), name)
    fclose(fopen(fullfile(getenv('LBD_WAIT_DIR'), 'waiting'), 'w'));
    started = tic;
    while ~isfile(fullfile(getenv('LBD_WAIT_DIR'), 'go')) && toc(started) < 300, pause(0.02); end
end
if ~strcmp(getenv('LBD_CRASH_AT'), name), return; end
for k = 1:numel(varargin)
    H5F.flush(varargin{k}, 'H5F_SCOPE_GLOBAL');
end
if ispc
    System.Diagnostics.Process.GetCurrentProcess().Kill();
else
    system(sprintf('kill -9 %d', feature('getpid')));
end
pause(60);                          % the kill arrives in a moment
end
