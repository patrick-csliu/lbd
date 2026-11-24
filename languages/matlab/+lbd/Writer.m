classdef Writer < handle
    %LBD.WRITER  Write a file while measuring: readers see the data as it comes, and a crash
    %   loses at most the last moments.
    %
    %   w = lbd.Writer("sweep.lbd", Title="Resonator power sweep");
    %   w.addAxis("power", p, Unit="dBm");
    %   w.addAxis("freq", f, Unit="Hz");
    %   w.addValue("S21", [], ["power" "freq"], Dtype="complex128");
    %   for i = 1:numel(p)
    %       w.write(power=i, S21=vna_trace(p(i)));
    %   end
    %   w.close();
    %
    %   Build it like an lbd.Dataset (addAxis, addValue without data, Meta), then write each
    %   point, trace or map as it is measured (see lbd.Dataset/write). It writes
    %   "sweep.lbd.writing"; close makes it "sweep.lbd". On an error, w.abort() (or clearing
    %   w) leaves the .writing file with what was measured ("stopped before finishing";
    %   lbd.recover makes it an .lbd file):
    %
    %   try
    %       ... measure, w.write(...) ...
    %       w.close();
    %   catch err
    %       w.abort();
    %       rethrow(err);
    %   end
    %
    %   Mode, as for fopen: "x" (the default) refuses a name that exists ("sweep.lbd", or a
    %   "sweep.lbd.writing" left by an earlier measurement); "w" replaces them: a stopped
    %   .writing file with its heartbeat "sweep.lbd.live" is removed when the new file is
    %   created, the finished file is replaced only when the new one is finished (until then it
    %   stays as it was). Even with "w", a file that may be measured now is refused: its
    %   writer holds it on this computer, or its heartbeat names another computer (or none).
    %
    %   w = lbd.Writer("sweep.lbd", "Mode", "w");     % or Mode="w"
    %
    %   Saving a whole dataset at the end with Dataset.save stays the simple way when nobody
    %   needs to look while it is measured. Needs HDF5 1.10 or newer in MATLAB.

    properties (Dependent)
        Title
        Description
        Meta
        Plot
        Style
        StyleName
        StyleBase                      % the complete style, as lbd.Dataset's StyleBase (setStyle)
        Labels                         % the file's labels, as lbd.Dataset's Labels
    end

    properties (SetAccess = private)
        Path string                    % the finished file
        WritingPath string             % the file while written: Path + ".writing"
        FlushEvery (1,1) double = 0.5  % seconds between writes to the file
        ForceEvery (1,1) double = 2    % seconds between forcing the data to the disk
        State (1,1) string = "new"     % new, writing, finished, stopped
        Mode (1,1) string = "x"        % "x": refuse an existing file; "w": replace it (not one being measured)
    end

    properties (Access = private)
        D                              % lbd.Dataset: the description and the checks
        Fid = []
        Raf = []                       % java.io.RandomAccessFile holding the guard
        GuardLock = []
        Pending = {}
        LastFlush = []
        LastForce = []
        FlushTimer = []
        Beat = []                      % the heartbeat file name.lbd.live (lbd_live_beat)
        BeatTimer = []                 % rewrites it on time, also between writes
        Failure = []                   % MException from a background flush
    end

    properties (Constant, Hidden)
        GuardOffset = 2^40             % the guard's byte: beyond any data (spec section 7)
        FinishWait = 10                % seconds the finish waits for a program holding the file
    end

    methods
        function obj = Writer(path, opts)
            arguments
                path (1,1) string
                opts.Title (1,1) string = ""
                opts.Description (1,1) string = ""
                opts.Created = string.empty
                opts.FlushEvery (1,1) double {mustBePositive} = 0.5
                opts.ForceEvery (1,1) double {mustBePositive} = 2
                opts.Mode (1,1) string = "x"
            end
            [~, ~, ext] = fileparts(path);
            if lower(ext) ~= ".lbd"
                error('lbd:invalid', '%s: lbd.Writer writes .lbd files; give a name ending in .lbd', path);
            end
            if ~any(opts.Mode == ["x" "w"])
                error('lbd:invalid', 'Mode must be "x" (refuse a file that exists, the default) or "w" (replace it), not "%s"', opts.Mode);
            end
            obj.Path = path;
            obj.WritingPath = path + ".writing";
            obj.Mode = opts.Mode;
            obj.checkFree(opts.Mode);
            if lbd_on_network_share(path)
                folder = fileparts(path);
                if strlength(folder) == 0, folder = string(pwd); end
                warning('lbd:networkShare', '%s', folder + " is on a network share: measuring there is not tested and " + ...
                    "a dropped connection can damage the file; measure into a local folder and copy it afterwards.");
            end
            obj.D = lbd.Dataset(opts.Title, opts.Description, Created=opts.Created);
            obj.D.LiveWriting = true;
            obj.FlushEvery = opts.FlushEvery;
            obj.ForceEvery = opts.ForceEvery;
        end

        function v = get.Title(obj), v = obj.D.Title; end
        function set.Title(obj, v), obj.D.Title = v; end
        function v = get.Description(obj), v = obj.D.Description; end
        function set.Description(obj, v), obj.D.Description = v; end
        function v = get.Meta(obj), v = obj.D.Meta; end
        function set.Meta(obj, v), obj.D.Meta = v; end
        function v = get.Plot(obj), v = obj.D.Plot; end
        function set.Plot(obj, v), obj.D.Plot = v; end
        function v = get.Style(obj), v = obj.D.Style; end
        function set.Style(obj, v), obj.D.Style = v; end
        function v = get.StyleName(obj), v = obj.D.StyleName; end
        function set.StyleName(obj, v), obj.D.StyleName = v; end
        function v = get.StyleBase(obj), v = obj.D.StyleBase; end
        function set.StyleBase(obj, v), obj.D.StyleBase = v; end
        function setStyle(obj, file)
            %SETSTYLE  As lbd.Dataset/setStyle: the style of a style file, saved whole with the
            %   data (written when the file is finished). w.setStyle("thesis.lbd.json")
            obj.D.setStyle(file);
        end
        function v = get.Labels(obj), v = obj.D.Labels; end
        function set.Labels(obj, v), obj.D.Labels = v; end
        function addTags(obj, tags)
            %ADDTAGS  Add tags to the file's labels: set before the first write, they are in the
            %   file from the start; set later, they are written when it finishes.
            obj.D.addTags(tags);
        end

        function a = axes(obj), a = obj.D.Axes; end
        function g = groups(obj), g = obj.D.Groups; end

        function group = addGroup(obj, name)
            %ADDGROUP  As lbd.Dataset/addGroup; before the first write. Its points are written
            %   into the file as write adds them.
            obj.beforeStart("addGroup");
            group = obj.D.addGroup(name);
        end
        function v = values(obj), v = obj.D.Values; end
        function id = id(obj), id = obj.D.Id; end

        function axis = addAxis(obj, name, data, varargin)
            %ADDAXIS  As lbd.Dataset/addAxis; before the first write.
            if nargin < 3, data = []; end
            obj.beforeStart("addAxis");
            axis = obj.D.addAxis(name, data, varargin{:});
        end

        function value = addValue(obj, name, data, varargin)
            %ADDVALUE  As lbd.Dataset/addValue; before the first write. Without data ([]) the
            %   value is filled by write; with data it is written whole at the start.
            if nargin < 3, data = []; end
            obj.beforeStart("addValue");
            value = obj.D.addValue(name, data, varargin{:});
        end

        function start(obj)
            %START  Create the .writing file now (the first write does it otherwise).
            if obj.State ~= "new", return; end
            [major, minor] = H5.get_libversion();
            if major == 1 && minor < 10
                error('lbd:hdf5', ['writing while measuring needs HDF5 1.10 or newer; this MATLAB has %d.%d. ' ...
                    'Save the whole dataset at the end with lbd.Dataset/save instead'], major, minor);
            end
            if isempty(fieldnames(obj.D.Values))
                error('lbd:invalid', 'add at least one value before writing');
            end
            if obj.Mode == "w"
                obj.removeReplaced();
            else
                obj.checkFree("x");
            end
            created = obj.D.Created;
            if isempty(created) || (isstring(created) && strlength(created) == 0)
                created = string(datetime('now', 'TimeZone', 'local', 'Format', "yyyy-MM-dd'T'HH:mm:ssxxx"));
            else
                created = lbd_created_text(created);
            end
            v = lbd.version();
            obj.D.setIdentity(lbd_uuid7(), created, "matlab lbd " + v.package);
            fapl = H5P.create('H5P_FILE_ACCESS');
            H5P.set_libver_bounds(fapl, 'H5F_LIBVER_V110', 'H5F_LIBVER_V110');   % the 1.10 format: SWMR needs it, every HDF5 since reads it
            try
                fid = H5F.create(obj.WritingPath, 'H5F_ACC_EXCL', 'H5P_DEFAULT', fapl);
            catch err
                H5P.close(fapl);
                why = lbd_cant_write(obj.WritingPath, obj.neededBytes(), err);   % a read-only folder, a full disk
                if isempty(why), rethrow(err); end
                throw(why.addCause(err));
            end
            H5P.close(fapl);
            try
                obj.takeGuard();                % at once: from now on it reads "measuring"
                obj.create(fid, lbd_version_needed(obj.D));
                H5F.start_swmr_write(fid);
            catch err
                H5F.close(fid);
                if ~isempty(obj.GuardLock)
                    obj.GuardLock.release();
                    obj.Raf.close();
                    obj.GuardLock = [];
                    obj.Raf = [];
                end
                delete(obj.WritingPath);
                rethrow(err);
            end
            obj.Fid = fid;
            obj.State = "writing";
            obj.LastFlush = tic;
            obj.LastForce = tic;
            lbd_own_writers("add", obj.WritingPath, fid);
            obj.Beat = lbd_live_beat("new", [], obj.WritingPath, obj.D, obj.D.Writer);
            % The heartbeat is rewritten when MATLAB is free: an instrument call that blocks
            % longer than a few minutes shows as "no sign" on other computers for that long.
            t = timer('StartDelay', 5, 'Period', 5, 'ExecutionMode', 'fixedSpacing', 'BusyMode', 'drop', ...
                'Name', 'lbd.Writer heartbeat');
            t.TimerFcn = @(~, ~) obj.beatNow();
            obj.BeatTimer = t;
            start(t);
        end

        function index = write(obj, varargin)
            %WRITE  Put measured data in its place: as lbd.Dataset/write, with the same return
            %   value (the index of a group's point, for Parent=).
            %   It returns at once; the data reaches the file within FlushEvery seconds (or at
            %   flush / close).
            obj.raiseFailure();
            if obj.State == "new", obj.start(); end
            if obj.State ~= "writing"
                error('lbd:closed', '%s: the Writer is closed; nothing more can be written', obj.Path);
            end
            plan = obj.D.planWrite(varargin);
            if ~isempty(plan.grow)
                ax = obj.D.Axes.(plan.grow.axis);
                obj.D.appendCoordinates(plan.grow.axis, plan.grow.coords);
                obj.Pending{end+1} = {"grow", plan.grow.axis, plan.grow.coords, numel(ax.Data) + numel(plan.grow.coords)};
            end
            obj.D.growLevels(plan);                      % the points in memory (lookups), at once
            for k = 1:numel(plan.levels)
                lv = plan.levels{k};
                obj.Pending{end+1} = {"level", lv{1}, lv{2}, lv{3}, numel(obj.D.Axes.(lv{1}).Data)};
            end
            counted = {};
            for k = 1:numel(plan.puts)
                p = plan.puts{k};
                if isempty(p.data), continue; end           % no points (e.g. an (A, B) without C)
                obj.Pending{end+1} = {"put", p.name, p.idx, p.data};
                counted{end+1} = p; %#ok<AGROW>
            end
            obj.Beat = lbd_live_beat("record", obj.Beat, counted);
            obj.beatNow();
            index = plan.result;
            if toc(obj.LastFlush) >= obj.FlushEvery
                obj.writePending();
                obj.raiseFailure();
            else
                obj.flushSoon();
            end
        end

        function flush(obj)
            %FLUSH  Write everything collected so far to the file now (readers see it).
            obj.raiseFailure();
            if obj.State == "writing"
                obj.writePending();
                obj.raiseFailure();
            end
        end

        function path = close(obj, opts)
            %CLOSE  Finish: write what is left, close the file and rename it to Path.
            %   w.close(Stopped=true): the measurement was stopped on purpose; the points not
            %   measured stay NaN (or masked) without the warning about them.
            %   Returns the finished file: Path, or "name (2).lbd" if Path was made meanwhile.
            arguments
                obj
                opts.Stopped (1,1) logical = false
            end
            if obj.State == "new", obj.start(); end
            if obj.State ~= "writing"
                path = obj.Path;
                return
            end
            obj.checkDescription();             % bad metadata: still writing, nothing lost
            obj.stopTimer();
            obj.writePending();
            if ~isempty(obj.Failure)
                obj.abort();
                obj.raiseFailure();
            end
            H5F.close(obj.Fid);
            obj.Fid = [];
            try
                missing = obj.finishDescription();
                lbd_force_to_disk(obj.WritingPath);  % on the disk before it is renamed (spec 7.1)
            catch err
                obj.releaseGuard();
                obj.State = "stopped";
                why = lbd_cant_write(obj.WritingPath, 1024^2, err);   % a full disk
                if isempty(why), rethrow(err); end
                why = MException(why.identifier, '%s', why.message + " The measurement is in " + ...
                    obj.WritingPath + "; lbd.recover makes it an .lbd file.");
                throw(why.addCause(err));
            end
            obj.releaseGuard();
            if ~isempty(missing) && ~opts.Stopped
                warning('lbd:notMeasured', ['%s: %s not measured everywhere; the points not measured are marked ' ...
                    'in the file (close(Stopped=true) says the measurement was stopped on purpose)'], ...
                    obj.Path, strjoin(missing, ", "));
            end
            if obj.Mode == "w"
                target = obj.Path;              % replaced now, in one step: the old file stayed until here
            else
                target = lbd_free_name(obj.Path);
                if target ~= obj.Path
                    warning('lbd:exists', '%s was made by someone else while measuring; the measurement is saved as %s', ...
                        obj.Path, target);
                end
            end
            started = tic;
            while ~obj.renameTo(target)
                if toc(started) > obj.FinishWait
                    obj.State = "stopped";
                    who = lbd_who_has_open(obj.WritingPath);
                    if who == "", who = "another program"; end
                    error('lbd:held', ['the measurement is complete, but %s kept %s open for %g s, so ' ...
                        'it couldn''t be renamed to %s. Close it there, then rename it yourself or use lbd.recover'], ...
                        who, obj.WritingPath, obj.FinishWait, target);
                end
                pause(0.1);
            end
            lbd_force_to_disk(target, "folder");
            obj.State = "finished";
            obj.Path = target;
            path = target;
            lbd_live_beat("remove", obj.Beat);
        end

        function abort(obj)
            %ABORT  Stop without finishing: what was written stays in the .writing file
            %   ("stopped before finishing"; lbd.recover makes it an .lbd file).
            if obj.State ~= "writing", return; end
            obj.stopTimer();
            try
                obj.writePending();
                H5F.close(obj.Fid);
            catch err
                obj.Fid = [];
                obj.releaseGuard();
                obj.State = "stopped";
                rethrow(err);
            end
            obj.Fid = [];
            obj.releaseGuard();
            obj.State = "stopped";
        end

        function delete(obj)
            % A Writer cleared or gone out of scope without close: keep what was measured.
            if obj.State == "writing"
                try
                    obj.abort();
                    warning('lbd:notClosed', ['%s was not closed; what was measured is in it ' ...
                        '(lbd.recover makes it an .lbd file)'], obj.WritingPath);
                catch
                end
            end
        end

        function disp(obj)
            fprintf('  lbd.Writer %s (%s)\n', obj.WritingPath, obj.State);
        end
    end

    methods (Hidden)
        function beatNow(obj)
            % Rewrite the heartbeat file when it is due (lbd_live_beat).
            if obj.State ~= "writing" || isempty(obj.Beat), return; end
            if lbd_live_beat("due", obj.Beat)
                obj.Beat = lbd_live_beat("write", obj.Beat);
            end
        end

        function writePending(obj)
            if isempty(obj.Fid) || ~isempty(obj.Failure), return; end
            items = obj.Pending;
            obj.Pending = {};
            try
                for k = 1:numel(items)
                    obj.apply(items{k});
                end
                if ~isempty(items)
                    H5F.flush(obj.Fid, 'H5F_SCOPE_GLOBAL');
                end
                if toc(obj.LastForce) >= obj.ForceEvery
                    obj.Raf.getChannel().force(false);
                    obj.LastForce = tic;
                end
            catch err
                obj.Failure = err;
            end
            obj.LastFlush = tic;
        end
    end

    methods (Access = private)
        function checkFree(obj, mode)
            % Whether the Writer may write Path: with "x" neither Path nor its .writing file may
            % exist; with "w" they may, unless the .writing file is being measured now (here, or
            % on another computer as its heartbeat says).
            if mode == "x"
                for p = [obj.Path obj.WritingPath]
                    if isfile(p)
                        [~, n, e] = fileparts(p);
                        error('lbd:exists', ['%s exists; use Mode="w" to replace it (lbd.Writer(path, "Mode", "w")), ' ...
                            'or choose another name'], n + e);
                    end
                end
                return
            end
            if ~isfile(obj.WritingPath), return; end
            [~, n, e] = fileparts(obj.WritingPath);
            if lbd.writingStatus(obj.WritingPath) == "measuring"
                error('lbd:held', ['%s is being measured now (its writer holds it): Mode="w" never replaces a ' ...
                    'measurement in progress. Choose another name, or stop that measurement first'], n + e);
            end
            there = lbd_measured_elsewhere(obj.WritingPath);
            if strlength(there) > 0
                error('lbd:held', ['%s may be measured now on %s; it is never replaced from here. ' ...
                    'Remove it on %s, or by hand once you know it stopped.'], n + e, there, there);
            end
        end

        function removeReplaced(obj)
            % Remove what Mode "w" replaces at the start: a stopped .writing file and its
            % heartbeat. The finished file stays until the new one replaces it at the finish.
            obj.checkFree("w");
            beat = obj.Path + ".live";
            for p = [obj.WritingPath beat beat + ".tmp"]
                started = tic;
                while isfile(p)
                    state = warning('off', 'MATLAB:DELETE:Permission');
                    try
                        delete(p);
                    catch
                    end
                    warning(state);
                    if isfile(p)
                        if toc(started) > 3
                            who = lbd_who_has_open(p);
                            if who == "", who = "another program"; end
                            [~, n, e] = fileparts(p);
                            error('lbd:held', 'can''t replace %s: %s keeps it open. Close it there and start again', n + e, who);
                        end
                        pause(0.05);
                    end
                end
            end
        end

        function ok = renameTo(obj, target)
            % The finished .writing file renamed to TARGET: Mode "w" replaces a file there.
            if obj.Mode == "w"
                ok = movefile(obj.WritingPath, target, 'f');
            else
                ok = java.io.File(char(obj.WritingPath)).renameTo(java.io.File(char(target)));
            end
        end

        function beforeStart(obj, what)
            if obj.State ~= "new"
                error('lbd:invalid', '%s: give every axis and value before the first write (a file being written can''t get new ones)', what);
            end
        end

        function create(obj, fid, version)
            d = obj.D;
            lbd_write_attr(fid, 'lbd_format', "LBD");
            lbd_write_attr(fid, 'lbd_version', version);
            lbd_write_attr(fid, 'title', d.Title);
            lbd_write_attr(fid, 'description', d.Description);
            lbd_write_attr(fid, 'created', d.Created);
            lbd_write_attr(fid, 'writer', d.Writer);
            lbd_write_attr(fid, 'id', d.Id);
            gid = H5G.create(fid, 'axes', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
            fa = d.fileAxes();
            for i = 1:numel(fa)
                a = fa{i};
                name = a.Name;
                if a.Grows
                    did = lbd_live_dataset(gid, name, "float64", 0, true, NaN);
                else
                    did = lbd_write_dataset(gid, name, a.Data, 1, false);
                end
                lbd_write_attr(did, 'unit', a.Unit);
                lbd_write_attr(did, 'label', a.Label);
                if ~isempty(a.Elements), lbd_write_attr(did, 'elements', string(a.Elements), true); end
                H5D.close(did);
            end
            for gname = string(fieldnames(d.Groups))'     % each level grows as write adds points
                order = d.Groups.(gname).Order;
                ggid = H5G.create(gid, char(gname), 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
                lbd_write_attr(ggid, 'order', strjoin(order, ","));
                for k = 1:numel(order)
                    did = lbd_live_dataset(ggid, order(k), "float64", 0, 1, NaN);
                    lbd_write_attr(did, 'unit', d.Axes.(order(k)).Unit);
                    lbd_write_attr(did, 'label', d.Axes.(order(k)).Label);
                    H5D.close(did);
                    if k > 1
                        H5D.close(lbd_live_dataset(ggid, order(k) + "._parent", "int64", 0, 1, 0));
                    end
                end
                H5G.close(ggid);
            end
            H5G.close(gid);
            gid = H5G.create(fid, 'values', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
            masks = strings(1, 0);
            for name = string(fieldnames(d.Values))'
                v = d.Values.(name);
                grows = obj.growingDims(v);
                if any(d.Placeholders == name)
                    did = lbd_live_dataset(gid, name, v.Dtype, v.Shape, grows, NaN);
                    if ~startsWith(v.Dtype, ["float" "complex"]), masks(end+1) = name; end %#ok<AGROW>
                else
                    data = v.Data;
                    if islogical(data), data = uint8(data); end
                    did = lbd_write_dataset(gid, name, data, numel(v.Dims) + numel(v.PointShape), false);
                end
                lbd_write_attr(did, 'unit', v.Unit);
                lbd_write_attr(did, 'label', v.Label);
                lbd_write_attr(did, 'axes', strjoin(v.Axes, ","));
                lbd_write_point(did, v);
                if v.Dtype == "bool", lbd_write_attr(did, 'lbd_bool', int64(1)); end
                H5D.close(did);
            end
            H5G.close(gid);
            if ~isempty(masks)
                gid = H5G.create(fid, 'measured', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
                for name = masks
                    v = d.Values.(name);
                    H5D.close(lbd_live_dataset(gid, name, "uint8", v.Shape, obj.growingDims(v), 0));
                end
                H5G.close(gid);
            end
            gid = H5G.create(fid, 'meta', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
            lbd_write_meta(gid, d.Meta, "meta");
            H5G.close(gid);
            lbd_labels_write(fid, d.Labels);
        end

        function apply(obj, item)
            fid = obj.Fid;
            if item{1} == "grow" || item{1} == "level"
                g = item{2};
                n = item{end};
                for name = string(fieldnames(obj.D.Values))'     % values first: readers cut to the shortest
                    v = obj.D.Values.(name);
                    for pos = 1:numel(v.Dims)
                        if v.Dims{pos}(end) ~= g, continue; end
                        lbd_live_extend(fid, "/values/" + name, n, pos);
                        if H5L.exists(fid, '/measured', 'H5P_DEFAULT') && H5L.exists(fid, char("/measured/" + name), 'H5P_DEFAULT')
                            lbd_live_extend(fid, "/measured/" + name, n, pos);
                        end
                    end
                end
                where = "/axes/";
                if strlength(obj.D.Axes.(g).Group) > 0, where = "/axes/" + obj.D.Axes.(g).Group + "/"; end
                c = item{3};
                if item{1} == "level" && ~isempty(item{4})
                    lbd_live_extend(fid, where + g + "._parent", n);
                    lbd_live_put(fid, where + g + "._parent", {n - numel(c) + (1:numel(c))}, int64(item{4}) - 1, n);
                end
                lbd_live_extend(fid, where + g, n);
                lbd_live_put(fid, where + g, {n - numel(c) + (1:numel(c))}, c, n);
            else
                name = item{2};
                v = obj.D.Values.(name);
                data = item{4};
                if islogical(data), data = uint8(data); end
                shape = v.Shape;
                for i = 1:numel(v.Dims)            % a growing axis, a group's level: its length now
                    shape(i) = obj.D.dimLength(v.Dims{i});
                end
                lbd_live_put(fid, "/values/" + name, item{3}, data, shape);
                if H5L.exists(fid, '/measured', 'H5P_DEFAULT') && H5L.exists(fid, char("/measured/" + name), 'H5P_DEFAULT')
                    lbd_live_put(fid, "/measured/" + name, item{3}, ones(size(data), 'uint8'), shape);
                end
            end
        end

        function grows = growingDims(obj, v)
            % The dimensions of V that grow while it is written: a growing axis, a group's level.
            grows = zeros(1, 0);
            for i = 1:numel(v.Dims)
                a = obj.D.Axes.(v.Dims{i}(end));
                if a.Grows || strlength(a.Group) > 0, grows(end+1) = i; end %#ok<AGROW>
            end
        end

        function flushSoon(obj)
            % A one-off timer, so a burst of writes followed by a pause still reaches the file.
            if ~isempty(obj.FlushTimer) && isvalid(obj.FlushTimer), return; end
            t = timer('StartDelay', obj.FlushEvery, 'ExecutionMode', 'singleShot', 'Name', 'lbd.Writer flush');
            t.TimerFcn = @(~, ~) obj.writePending();
            t.StopFcn = @(src, ~) delete(src);
            obj.FlushTimer = t;
            start(t);
        end

        function stopTimer(obj)
            if ~isempty(obj.FlushTimer) && isvalid(obj.FlushTimer)
                stop(obj.FlushTimer);
            end
            obj.FlushTimer = [];
            if ~isempty(obj.BeatTimer) && isvalid(obj.BeatTimer)
                stop(obj.BeatTimer);
                delete(obj.BeatTimer);
            end
            obj.BeatTimer = [];
        end

        function raiseFailure(obj)
            if isempty(obj.Failure), return; end
            why = lbd_cant_write(obj.WritingPath, obj.neededBytes(), obj.Failure);   % a full disk
            if isempty(why)
                err = MException('lbd:write', ['writing %s failed: %s. What was written before is in %s; ' ...
                    'lbd.recover makes it an .lbd file once this Writer is closed'], ...
                    obj.WritingPath, obj.Failure.message, obj.WritingPath);
            else
                err = MException(why.identifier, '%s', why.message + " What was written before is in " + ...
                    obj.WritingPath + "; lbd.recover makes it an .lbd file once this Writer is closed.");
            end
            err = err.addCause(obj.Failure);
            throw(err);
        end

        function n = neededBytes(obj)
            % About the bytes the whole file needs: every value at its full size (a growing axis
            % counts as it is now), and at least 1 MiB.
            n = 1024^2;
            bytes = struct('float64', 8, 'float32', 4, 'complex128', 16, 'complex64', 8, 'int64', 8, 'uint64', 8, ...
                'int32', 4, 'uint32', 4, 'int16', 2, 'uint16', 2, 'int8', 1, 'uint8', 1, 'bool', 1);
            for name = string(fieldnames(obj.D.Values))'
                v = obj.D.Values.(name);
                if isfield(bytes, v.Dtype), n = n + prod(v.Shape) * bytes.(v.Dtype); end
            end
        end

        function takeGuard(obj)
            raf = java.io.RandomAccessFile(char(obj.WritingPath), 'rw');
            lock = raf.getChannel().tryLock(obj.GuardOffset, 1, false);
            if isempty(lock)
                raf.close();
                error('lbd:held', '%s is being written by another program', obj.WritingPath);
            end
            obj.Raf = raf;
            obj.GuardLock = lock;
        end

        function releaseGuard(obj)
            if ~isempty(obj.GuardLock)
                obj.GuardLock.release();
                obj.Raf.close();
            end
            obj.GuardLock = [];
            obj.Raf = [];
            lbd_own_writers("remove", obj.WritingPath);
        end

        function checkDescription(obj)
            d = obj.D;
            if ~isempty(d.Plot), lbd_to_json(d.Plot, "Plot"); end
            if ~isempty(d.Style), lbd_to_json(d.Style, "Style"); end
            if ~isempty(d.StyleBase), lbd_to_json(d.StyleBase, "StyleBase"); end
            fcpl = H5P.create('H5P_FILE_ACCESS');
            H5P.set_fapl_core(fcpl, 64 * 1024, false);
            fid = H5F.create(char("lbd-meta-check-" + string(feature('getpid'))), 'H5F_ACC_TRUNC', 'H5P_DEFAULT', fcpl);
            H5P.close(fcpl);
            cleanup = onCleanup(@() H5F.close(fid));
            gid = H5G.create(fid, 'meta', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
            groupCleanup = onCleanup(@() H5G.close(gid));
            lbd_write_meta(gid, d.Meta, "meta");
        end

        function missing = finishDescription(obj)
            % What SWMR can't change while writing: the description, metadata, saved view; and
            % the masks of values measured completely.
            d = obj.D;
            missing = strings(1, 0);
            fid = H5F.open(obj.WritingPath, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
            cleanup = onCleanup(@() H5F.close(fid));
            for key = ["title" "description"]
                H5A.delete(fid, char(key));
            end
            lbd_write_attr(fid, 'title', d.Title);
            lbd_write_attr(fid, 'description', d.Description);
            H5L.delete(fid, 'meta', 'H5P_DEFAULT');
            gid = H5G.create(fid, 'meta', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
            lbd_write_meta(gid, d.Meta, "meta");
            H5G.close(gid);
            lbd_plot_write(fid, d);
            lbd_labels_write(fid, d.Labels, true);   % also labels set while measuring, with their time
            if H5L.exists(fid, 'measured', 'H5P_DEFAULT')
                gid = H5G.open(fid, 'measured');
                for name = lbd_link_names(gid)
                    did = H5D.open(gid, char(name));
                    m = H5D.read(did);
                    H5D.close(did);
                    if all(m(:))
                        H5L.delete(gid, char(name), 'H5P_DEFAULT');
                    else
                        missing(end+1) = name; %#ok<AGROW>
                    end
                end
                left = numel(lbd_link_names(gid));
                H5G.close(gid);
                if left == 0
                    H5L.delete(fid, 'measured', 'H5P_DEFAULT');
                end
            end
        end
    end
end
