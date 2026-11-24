# File safety on one computer (plan 24, spec §7 and §7.1): every rename's new file is on the disk
# first, a measurement that may still run is never replaced, mode="w" keeps the old file until the
# finish, the words for a full disk, a read-only or held file, a save over a changed file.

function safety_sweep()
    d = LBD.Dataset("safety")
    add_axis!(d, "x", [1.0, 2, 3])
    add_value!(d, "y", [1.0, 2, 3], "x")
    return d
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

@testset "file safety (plan 24)" begin
    mktempdir() do dir
        @testset "B1: every rename's new file is forced to the disk first; a change in place after it" begin
            empty!(LBD.FORCED)
            p = joinpath(dir, "durable.lbd")
            d = safety_sweep()
            LBD.save(p, d)
            d.title = "again"
            LBD.save(p, d)                                  # over the old one
            tmp = "file: $p.tmp-$(getpid())"                # forced while it existed: before its rename
            @test count(==(tmp), LBD.FORCED) == 2
            Sys.iswindows() || @test count(startswith("folder: "), LBD.FORCED) == 2
            empty!(LBD.FORCED)
            LBD.set_labels(p; star=true)
            @test LBD.FORCED == ["file: $p"]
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
            child = run(pipeline(cmd; stdout=devnull, stderr=devnull); wait=false)
            try
                for _ in 1:3000                                   # starting Julia and loading LBD takes a while
                    (isfile(ready) || !process_running(child)) && break
                    sleep(0.1)
                end
                @test isfile(ready)
            finally
                kill(child)
                wait(child)
            end
            @test isfile(p * ".writing")
            @test read(p) == before                                 # the old file, unchanged
            @test LBD.load(p)["y"].data == d["y"].data
            @test writing_status(p) == "stopped"
            @test LBD.load(p * ".writing"; quiet=true)["y"].data[1] == 4.5
        end
    end
end
