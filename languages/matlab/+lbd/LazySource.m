classdef (Hidden) LazySource < handle
    %LBD.LAZYSOURCE  The file a dataset opened with lbd.open reads from: held open, or opened for
    %   each read (a file being written: spec section 7 says readers don't keep it open).

    properties (SetAccess = private)
        Path string
        Mode string             % "r" or "r+"
        Overwrite logical = false   % Mode="r+" with Overwrite=true: measured points may change
        Writing logical
        Closed logical = false
        Edited = {}             % the file's "edited" note, as this session left it (lbd_edited)
    end

    properties (Access = private)
        Fid = []                % the held file, or [] (opened for each read)
        Noted logical = false   % this session's entry is in the note (its last one)
    end

    methods
        function obj = LazySource(path, mode, overwrite)
            if nargin < 3, overwrite = false; end
            obj.Path = string(path);
            obj.Mode = string(mode);
            obj.Overwrite = overwrite;
            obj.Writing = endsWith(lower(obj.Path), ".writing");
            if ~obj.Writing
                lbd_refuse_half_changed(obj.Path);
                try
                    if obj.Mode == "r+"
                        readOnly = lbd_cant_write(obj.Path, 0, []);   % said before HDF5 is asked
                        if ~isempty(readOnly), throw(readOnly); end
                        obj.Fid = H5F.open(obj.Path, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
                        lbd_crash_point("edit.opened");
                    else
                        obj.Fid = H5F.open(obj.Path, 'H5F_ACC_RDONLY', 'H5P_DEFAULT');
                    end
                catch err
                    marked = lbd_marked_error(obj.Path);     % HDF5's "open for writing" mark (spec 7.1)
                    if isempty(marked), rethrow(err); end
                    throw(marked.addCause(err));
                end
            end
        end

        function out = run(obj, fn)
            %RUN  fn(fid) with the file open; refused once closed.
            if obj.Closed
                [~, name, ext] = fileparts(obj.Path);
                error('lbd:closed', '%s is closed: open it again, or use lbd.load', name + ext);
            end
            if ~isempty(obj.Fid)
                fid = obj.Fid;
                closer = [];
            else
                fid = lbd_own_writers("get", obj.Path);
                closer = [];
                if isempty(fid)
                    fid = lbd_open_writing(obj.Path);
                    closer = onCleanup(@() H5F.close(fid));
                end
            end
            if nargout > 0
                out = fn(fid);
            else
                fn(fid);
            end
            clear closer
        end

        function check(obj, what)
            %CHECK  Refuse WHAT ("write", "save") unless opened with Mode="r+".
            [~, name, ext] = fileparts(obj.Path);
            if obj.Mode ~= "r+"
                error('lbd:readOnly', ['%s is opened read-only (Mode="r"): %s is refused. Open it with ' ...
                    'Mode="r+" to change it, or use lbd.load'], name + ext, what);
            end
            if obj.Closed
                error('lbd:closed', '%s is closed: open it again, or use lbd.load', name + ext);
            end
        end

        function startNote(obj, list)
            %STARTNOTE  The file's "edited" note as read (lbd.open).
            obj.Edited = list;
        end

        function noteEdit(obj, fid, changed)
            %NOTEEDIT  Measured points of CHANGED ("values/S21") are about to change (Overwrite=true):
            %   the session's first change adds an entry to the file's "edited" note, written before
            %   the data (crash point edit.noted); a later one adds CHANGED to that entry's list.
            if ~obj.Noted
                obj.Edited = lbd_edited("add", obj.Edited, changed);
                obj.Noted = true;
            else
                last = obj.Edited{end};
                if any(last.Changed == changed), return; end
                last.Changed(end+1) = changed;
                obj.Edited{end} = last;
            end
            lbd_edited("write", fid, obj.Edited);
            lbd_crash_point("edit.noted", fid);
        end

        function close(obj)
            if ~isempty(obj.Fid)
                H5F.close(obj.Fid);
                obj.Fid = [];
                if obj.Mode == "r+", lbd_force_to_disk(obj.Path); end   % changed in place: on the disk (spec 7.1)
            end
            obj.Closed = true;
        end

        function delete(obj)
            if ~isempty(obj.Fid)
                try, H5F.close(obj.Fid); catch, end
            end
        end
    end
end
