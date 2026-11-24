# File safety on one computer (plan 24, spec §7 and §7.1): every rename's new file is on the disk
# first, a measurement that may still run is never replaced, mode="w" keeps the old file until the
# finish, the words for a full disk, a read-only or held file, a save over a changed file.

function safety_sweep()
    d = LBD.Dataset("safety")
    add_axis!(d, "x", [1.0, 2, 3])
    add_value!(d, "y", [1.0, 2, 3], "x")
    return d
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
    end
end
