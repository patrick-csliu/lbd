# File safety on one computer (plan 24, spec §7 and §7.1): every rename's new file is on the disk
# first, a measurement that may still run is never replaced, mode="w" keeps the old file until the
# finish, the words for a full disk, a read-only or held file, a save over a changed file.

function safety_sweep()
    d = LBD.Dataset("safety")
    add_axis!(d, "x", [1.0, 2, 3])
    add_value!(d, "y", [1.0, 2, 3], "x")
    return d
end

# Run `cmd` (its exit code kept, its output dropped) and wait at most `limit` seconds: a child
# still running then is killed and the test fails naming `what` (a hung child held a CI job for
# six hours, with nothing said).
function run_within(cmd, what; limit=300)
    child = run(pipeline(ignorestatus(cmd); stdout=devnull, stderr=devnull); wait=false)
    deadline = time() + limit
    while process_running(child)
        if time() > deadline
            kill(child, Base.SIGKILL)
            wait(child)
            error("$what: the child Julia was still running after $limit s; stopped")
        end
        sleep(0.05)
    end
    wait(child)
    return child
end

# The file's modification time set to `t` (seconds since 1970), as a sync tool may leave it.
function set_mtime(path, t)
    f = Base.Filesystem.open(path, Base.Filesystem.JL_O_RDWR)
    try
        Base.Filesystem.futime(f, t, t)
    finally
        close(f)
    end
end

# Every file in `folder` is readable, or repairable by LBD.recover, and holds y = [1.5, 2.5, 3.5]
# (a Writer killed as it started may hold nothing yet: recover then says so).
function check_after_crash(folder, what, maybe_empty)
    found = 0
    Base.CoreLogging.with_logger(Base.CoreLogging.NullLogger()) do
        for name in readdir(folder)
            (endswith(name, ".lbd") || endswith(name, ".lbd.writing")) || continue     # heartbeats, temporary files
            (occursin("(repaired)", name) || occursin("(recovered)", name)) && continue
            path = joinpath(folder, name)
            d = try
                if endswith(path, ".writing")
                    path = recover(path)
                elseif LBD.marked(path)
                    recover(path)
                end
                LBD.load(path)
            catch e
                maybe_empty && e isa LBDError && occursin("nothing to recover", e.msg) && continue
                @error "$what: $name is neither readable nor repairable" exception = e
                @test false
                continue
            end
            y = d["y"].data
            maybe_empty && all(isnan, y) && continue
            @test y == [1.5, 2.5, 3.5] || error("$what: $name holds $y")
            found += 1
        end
    end
    maybe_empty || @test found > 0 || error("$what: no file holds the data")
end

@testset "file safety (plan 24)" begin
    mktempdir() do dir
        dir = realpath(dir)                                  # (the file names LBD forces are real paths: /private/var on macOS)
        @testset "B1: every rename's new file is forced to the disk first; a change in place after it" begin
            empty!(LBD.FORCED)
            p = joinpath(dir, "durable.lbd")
            d = safety_sweep()
            LBD.save(p, d)
            d.title = "again"
            LBD.save(p, d)                                  # over the old one
            tmp = "file: $(LBD.temporary_name(p))"                # forced while it existed: before its rename
            @test count(==(tmp), LBD.FORCED) == 2
            Sys.iswindows() || @test count(startswith("folder: "), LBD.FORCED) == 2
            empty!(LBD.FORCED)
            LBD.set_labels(p; star=true)
            @test LBD.FORCED[1] == tmp                      # made on a copy, which then takes the file's place
            empty!(LBD.FORCED)
            LBD.open(p; mode="r+") do o
                o.title = "in place"
                LBD.save(o)
            end
            @test unique(LBD.FORCED) == ["file: $p"]
            q = joinpath(dir, "durable_live.lbd")
            w = LBD.Writer(q; flush_every=60)
            add_axis!(w, "x", 1:2)
            add_value!(w, "y"; axes="x")
            write!(w; x=1, y=1.0)
            empty!(LBD.FORCED)
            w.description = "set after the start"
            @test close(w; stopped=true) == q
            @test LBD.FORCED[1] == "file: $q.writing"
            @test LBD.load(q).description == "set after the start"
        end

        @testset "B4: a heartbeat of another computer, or of none, is never judged by its time" begin
            function stopped(path)
                w = LBD.Writer(path; flush_every=60)
                add_axis!(w, "x", 1:3)
                add_value!(w, "y"; axes="x")
                write!(w; x=1, y=1.5)
                LBD.abort!(w)
                return w
            end
            day_ago = time() - 86400
            cases = [("""{"lbd_live": 1, "computer": "OTHER-PC", "beat_every": 30}""", "OTHER-PC"),
                     ("""{"lbd_live": 1, "beat_every": 30}""", "another computer"),
                     ("""{"lbd_live": 1, "computer": "", "beat_every": 30}""", "another computer"),
                     ("not json", "another computer")]
            for (k, (text, who)) in enumerate(cases)
                p = joinpath(dir, "oldbeat$k.lbd")
                stopped(p)
                write(p * ".live", text)
                set_mtime(p * ".live", day_ago)     # a day old: still may run there
                e = try LBD.Writer(p; mode="w"); nothing catch x; x end
                @test e isa LBDError && occursin("oldbeat$k.lbd.writing may be measured now on $who; it is never " *
                    "replaced from here. Remove it on $who, or by hand once you know it stopped.", e.msg)
                out = @test_logs (:warn, Regex("may still be measured on $who")) recover(p * ".writing")
                @test out == joinpath(dir, "oldbeat$k (recovered).lbd")
                @test isfile(p * ".writing") && isfile(p * ".live")
            end
            # this computer's own stopped heartbeat, a day old: removed as before
            p = joinpath(dir, "oldbeat_here.lbd")
            stopped(p)
            set_mtime(p * ".live", day_ago)
            @test recover(p * ".writing") == p && !isfile(p * ".writing") && !isfile(p * ".live")
            @test LBD.is_this_computer(uppercase(gethostname()) * ".local")
        end

        @testset "F-1224: recover keeps the program that measured, and names itself in recovered_by" begin
            for keep in (false, true)
                p = joinpath(dir, "measured_elsewhere_$keep.lbd")
                w = LBD.Writer(p; flush_every=60)
                add_axis!(w, "x", 1:3)
                add_value!(w, "y"; axes="x")
                write!(w; x=1, y=1.5)
                LBD.abort!(w)
                h5open(p * ".writing", "r+") do f                   # measured by another language's Writer
                    delete_attribute(f, "writer")
                    LBD.write_str_attr(f, "writer", "matlab lbd 2.1.0")
                end
                r = LBD.load(recover(p * ".writing"; keep=keep))
                me = "julia lbd $(LBD.version().package)"
                @test r.writer == "matlab lbd 2.1.0"
                @test h5open(f -> read_attribute(f, "recovered_by"), r.path) == me
                r.title = "edited"                                  # saved again later: written by this program
                LBD.save(r.path, r)
                @test LBD.load(r.path).writer == me
                @test h5open(f -> read_attribute(f, "recovered_by"), r.path) == me   # kept, as an attribute LBD doesn't know
            end
        end

        @testset "B5: mode=\"w\" killed before the finish keeps the old file" begin
            p = joinpath(dir, "killed.lbd")
            d = safety_sweep()
            LBD.save(p, d)
            before = read(p)
            ready = p * ".ready"
            script = """
                using LBD
                w = LBD.Writer(ARGS[1]; mode="w", flush_every=60)
                add_axis!(w, "x", 1:3)
                add_value!(w, "y"; axes="x")
                write!(w; x=1, y=4.5)
                flush(w)
                write(ARGS[2], "ready")
                sleep(600)
                """
            cmd = `$(Base.julia_cmd()) --startup-file=no --project=$(Base.active_project()) -e $script $p $ready`
            said = p * ".stderr"                                  # what the child said, shown if it ended early
            child = run(pipeline(cmd; stdout=devnull, stderr=said); wait=false)
            try
                for _ in 1:3000                                   # starting Julia and loading LBD takes a while
                    (isfile(ready) || !process_running(child)) && break
                    sleep(0.1)
                end
                isfile(ready) || @error "B5: the child Julia ended before it was ready" said = read(said, String)
                @test isfile(ready)
            finally
                # SIGKILL, as a crash ends it: a Julia asked to end (SIGTERM) can hang while it ends, and
                # this wait has no limit (the likely cause of two CI jobs held until their 45 min limit)
                kill(child, Base.SIGKILL)
                wait(child)
            end
            @test isfile(p * ".writing")
            @test read(p) == before                                 # the old file, unchanged
            @test LBD.load(p)["y"].data == d["y"].data
            @test writing_status(p) == "stopped"
            @test LBD.load(p * ".writing"; quiet=true)["y"].data[1] == 4.5
        end

        @testset "B7: a full disk, a read-only or held file, a network share: the words of every LBD" begin
            p = joinpath(dir, "ro.lbd")
            d = safety_sweep()
            LBD.save(p, d)
            before = read(p)
            chmod(p, 0o444)
            try
                d.title = "changed"
                e = try LBD.save(p, d); nothing catch x; x end
                @test e isa LBDError && e.msg == "couldn't write ro.lbd: it is read-only. Nothing was replaced."
                @test read(p) == before && isempty(filter(startswith("~ro.lbd"), readdir(dir)))
            finally
                chmod(p, 0o644)
            end
            full = LBD.cant_write(joinpath(dir, "full.lbd"), 1e18, ErrorException("HDF5 said no"))
            @test full isa LBDError && startswith(full.msg, "couldn't write full.lbd: the disk is full (") &&
                  endswith(full.msg, " free; 1000000 TB needed). Nothing was replaced.")
            @test LBD.cant_write(joinpath(dir, "fine.lbd"), 10, ErrorException("other")) === nothing
            @test LBD.bytes_text(1.234e9) == "1.2 GB" && LBD.bytes_text(512) == "512 bytes"
            missing_folder = joinpath(dir, "cooldown7", "2026-10-10")     # F-1006: the folder, not a temporary file
            e = try LBD.save(joinpath(missing_folder, "power sweep 000.lbd"), d); nothing catch x; x end
            @test e isa LBDError && e.msg == "couldn't write power sweep 000.lbd: the folder $missing_folder doesn't " *
                                             "exist; make it first, or save elsewhere."
            @test !isdir(joinpath(dir, "cooldown7"))
            if !Sys.iswindows()                         # a read-only folder (Windows doesn't keep folders read-only)
                ro = joinpath(dir, "rofolder")
                mkdir(ro)
                chmod(ro, 0o555)
                try
                    e = try LBD.save(joinpath(ro, "a.lbd"), d); nothing catch x; x end
                    @test e isa LBDError && e.msg == "couldn't write a.lbd: the folder $ro is read-only. Nothing was replaced."
                finally
                    chmod(ro, 0o755)
                end
            end
            if Sys.iswindows()                          # held: Windows refuses to replace a file another program has open
                h = joinpath(dir, "held.lbd")
                LBD.save(h, d)
                script = "\$f = [IO.File]::Open('$h', 'Open', 'Read', 'None'); [Console]::Out.WriteLine('held'); Start-Sleep 60"
                holder = open(`powershell -NoProfile -Command $script`)
                try
                    @test readline(holder) == "held"
                    # reading a held file: the version a load takes never makes it fail (it reads, or
                    # HDF5 refuses it with the same words as a load without the version)
                    said(f) = try f(); "read" catch x; sprint(showerror, x) end
                    @test said(() -> LBD.load(h)) == said(() -> LBD.load(h; values=String[]))
                    e = try LBD.save(h, d); nothing catch x; x end
                    @test e isa LBDError && startswith(e.msg, "couldn't write held.lbd: it is open in ") &&
                          endswith(e.msg, "; close it there and save again.")
                finally
                    kill(holder)
                end
            end
            # a network share on every system: the mount table given here (the file systems LBD Viewer knows)
            mounts = ["/" => "ext4", "/mnt/nas" => "nfs4", "/Volumes/share" => "smbfs", "/home" => "ext4"]
            @test LBD.on_network_share("/mnt/nas/data", mounts)
            @test LBD.on_network_share("/Volumes/share", mounts)
            @test !LBD.on_network_share("/home/me", mounts)
            @test !LBD.on_network_share("/mnt/nasty", mounts)
            @test !LBD.on_network_share(dir)
        end

        @testset "B6: a save over a file changed since it was loaded keeps both" begin
            p = joinpath(dir, "changed.lbd")
            LBD.save(p, safety_sweep())
            d = LBD.load(p)
            d.title = "mine"
            @test (@test_logs LBD.save(p, d)) == p
            @test (@test_logs LBD.save(p, d)) == p                  # its own saves: no change
            other = LBD.load(p)
            other.title = "theirs, a longer title"
            LBD.save(p, other)                                      # another program's change
            two = joinpath(dir, "changed (2).lbd")
            out = @test_logs (:warn, "changed.lbd changed since it was loaded (by another program, or LBD Viewer), so " *
                "this was saved as changed (2).lbd. Both are kept; compare them, then delete the one you don't need.") LBD.save(p, d)
            @test out == two
            @test LBD.load(p).title == "theirs, a longer title" && LBD.load(two).title == "mine"
            @test LBD.load(two).id == LBD.load(p).id                # the same measurement, both kept
            d.title = "mine again"
            @test (@test_logs LBD.save(p, d)) == two                # later saves go to its own file
            @test LBD.load(p).title == "theirs, a longer title"
            # only the time touched: no change
            q = joinpath(dir, "touched.lbd")
            LBD.save(q, safety_sweep())
            e = LBD.load(q)
            set_mtime(q, time() + 5)
            @test (@test_logs LBD.save(q, e)) == q
            @test (@test_logs LBD.save(q, safety_sweep())) == q    # an unrelated dataset replaces it
        end

        # a finished file as the Writer makes it (HDF5 1.10's format: its superblock holds the mark)
        function writer_file(path)
            w = LBD.Writer(path; flush_every=60)
            add_axis!(w, "x", 1:3)
            add_value!(w, "y"; axes="x")
            for i in 1:3
                write!(w; x=i, y=i + 0.5)
            end
            return close(w)
        end
        # `dst`: `src` as a kill leaves it while a program has it open to write (HDF5's mark set)
        marked_copy(src, dst) = h5open(_ -> cp(src, dst; force=true), src, "r+")

        @testset "B2: a finished file with HDF5's mark: readers name the repair, recover repairs it" begin
            src = writer_file(joinpath(dir, "repair-src.lbd"))
            p = joinpath(dir, "marked.lbd")
            marked_copy(src, p)
            id = LBD.info(src).id
            words = "marked.lbd was being changed when its program stopped, so HDF5 still marks it as open for " *
                    "writing. Its data is most likely intact: LBD.recover(\"$p\") (or Repair in LBD Viewer) repairs it."
            for f in (() -> LBD.load(p), () -> LBD.info(p), () -> LBD.labels(p), () -> LBD.set_labels(p; star=true),
                      () -> LBD.open(p))
                e = try f(); nothing catch x; x end
                @test e isa LBDError && e.msg == words
            end
            kept = recover(p; keep=true)
            @test kept == joinpath(dir, "marked (repaired).lbd") && LBD.marked(p)      # kept as it was
            @test LBD.load(kept)["y"].data == [1.5, 2.5, 3.5]
            @test recover(p) == p && !LBD.marked(p)
            r = LBD.load(p)
            @test r["y"].data == [1.5, 2.5, 3.5] && r.id == id
            @test isempty(filter(startswith("~marked.lbd"), readdir(dir)))
            e = try recover(p); nothing catch x; x end
            @test e isa LBDError && occursin("nothing to repair", e.msg)
            h = joinpath(dir, "held-marked.lbd")
            cp(src, h)
            h5open(h, "r+") do _                                  # this Julia has it open to write
                e = try recover(h); nothing catch x; x end
                @test e isa LBDError && startswith(e.msg, "held-marked.lbd is open in ") &&
                      endswith(e.msg, "; close it there, then repair it.")
            end
        end

        @testset "B2, G20: recover puts the mark back when reading fails after all" begin
            # a stopped .writing file with HDF5's mark whose content isn't LBD's (it can't be read
            # back even without the mark), and a heartbeat (it measured something)
            p = joinpath(dir, "cut.lbd")
            q = joinpath(dir, "cut-src.lbd.writing")
            h5open(f -> (f["x"] = [1.0, 2.0]), q, "w"; libver_bounds=(v"1.10", v"1.10"))
            h5open(f -> cp(q, p * ".writing"), q, "r+")                 # copied while open to write: marked
            write(p * ".live", """{"lbd_live": 1, "computer": "$(gethostname())"}""")
            @test LBD.being_finished(p * ".writing")
            e = try recover(p * ".writing"); nothing catch x; x end
            @test e isa LBDError && occursin("only part of the file's description", e.msg)
            @test LBD.being_finished(p * ".writing")                                     # the mark is back
        end

        @testset "B3: nothing changed after the start: only a rename; finish_on_copy" begin
            p = joinpath(dir, "atstart.lbd")
            w = LBD.Writer(p; title="all at the start", flush_every=60)
            w.meta = Dict("sample" => "R7")
            w.plot = Dict("kind" => "curve")
            w.labels = (star=true,)
            add_axis!(w, "x", 1:3)
            add_value!(w, "n"; axes="x", dtype=Int64)
            for i in 1:3
                write!(w; x=i, n=i)
            end
            @test (@test_logs close(w)) == p
            @test h5open(f -> haskey(f, "measured/n"), p)          # the complete mask stayed
            r = LBD.load(p)
            @test r["n"].measured === nothing && r["n"].data == [1, 2, 3]   # ... and reads as no mask
            @test r.plot["kind"] == "curve" && r.meta["sample"] == "R7" && r.labels.star
            q = joinpath(dir, "oncopy.lbd")
            w = LBD.Writer(q; flush_every=60, finish_on_copy=true)
            add_axis!(w, "x", 1:2)
            add_value!(w, "y"; axes="x")
            write!(w; x=1, y=1.0)
            w.description = "set after the start"
            @test close(w) == q
            @test !isfile(q * ".writing") && !isfile(q * ".finishing") && !isfile(q * ".live")
            @test LBD.load(q).description == "set after the start"
        end

        @testset "B3: killed at every crash point: every file readable, or repairable" begin
            scenario = joinpath(@__DIR__, "crash_scenario.jl")
            cases = [("writer", "writer.started", "0", "1", true),
                     ("writer", "writer.finish.reopened", "0", "1", true),
                     ("writer", "writer.finish.rewritten", "0", "1", true),
                     ("writer", "writer.finish.renamed", "0", "1", true),
                     ("writer", "writer.finish.copied", "1", "1", true),
                     ("writer", "writer.finish.rewritten", "1", "1", true),
                     ("writer", "writer.finish.renamed", "1", "1", true),
                     ("writer", "writer.finish.reopened", "0", "0", false),   # nothing changed: never reopened
                     ("save", "save.tmp_written", "0", "0", true),
                     ("save", "save.renamed", "0", "0", true),
                     ("edit", "edit.opened", "0", "0", true),
                     ("edit", "edit.changed", "0", "0", true),
                     ("edit_open", "edit.changed", "0", "0", true),
                     ("edit_data", "edit.opened", "0", "0", true),
                     ("edit_data", "edit.noted", "0", "0", true),       # plan 31: noted, the data not yet written
                     ("recover", "recover.copied", "0", "0", true),
                     ("recover", "recover.saved", "0", "0", true),
                     ("repair", "repair.copied", "0", "0", true),
                     ("repair", "repair.cleared", "0", "0", true)]
            for (k, (kind, point, copy, change, killed)) in enumerate(cases)
                folder = mkpath(joinpath(dir, "crash$k"))
                p = joinpath(folder, "f.lbd")
                if kind == "save"
                    d = LBD.Dataset()
                    add_axis!(d, "x", [1.0, 2, 3])
                    add_value!(d, "y", [1.5, 2.5, 3.5], "x")
                    LBD.save(p, d)
                elseif kind in ("edit", "edit_open", "edit_data")
                    writer_file(p)
                elseif kind == "recover"
                    w = LBD.Writer(p; flush_every=60)
                    add_axis!(w, "x", 1:3)
                    add_value!(w, "y"; axes="x")
                    for i in 1:3
                        write!(w; x=i, y=i + 0.5)
                    end
                    LBD.abort!(w)
                elseif kind == "repair"
                    marked_copy(writer_file(joinpath(folder, "src.lbd")), p)
                    rm(joinpath(folder, "src.lbd"))
                end
                cmd = addenv(`$(Base.julia_cmd()) --startup-file=no --project=$(Base.active_project()) $scenario $kind $folder`,
                             "LBD_CRASH_AT" => point, "LBD_TEST_COPY" => copy, "LBD_TEST_CHANGE" => change)
                what = "$kind at $point (finish_on_copy $copy)"
                child = run_within(cmd, what)
                @test (child.exitcode != 0) == killed || error("$what: exit code $(child.exitcode)")
                check_after_crash(folder, what, point == "writer.started")
            end
        end
    end
end

