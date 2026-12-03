# Measured data is write-once (plan 31): a save onto an existing file, or a write into a file
# opened with mode="r+", that would change measured data needs overwrite=true, and is then noted
# in the file's `edited`. (The compare's time on a 76 MB file is noted in src/edits.jl.)

# x: n points (at most 5); y has a point never measured (NaN), z partly-NaN and NaN points (both
# never measured: a complex point is NaN when either part is),
# n a mask (state 1, x 1 measured), k an Int value with no mask, sq a square value on a, b.
function wo_base(; n=4)
    d = Dataset("write-once")
    add_axis!(d, "x", collect(1.0:n); unit="V")
    add_axis!(d, "state"; elements=["g", "e"])
    add_axis!(d, "a", [1.0, 2.0])
    add_axis!(d, "b", [10.0, 20.0])
    add_value!(d, "y", [1.0, 2.0, NaN, 4.0, NaN][1:n], "x"; unit="A")
    add_value!(d, "z", ComplexF64[1 + 1im, complex(NaN, 2.0), complex(NaN, NaN), 4, complex(NaN, NaN)][1:n], "x")
    add_value!(d, "c", [0.0, 1.0, 1.0, 0.0, NaN][1:n], "x"; categories=["off", "on"])
    add_value!(d, "k", Int64[1, 2, 3, 4, 5][1:n], "x")
    add_value!(d, "n"; axes=["state", "x"], dtype=Int32)
    write!(d; state=1, x=1, n=5)
    add_value!(d, "sq", [1.0 2.0; 3.0 4.0], ["a", "b"])
    return d
end

@testset "write-once: measured data changes only with overwrite=true (plan 31)" begin
    dir = mktempdir()
    made = Ref(0)
    function fresh(d=wo_base())
        p = joinpath(dir, "f$(made[] += 1).lbd")
        LBD.save(p, d)
        return p, LBD.load(p)
    end
    has_edited(p) = h5open(f -> haskey(attributes(f), "edited"), p)
    # a refused save: an LBDError, the file byte for byte as it was, no temporary file left
    function refused(p, d; kw...)
        before = read(p)
        id = d.id
        e = try LBD.save(p, d; kw...); nothing catch x; x end
        @test e isa LBDError
        @test read(p) == before
        @test isempty(filter(n -> occursin(".tmp-", n), readdir(dirname(p))))
        @test d.id == id
        return e isa LBDError ? e.msg : ""
    end
    allowed(p, d) = (LBD.save(p, d) == p && !has_edited(p))

    @testset "the refusal's words" begin
        p, d = fresh()
        d["y"].data[1] = 9.0
        d["x"].unit = "mV"
        @test refused(p, d) == "$(basename(p)) already holds measured data, and this save would change it " *
            "(axes/x; values/y). Save to a new name, e.g. LBD.save(\"$(splitext(basename(p))[1]) fixed.lbd\", d), " *
            "or if you mean to replace the measured data: LBD.save(\"$(basename(p))\", d; overwrite=true)"
        q, e = fresh()
        for name in ("y", "z", "c", "k", "sq", "n")
            delete!(e.values, name)
        end
        add_value!(e, "new", ones(4), "x")
        msg = refused(q, e)
        @test occursin("(values/c; values/k; values/n; values/sq; values/y; …)", msg)  # at most 5, then … (file order)
    end

    @testset "allowed without overwrite: no `edited`" begin
        p, d = fresh()
        d.title = "new title"; d.description = "new"; d.meta["T"] = 4
        d.labels.star = true; add_tags!(d, "checked")
        d["y"].label = "current"; d["x"].label = "bias"                       # labels: display names
        d.plot = Dict("x" => "x", "y" => ["y"])
        @test allowed(p, d)
        d["y"].data[3] = 3.0                              # a point never measured: NaN
        d["z"].data[3] = 3 + 3im                          # both parts NaN: never measured
        d["z"].data[2] = 5 + 5im                          # one part NaN: never measured too
        write!(d; state=2, x=3, n=7)                      # mask 0 → 1
        @test allowed(p, d)
        r = LBD.load(p)
        @test r["y"].data[3] == 3.0 && r["z"].data[2:3] == [5 + 5im, 3 + 3im] && r["n"].data[2, 3] == 7
        add_value!(d, "w", ones(4), "x")                  # a new value
        @test allowed(p, d)
        @test allowed(p, LBD.load(p))                     # NaN equals NaN: the same file again
        n, z = fresh()                                    # NaN with other bits is still NaN
        z["y"].data[3] = -NaN
        z["z"].data[3] = complex(-NaN, NaN)
        @test allowed(n, z)
        q, _ = fresh()                                    # more points on an axis, the old ones unchanged
        @test allowed(q, wo_base(; n=5))
    end

    @testset "growth keeps the old points: a changed old point is refused" begin
        q, _ = fresh()
        g = wo_base(; n=5)
        g["k"].data[2] = 20
        @test occursin("(values/k)", refused(q, g))
        g = wo_base(; n=5)
        g["x"].data[4] = 4.5
        @test occursin("axes/x", refused(q, g))
        @test occursin("axes/x", refused(q, wo_base(; n=3)))     # fewer points: dropped
    end

    @testset "every change of measured data is refused" begin
        cases = [
            "a measured number" => (d -> d["y"].data[2] = 2.5, "values/y"),
            "a measured point made NaN" => (d -> d["y"].data[1] = NaN, "values/y"),
            "a measured complex number made partly NaN" => (d -> d["z"].data[1] = complex(1.0, NaN), "values/z"),
            "a complex number's other part" => (d -> d["z"].data[1] = 1 + 2im, "values/z"),
            "an Int value without a mask: every point is measured" => (d -> d["k"].data[3] = 0, "values/k"),
            "a masked point's number" => (d -> d["n"].data[1, 1] = 6, "values/n"),
            "a measured point made unmeasured (mask 1 → 0)" => (d -> d["n"].measured[1, 1] = false, "values/n"),
            "a value removed" => (d -> delete!(d.values, "c"), "values/c"),
            "a value's unit" => (d -> d["y"].unit = "mA", "values/y"),
            "an axis's unit" => (d -> d["x"].unit = "mV", "axes/x"),
            "an axis's coordinates" => (d -> d["x"].data[2] = 2.5, "axes/x"),
            "an axis's elements" => (d -> d["state"].elements = ["g", "f"], "axes/state"),
            "a value's categories" => (d -> d["c"].categories = ["off", "ON"], "values/c"),
            "a transposed square value" => (d -> begin
                delete!(d.values, "sq"); add_value!(d, "sq", [1.0 3.0; 2.0 4.0], ["b", "a"])
            end, "values/sq"),
        ]
        for (what, (change!, key)) in cases
            p, d = fresh()
            change!(d)
            msg = refused(p, d)
            @test occursin("($key)", msg) || error("$what: $msg")
            @test LBD.save(p, d; overwrite=true) == p           # on purpose: done, and noted
            e = LBD.load(p).edited
            @test length(e) == 1 && e[1]["changed"] == [key] || error("$what: $e")
        end
        p, d = fresh()                                    # an axis and the values on it removed
        delete!(d.axes, "state"); delete!(d.values, "n")
        @test occursin("(axes/state; values/n)", refused(p, d))
    end

    @testset "axis groups: order and parents" begin
        p, d = fresh(group_case4(true))
        @test allowed(p, d)
        d.axes["C"].parent[[1, 2]] = d.axes["C"].parent[[2, 1]]
        @test occursin("axes/ABC", refused(p, d))
        two(order) = begin
            g = Dataset("groups")
            add_group!(g, "G")
            for a in order
                add_axis!(g, a; group="G")
            end
            add_value!(g, "v"; axes="G")
            write!(g, Dict(order[1] => 1.0, order[2] => 2.0); v=1.0)
            g
        end
        q, _ = fresh(two(["A", "B"]))
        @test occursin("axes/G", refused(q, two(["B", "A"])))
    end

    @testset "masks: all ones and none are the same; an unmeasured point is free" begin
        p, d = fresh()
        h5open(p, "r+") do f                             # an all-ones mask, as another writer may keep it
            f["measured"]["k"] = UInt8[1, 1, 1, 1]
        end
        d = LBD.load(p)
        d.title = "again"
        @test allowed(p, d)                               # written without the mask: the same data
        h5open(p, "r+") do f                             # k[2] not measured
            f["measured"]["k"] = UInt8[1, 0, 1, 1]
        end
        d = LBD.load(p)
        d["k"].data[2] = 22
        d["k"].measured[2] = true
        @test allowed(p, d)
        d["k"].data[2] = 23                              # now it is measured
        @test occursin("(values/k)", refused(p, d))
    end

    @testset "an old-form file resaved with only its title changed" begin
        p = joinpath(dir, "old_form.lbd")
        d = Dataset("old")
        add_axis!(d, "amp", range(0, 0.5, length=4))
        add_value!(d, "bloch", reshape(collect(1.0:12.0), 4, 3), "amp"; shape=(3,), elements=["x", "y", "z"])
        LBD.save(p, d)
        h5open(p, "r+") do f                               # as LBD 1.2 – 2.1 wrote it
            delete_attribute(f, "lbd_version"); write_attribute(f, "lbd_version", "2.1")
            ds = f["values/bloch"]
            for a in ("point_shape", "point_elements", "axes")
                delete_attribute(ds, a)
            end
            write_attribute(ds, "axes", "amp,bloch_dim1")
            f["axes"]["bloch_dim1"] = Int64[0, 1, 2]
            ax = f["axes"]["bloch_dim1"]
            write_attribute(ax, "unit", ""); write_attribute(ax, "label", "bloch")
            write_attribute(ax, "role", "point"); write_attribute(ax, "elements", ["x", "y", "z"])
        end
        r = LBD.load(p)
        r.title = "renamed"
        @test allowed(p, r)
        @test h5open(f -> read_attribute(f, "lbd_version"), p) == "3.0"
    end

    @testset "another file under the name" begin
        p, _ = fresh(make_sweep())
        msg = refused(p, wo_base())
        @test occursin("(axes/freq; axes/power; values/S21; values/mag)", msg)
        @test LBD.save(p, wo_base(); overwrite=true) == p
        @test LBD.load(p).edited[1]["changed"] == ["axes/freq", "axes/power", "values/S21", "values/mag"]
    end

    @testset "an existing file that can't be read" begin
        p = joinpath(dir, "text.lbd")
        write(p, "not an LBD file")
        msg = refused(p, wo_base())
        @test startswith(msg, "text.lbd exists and can't be read as an LBD file (") &&
              endswith(msg, "); LBD.save(\"text.lbd\", d; overwrite=true) replaces it")
        @test LBD.save(p, wo_base(); overwrite=true) == p && !has_edited(p)
        q = joinpath(dir, "other.h5.lbd")
        h5open(f -> (f["data"] = [1, 2, 3]), q, "w")             # HDF5, not LBD
        @test occursin("can't be read as an LBD file (other.h5.lbd is not an LBD file", refused(q, wo_base()))
        # HDF5's "open for writing" mark: recover repairs it, or overwrite replaces it
        w = LBD.Writer(joinpath(dir, "src.lbd"); flush_every=60)   # HDF5 1.10's format: its superblock holds the mark
        add_axis!(w, "x", 1:3)
        add_value!(w, "y"; axes="x")
        write!(w; x=1, y=1.5)
        src = close(w)
        m = joinpath(dir, "marked.lbd")
        h5open(_ -> cp(src, m; force=true), src, "r+")
        @test LBD.marked(m)
        msg = refused(m, wo_base())
        @test occursin("HDF5 still marks it as open for writing", msg) && occursin("LBD.recover(\"$m\") repairs it", msg) &&
              occursin("LBD.save(\"marked.lbd\", d; overwrite=true) replaces it", msg)
        @test LBD.save(m, wo_base(); overwrite=true) == m && !LBD.marked(m)
        if Sys.iswindows()                               # held by another program: today's words
            h, _ = fresh()
            script = "\$f = [IO.File]::Open('$h', 'Open', 'Read', 'None'); [Console]::Out.WriteLine('held'); Start-Sleep 60"
            holder = Base.open(`powershell -NoProfile -Command $script`)
            try
                @test readline(holder) == "held"
                e = try LBD.save(h, wo_base()); nothing catch x; x end
                msg = e isa LBDError ? e.msg : repr(e)
                @test startswith(msg, "couldn't write $(basename(h)): it is open in ") &&
                      endswith(msg, "; close it there and save again.")
            finally
                kill(holder)
            end
        end
    end

    @testset "edited: written, kept, copied, capped, read-only" begin
        p, d = fresh()
        @test isempty(d.edited)
        d["y"].data[1] = 7.0
        LBD.save(p, d; overwrite=true)
        @test length(d.edited) == 1                       # the dataset holds the file's list
        e = d.edited[1]
        @test collect(keys(e)) == ["when", "by", "changed"] && e["by"] == "julia lbd $(LBD.version().package)"
        @test occursin(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$", e["when"]) && e["changed"] == ["values/y"]
        text = h5open(f -> attr_string(f, "edited"), p)
        @test LBD.JSON3.read(text)[1]["changed"] == ["values/y"]
        r = LBD.load(p)
        @test r.edited == d.edited
        r.title = "kept"
        LBD.save(p, r)                                    # nothing measured changes: kept as it is
        @test LBD.load(p).edited == d.edited
        q = joinpath(dir, "copy of it.lbd")
        LBD.save(q, r)                                    # to another name: copied
        @test LBD.load(q).edited == d.edited
        r["y"].data[2] = 8.0
        LBD.save(p, r; overwrite=true)
        @test length(LBD.load(p).edited) == 2 && length(LBD.load(q).edited) == 1
        @test_throws LBDError (r.edited = Any[])
        # capped: the first 10 and the last 40, {"more": n} between them, n counting all left out
        list = Any[]
        for k in 1:60
            list = LBD.with_edit(list, ["values/v$k"])
        end
        @test length(list) == 51 && list[11] == Dict("more" => 10)
        @test [x["changed"][1] for x in list[[1, 10, 12, 51]]] == ["values/v1", "values/v10", "values/v21", "values/v60"]
        list = LBD.with_edit(list, ["values/v61"])
        @test length(list) == 51 && list[11]["more"] == 11 && list[12]["changed"] == ["values/v22"]
        @test length(LBD.JSON3.write(list)) < 64_000
        h5open(p, "r+") do f                             # a file's list is what the next save adds to
            delete_attribute(f, "edited"); LBD.write_str_attr(f, "edited", LBD.JSON3.write(list))
        end
        s = LBD.load(p)
        s["y"].data[1] = 1.0
        LBD.save(p, s; overwrite=true)
        e = LBD.load(p).edited
        @test length(e) == 51 && e[11]["more"] == 12 && e[end]["changed"] == ["values/y"]
        h5open(p, "r+") do f                             # not a list: said, and ignored
            delete_attribute(f, "edited"); LBD.write_str_attr(f, "edited", "{oops")
        end
        @test isempty((@test_logs (:warn, r"attribute \"edited\".*isn't a JSON list") LBD.load(p)).edited)
    end

    @testset "dry_run: a changed structure is a problem" begin
        p, d = fresh()
        d["x"].unit = "mV"
        r = LBD.save(p, d; dry_run=true)
        @test [x.where for x in r.problems] == ["path"] && occursin("(axes/x)", r.problems[1].what)
        @test isempty(LBD.save(p, d; dry_run=true, overwrite=true).problems)
        d["x"].unit = "V"
        d["y"].data[1] = 5.0                              # data: found by the save itself, not the cheap check
        @test isempty(LBD.save(p, d; dry_run=true).problems)
        t = joinpath(dir, "dry.lbd")
        write(t, "text")
        @test occursin("can't be read as an LBD file", only(LBD.save(t, d; dry_run=true).problems).what)
    end

    @testset "r+: filling is free, changing needs overwrite=true, noted at the first change" begin
        p, _ = fresh()
        before = read(p)
        LBD.open(p; mode="r+") do r
            write!(r; x=3, y=3.0)                         # never measured
            r["z"].data[3] = 1 + 1im
            write!(r; state=2, x=4, n=9)                  # mask 0 → 1
            msg = try write!(r; x=1, y=1.5); "" catch e; e.msg end
            @test msg == "$(basename(p)): this write would change measured points of values/y. Open it with " *
                         "LBD.open(\"$(basename(p))\"; mode=\"r+\", overwrite=true) to change measured data, or " *
                         "write only into points not measured yet"
            @test_throws LBDError (r["y"].data[1:2] = [1.0, 2.5])        # direct assignment too
            @test_throws LBDError (r["n"].measured[1, 1] = false)       # measured made unmeasured
            @test_throws LBDError (r["k"].data[1] = 0)
            @test r["y"].data[1:2] == [1.0, 2.0] && r["n"].measured[1, 1] && isempty(r.edited)
            r["y"].data[1:2] = [1.0, 2.0]                 # the same numbers: no change
        end
        r = LBD.load(p)
        @test r["y"].data == [1.0, 2.0, 3.0, 4.0] && r["n"].data[2, 4] == 9 && isempty(r.edited) && !has_edited(p)
        @test_throws LBDError LBD.open(p; overwrite=true)              # overwrite is for r+
        LBD.open(p; mode="r+", overwrite=true) do r
            write!(r; x=1, y=1.5)
            @test length(r.edited) == 1 && r.edited[1]["changed"] == ["values/y"]
            r["z"].data[1] = 0im
            r["y"].data[2] = 2.5
            r["n"].measured[1, 1] = false
            @test length(r.edited) == 1 && r.edited[1]["changed"] == ["values/y", "values/z", "values/n"]
        end
        r = LBD.load(p)
        @test r["y"].data[1:2] == [1.5, 2.5] && r["z"].data[1] == 0 && !r["n"].measured[1, 1]
        @test length(r.edited) == 1 && r.edited[1]["changed"] == ["values/y", "values/z", "values/n"]
        LBD.open(p; mode="r+", overwrite=true) do r       # a second session: a second entry
            r["k"].data[1] = 0
        end
        @test [x["changed"] for x in LBD.load(p).edited] == [["values/y", "values/z", "values/n"], ["values/k"]]
        LBD.open(p; mode="r+", overwrite=true) do r       # no change: no entry
            r["k"].data[1] = 0
        end
        @test length(LBD.load(p).edited) == 2
        @test read(p) != before
    end
end
