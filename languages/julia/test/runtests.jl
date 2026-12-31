using LBD
using HDF5
using Test
using Dates
using Random

attr_string(obj, key) = String(read_attribute(obj, key))

function make_sweep()
    f = collect(range(4e9, 8e9, 41))
    p = collect(-40.0:4:0)
    s21 = exp.(1im .* (p * f') .* 1e-10)          # size (11, 41) = (power, freq)
    d = LBD.Dataset("Resonator power sweep"; description="test")
    add_axis!(d, "power", p; unit="dBm", label="Power")
    add_axis!(d, "freq", f; unit="Hz", label="Frequency")
    add_value!(d, "S21", s21, ["power", "freq"])
    add_value!(d, "mag", abs.(s21), "power,freq"; label="|S21|")
    return d
end

@testset "LBD.jl" begin
    dir = mktempdir()

    @testset "round trip" begin
        d = make_sweep()
        p = LBD.save(joinpath(dir, "sweep.lbd"), d)
        r = LBD.load(p)
        @test r.title == "Resonator power sweep"
        @test r.description == "test"
        @test r.writer == "julia lbd $(LBD.version().package)"
        @test r["power"].data == d["power"].data
        @test r["freq"].unit == "Hz"
        @test r["S21"].axes == ["power", "freq"]
        @test size(r["S21"].data) == (11, 41)
        @test eltype(r["S21"].data) == ComplexF64
        @test r["S21"].data == d["S21"].data
        @test r["mag"].label == "|S21|"
    end

    @testset "values and axes are read back by name" begin
        # The format has no order of values or axes: a file lists them by name.
        d = LBD.Dataset()
        add_axis!(d, "zeta_axis", [0.0, 1.0])
        add_axis!(d, "alpha_axis", [0.0, 1.0, 2.0])
        add_value!(d, "zeta", ones(2, 3), ["zeta_axis", "alpha_axis"])
        add_value!(d, "alpha", zeros(2, 3), ["zeta_axis", "alpha_axis"])
        r = LBD.load(LBD.save(joinpath(dir, "order.lbd"), d))
        @test collect(keys(r.values)) == ["alpha", "zeta"]
        @test collect(keys(r.axes)) == ["alpha_axis", "zeta_axis"]
        @test r["alpha"].axes == ["zeta_axis", "alpha_axis"]     # a value's own axes keep their order
    end

    @testset "layout and dimension order on disk" begin
        p = joinpath(dir, "sweep.lbd")
        h5open(p) do f
            # On disk the logical order is (power, freq) = C order, so HDF5.jl sees it reversed.
            @test size(f["values/S21"]) == (41, 11)
            @test HDF5.API.h5t_is_variable_str(HDF5.datatype(attributes(f)["title"]))
            @test read_attribute(f["values/S21"], "axes") == "power,freq"
            t = HDF5.datatype(f["values/S21"])
            @test HDF5.API.h5t_get_class(t) == HDF5.API.H5T_COMPOUND
        end
    end

    @testset "dtypes" begin
        d = LBD.Dataset()
        add_axis!(d, "x", 1:5)
        add_value!(d, "i16", Int16.(1:5), "x")
        add_value!(d, "f32", Float32.(1:5), "x")
        add_value!(d, "c64", ComplexF32.(1:5), "x")
        add_value!(d, "mask", [true, false, true, false, true], "x")
        add_value!(d, "forced", 1:5, "x"; dtype=Float32)
        add_value!(d, "half", Float16.(1:5), "x")
        r = LBD.load(LBD.save(joinpath(dir, "t.lbd"), d))
        @test eltype(r["i16"].data) == Int16
        @test eltype(r["f32"].data) == Float32
        @test eltype(r["c64"].data) == ComplexF32
        @test r["mask"].data == [true, false, true, false, true]
        @test eltype(r["mask"].data) == Bool
        @test eltype(r["forced"].data) == Float32
        @test eltype(r["half"].data) == Float32
    end

    @testset "scalar value" begin
        d = LBD.Dataset()
        add_value!(d, "fit_Q", 12345.6)
        r = LBD.load(LBD.save(joinpath(dir, "s.lbd"), d))
        @test r["fit_Q"].axes == String[]
        @test r["fit_Q"].data ≈ 12345.6
    end

    @testset "3-D order" begin
        d = LBD.Dataset()
        add_axis!(d, "a", 1:2); add_axis!(d, "b", 1:3); add_axis!(d, "c", 1:4)
        A = reshape(collect(1.0:24), 2, 3, 4)
        add_value!(d, "A", A, ["a", "b", "c"])
        r = LBD.load(LBD.save(joinpath(dir, "3d.lbd"), d))
        @test r["A"].data == A
        @test r["A"].shape == (2, 3, 4)
    end

    @testset "meta" begin
        d = LBD.Dataset()
        d.meta["T_mK"] = 12
        d.meta["sample"] = "R7 – chip 3"
        d.meta["gain"] = 1.5
        d.meta["flag"] = true
        d.meta["z"] = 1 + 2im
        d.meta["vec"] = [1.0, 2.0, 3.0]
        d.meta["mat"] = [0.0 1 2; 3 4 5]
        d.meta["names"] = ["a", "b"]
        d.meta["vna"] = Dict("ifbw_Hz" => 1000.0, "averages" => 4, "port" => Dict("n" => 2))
        m = LBD.load(LBD.save(joinpath(dir, "m.lbd"), d)).meta
        @test m["T_mK"] == 12
        @test m["sample"] == "R7 – chip 3"
        @test m["gain"] == 1.5
        @test m["flag"] == 1
        @test m["z"] == 1 + 2im
        @test m["vec"] == [1.0, 2.0, 3.0]
        @test m["mat"] == [0.0 1 2; 3 4 5]
        @test m["names"] == ["a", "b"]
        @test m["vna"]["averages"] == 4
        @test m["vna"]["port"]["n"] == 2
    end

    @testset "plot and style" begin
        d = make_sweep()
        d.plot = Dict{String,Any}("kind" => "heatmap", "values" => ["S21"], "complex" => "db")
        d.style = Dict{String,Any}("rcparams" => Dict{String,Any}("font.size" => 9))
        d.style_name = "thesis"
        d.matplotlib = "3.10.1"
        # set by a program: this LBD's view and style versions first (spec §1.5)
        @test first(keys(d.plot)) == "lbd_view" && d.plot["lbd_view"] == 2
        @test first(keys(d.style)) == "lbd_style" && d.style["lbd_style"] == 4
        p = LBD.save(joinpath(dir, "p.lbd"), d)
        h5open(p) do f
            @test startswith(attr_string(f["plot"], "spec"), """{"lbd_view":2,""")
            @test startswith(attr_string(f["plot"], "style"), """{"lbd_style":4,""")
        end
        r = LBD.load(p)
        @test r.plot["kind"] == "heatmap"
        @test r.plot["values"] == ["S21"]
        @test r.style["rcparams"]["font.size"] == 9
        @test r.style_name == "thesis"
        @test r.matplotlib == "3.10.1"            # kept as is through a Julia save
        @test LBD.load(LBD.save(joinpath(dir, "p2.lbd"), r)).matplotlib == "3.10.1"
        # a version given is kept; a view of an older version is not written
        d.style = Dict{String,Any}("lbd_style" => 5)
        @test d.style["lbd_style"] == 5
        @test_throws LBDError (d.plot = Dict{String,Any}("lbd_view" => 1, "kind" => "curve"))
        @test_throws LBDError (d.plot = Dict{String,Any}("lbd_view" => "2"))
    end

    @testset "the view keys of the places added later (plan 30, 0f)" begin
        d = make_sweep()
        d.plot = Dict{String,Any}("kind" => "curve",
            "drawings" => Any[Dict{String,Any}("type" => "mark", "options" => Dict{String,Any}("x" => 1))],
            "lbd" => Dict{String,Any}("curve" => Dict{String,Any}(
                "plugins" => Dict{String,Any}("someone" => Dict{String,Any}("on" => true)),
                "axis_formats" => Dict{String,Any}("x" => "number"))))
        r = LBD.load(LBD.save(joinpath(dir, "places.lbd"), d))
        @test r.plot["drawings"][1]["type"] == "mark" && r.plot["drawings"][1]["options"]["x"] == 1
        @test r.plot["lbd"]["curve"]["plugins"]["someone"]["on"] == true
        @test r.plot["lbd"]["curve"]["axis_formats"]["x"] == "number"
    end

    @testset "a view and style of an older LBD: kept, not read (spec §1.5)" begin
        spec = """{"kind": "curve", "values": ["S21"], "curves": [{"color": "red"}]}"""
        style = """{"lbd_style": 3, "figure": {"width_mm": 120}}"""
        base = """{"figure": {"width_mm": 85}}"""
        p = joinpath(dir, "older.lbd")
        d = make_sweep()
        d.style_name = "thesis"
        LBD.save(p, d)
        h5open(p, "r+") do f
            g = f["plot"]
            write_attribute(g, "spec", spec)
            write_attribute(g, "style", style)
            write_attribute(g, "style_base", base)
        end
        r = @test_logs((:warn, r"older\.lbd: its saved view was made by an older LBD \(no view version; this LBD reads version 2\) and is not read"),
                       (:warn, r"its own style changes \(/plot style\) were made by an older LBD \(style version 3;"),
                       (:warn, r"its complete style \(/plot style_base\) .* the style named by style_name \(\"thesis\"\)"),
                       LBD.load(p))
        @test r.plot === nothing && r.style === nothing && r.style_base === nothing
        @test r.plot_older && r.style_older && r.style_base_older        # said by a flag too
        @test r.style_name == "thesis"
        q = LBD.save(joinpath(dir, "older2.lbd"), r)                   # written back unchanged
        h5open(q) do f
            @test attr_string(f["plot"], "spec") == spec
            @test attr_string(f["plot"], "style") == style
            @test attr_string(f["plot"], "style_base") == base
        end
        o = @test_logs (:warn,) (:warn,) (:warn,) LBD.open(p; mode="r+")   # in place: the same
        o.title = "renamed"
        LBD.save(o)
        close(o)
        h5open(p) do f
            @test attr_string(f["plot"], "spec") == spec
        end
        # a new view replaces the older one whole; removing the style removes the older one
        r.plot = Dict{String,Any}("kind" => "heatmap", "values" => ["S21"])
        r.style = nothing
        @test !r.plot_older && !r.style_older && r.style_base_older
        q = LBD.save(joinpath(dir, "older3.lbd"), r)
        h5open(q) do f
            @test attr_string(f["plot"], "spec") == """{"lbd_view":2,"kind":"heatmap","values":["S21"]}"""
            @test !haskey(attributes(f["plot"]), "style")
            @test attr_string(f["plot"], "style_base") == base             # not set: still kept
        end
        r2 = @test_logs (:warn, r"/plot style_base") LBD.load(q)     # only the older complete style is left
        @test r2.plot["kind"] == "heatmap"
    end

    @testset "saved view kept exactly (plan 20.17)" begin
        # A saved view written by another language: dotted keys, one-item lists, a key this LBD
        # doesn't know, an unknown /plot attribute. Read and saved again: the same JSON, keys
        # in the same order (matplotlib applies some settings in order).
        spec = """{"lbd_view": 2, "values": ["signal"], "kind": "curve", "zzz": {"a": 1}}"""
        style = """{"lbd_style": 4, "quantities": {"S21.db": {"vmin": -20}}, "rcparams": {"xtick.major.pad": 2}}"""
        compact(s) = replace(s, r"\s" => "")
        p = joinpath(dir, "rawplot.lbd")
        d = make_sweep()
        d.style_name = "thesis"
        LBD.save(p, d)
        h5open(p, "r+") do f
            g = f["plot"]
            write_attribute(g, "spec", spec)
            write_attribute(g, "style", style)
            write_attribute(g, "zzz_attr", "kept")
        end
        r = LBD.load(p)
        @test r.plot["values"] == ["signal"]
        @test r.style["quantities"]["S21.db"]["vmin"] == -20
        q = LBD.save(joinpath(dir, "rawplot2.lbd"), r)
        h5open(q) do f
            @test attr_string(f["plot"], "spec") == compact(spec)
            @test attr_string(f["plot"], "style") == compact(style)
            @test attr_string(f["plot"], "zzz_attr") == "kept"
        end
        # changed: only what changed changes
        r.plot["kind"] = "heatmap"
        q = LBD.save(joinpath(dir, "rawplot3.lbd"), r)
        h5open(q) do f
            @test attr_string(f["plot"], "spec") == """{"lbd_view":2,"values":["signal"],"kind":"heatmap","zzz":{"a":1}}"""
        end
        # saved in place (LBD.open): the same
        o = LBD.open(p; mode="r+")
        o.title = "renamed"
        LBD.save(o)
        close(o)
        h5open(p) do f
            @test attr_string(f["plot"], "spec") == compact(spec)
            @test attr_string(f["plot"], "zzz_attr") == "kept"
        end
    end

    @testset "a view's names: unknown ones refused when set, kept when read (plan 29 item 7)" begin
        # The user's case: the title, the y label and lines set at the top of the view; in view 2
        # they are axes.title, axes.ylabel and calls. The same words as Python's.
        users = "'annotations', 'title' (did you mean 'axes.title'?), 'y_label' (did you mean 'axes.ylabel'?)"
        d = make_sweep()
        err = try
            d.plot = Dict("kind" => "curve", "title" => "T", "y_label" => "Y", "annotations" => [Dict("method" => "axvline")])
            nothing
        catch e
            e
        end
        @test err isa LBDError
        @test occursin("plot: unknown plot setting(s) $users; a view's names are lbd_view, kind, values,", err.msg)
        @test occursin("(see Plot settings)", err.msg)
        @test d.plot === nothing                                      # nothing was set
        @test_throws LBDError (d.plot = Dict(:colour => "z"))         # Symbol keys too
        @test occursin("'colour' (did you mean 'color'?)",
                       try; d.plot = Dict("colour" => "z"); ""; catch e; e.msg; end)
        @test LBD.view_name_hint("x_label") == "axes.xlabel"
        @test LBD.view_name_hint("xlim") == "axes.xlim"
        @test LBD.view_name_hint("clim") == "mappable.clim"
        @test LBD.view_name_hint("annotations") === nothing
        @test LBD.view_name_hint("legend") === nothing
        @test LBD.view_name_hint("q"^300) === nothing
        d.plot = Dict("kind" => "curve", "axes" => Dict("title" => "T", "ylabel" => "Y"))   # where they belong

        # written by a program (HDF5 directly here), read: said in Python's words, kept
        spec = """{"lbd_view": 2, "kind": "curve", "title": "T", "y_label": "Y", "annotations": []}"""
        p = LBD.save(joinpath(dir, "unknownnames.lbd"), make_sweep())
        h5open(f -> (create_group(f, "plot"); write_attribute(f["plot"], "spec", spec)), p, "r+")
        words = "unknownnames.lbd: the saved view has setting(s) this LBD doesn't know: $users. They are kept in " *
                "the file but not used. If a program wrote them, see Plot settings for the names LBD reads; if a " *
                "newer LBD wrote them, update LBD."
        r = @test_logs (:warn, words) LBD.load(p)
        q = LBD.save(joinpath(dir, "unknownnames2.lbd"), r)
        @test h5open(f -> attr_string(f["plot"], "spec"), q) == replace(spec, " " => "")
        # read, changed and set again: the names read with it are kept (not the program's to fix)
        v = copy(r.plot); v["kind"] = "heatmap"
        r.plot = v
        @test r.plot["title"] == "T"
        v = copy(r.plot); v["title"] = "changed"                       # but not changed ones
        @test_throws LBDError (r.plot = v)
    end

    @testset "info, partial load, compression" begin
        p = joinpath(dir, "sweep.lbd")
        i = LBD.info(p)
        @test i["S21"].data === nothing
        @test i["S21"].shape == (11, 41)
        @test i["S21"].dtype == "complex128"
        part = LBD.load(p; values=["mag"])
        @test part["mag"].data !== nothing && part["S21"].data === nothing
        @test_throws KeyError LBD.load(p; values=["nope"])

        d = LBD.Dataset()
        add_axis!(d, "x", 1:100); add_axis!(d, "y", 1:200)
        add_value!(d, "z", zeros(100, 200), ["x", "y"])
        pc = LBD.save(joinpath(dir, "c.lbd"), d; compression=true)
        @test LBD.load(pc)["z"].data == zeros(100, 200)
    end

    @testset "validation" begin
        d = LBD.Dataset()
        add_axis!(d, "x", [1.0, 2.0])
        @test_throws LBDError add_axis!(d, "1bad", [1, 2])
        @test_throws LBDError add_axis!(d, "x2", [1 2; 3 4])
        @test_throws LBDError add_value!(d, "v", [1, 2, 3], "x")
        @test_throws LBDError add_value!(d, "v", [1, 2], "nope")
        @test_throws LBDError add_value!(d, "x", [1, 2], "x")
        @test_throws LBDError add_value!(d, "v", ["a", "b"], "x")
        @test_throws LBDError add_value!(d, "v", [1im, 2im], "x"; dtype=Float64)
        d.meta["bad"] = nothing                     # left out, with a warning; the rest saved
        @test_logs (:warn, r"without meta/bad") LBD.save(joinpath(dir, "bad.lbd"), d)
        @test !haskey(LBD.load(joinpath(dir, "bad.lbd")).meta, "bad")
    end

    @testset "numbers that don't fit their dtype are refused" begin
        d = LBD.Dataset()
        add_axis!(d, "x", [1.0, 2.0])
        for (numbers, dtype) in ([1.5, 2] => Int32, [NaN, 2] => Int32, [300, 2] => Int8, [-1, 2] => UInt16,
                                 [2.0^63, 0] => Int64, [2, 0] => Bool, [1e300, 0] => Float32, [1e300im, 0] => ComplexF32)
            @test_throws LBDError add_value!(d, "v", numbers, "x"; dtype=dtype)
        end
        add_value!(d, "edge", [127.0, -128.0], "x"; dtype=Int8)
        @test d["edge"].data == Int8[127, -128]
        add_value!(d, "inf", [Inf, NaN], "x"; dtype=Float32)
        @test isequal(d["inf"].data, Float32[Inf, NaN])
    end

    @testset "created: filled at the first save, kept after, can be set" begin
        d = Dataset("t")
        add_axis!(d, "x", [1.0, 2.0])
        add_value!(d, "y", [1.0, 2.0], ["x"])
        f = joinpath(dir, "created.lbd")
        @test d.created === nothing
        LBD.save(f, d)
        first = d.created
        r = LBD.load(f)
        @test r.created == first
        r.description = "edited later"
        LBD.save(f, r)
        @test LBD.load(f).created == first                       # saved again: kept
        d2 = Dataset("t"; created="2025-03-01T23:30:00+08:00")
        add_axis!(d2, "x", [1.0, 2.0])
        add_value!(d2, "y", [1.0, 2.0], ["x"])
        LBD.save(f, d2)
        @test LBD.load(f).created == "2025-03-01T23:30:00+08:00"
        d2.created = "2024-06-01T12:00:00"                        # no offset: this computer's
        LBD.save(f, d2)
        @test startswith(LBD.load(f).created, "2024-06-01T12:00:00") && length(LBD.load(f).created) == 25
        d2.created = DateTime(2024, 1, 2, 3, 4, 5)
        LBD.save(f, d2)
        @test startswith(LBD.load(f).created, "2024-01-02T03:04:05")
        for bad in ("yesterday", "2025-03-01", "2025-13-01T00:00:00+00:00")
            @test_throws LBDError Dataset("t"; created=bad)
        end
        @test_throws LBDError Dataset("t"; created=20250301)
    end

    @testset "id: made at the first save, kept, new when saved elsewhere" begin
        V7 = r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
        u = LBD.uuid7()
        @test occursin(V7, u)
        ms = parse(Int, replace(u[1:13], "-" => ""); base=16)          # the time field: now
        @test abs(ms / 1000 - Dates.datetime2unix(Dates.now(Dates.UTC))) < 5
        @test length(Set(LBD.uuid7() for _ in 1:10_000)) == 10_000

        mk() = (d = Dataset("t"); add_axis!(d, "x", [1.0, 2.0]); add_value!(d, "y", [1.0, 2.0], ["x"]); d)
        a, b = joinpath(dir, "id_a.lbd"), joinpath(dir, "id_b.lbd")
        d = mk()
        @test d.id === nothing
        LBD.save(a, d)
        first = d.id
        @test occursin(V7, first) && d.parent_id === nothing
        r = LBD.load(a)
        @test r.id == first && r.parent_id === nothing
        r.description = "edited"
        LBD.save(a, r)                                                  # the same file: kept
        @test LBD.load(a).id == first
        LBD.save(b, r)                                                  # another file: new, made from it
        rb = LBD.load(b)
        @test rb.id != first && rb.parent_id == first && r.id == rb.id
        new_id!(r)
        @test r.parent_id == rb.id && r.id != rb.id

        # seeded generators don't make ids repeat
        ids = String[]
        for _ in 1:2
            Random.seed!(0)
            d = mk()
            LBD.save(joinpath(dir, "seeded.lbd"), d)
            push!(ids, d.id)
        end
        @test ids[1] != ids[2]
        # made at once on several threads: all different
        if Threads.nthreads() > 1
            got = Vector{String}(undef, 4000)
            Threads.@threads for i in 1:4000
                got[i] = LBD.uuid7()
            end
            @test length(Set(got)) == 4000
        end

        # a malformed id: a warning, ignored, and saving gives a new one
        h5open(a, "r+") do f
            HDF5.delete_attribute(f, "id")
            attributes(f)["id"] = "not-an-id"
        end
        bad = @test_logs (:warn, r"not a valid id") LBD.load(a)
        @test bad.id === nothing
        LBD.save(a, bad)
        @test occursin(V7, LBD.load(a).id)
    end

    @testset "versions" begin
        p = joinpath(dir, "v.lbd")
        LBD.save(p, make_sweep())
        h5open(p, "r+") do f
            delete_attribute(f, "lbd_version")
            write_attribute(f, "lbd_version", "1.7")
        end
        @test_logs (:warn, r"newer") LBD.load(p)
        h5open(p, "r+") do f
            delete_attribute(f, "lbd_version")
            write_attribute(f, "lbd_version", "2.0")
        end
        @test_logs LBD.load(p)                      # 2.0 is known: no warning
        h5open(p, "r+") do f
            delete_attribute(f, "lbd_version")
            write_attribute(f, "lbd_version", "2.1")
        end
        @test_logs LBD.load(p)                      # 2.1 (labels) is known too
        h5open(p, "r+") do f
            delete_attribute(f, "lbd_version")
            write_attribute(f, "lbd_version", "2.2")
        end
        @test_logs LBD.load(p)                      # 2.2 (categories) is known too
        h5open(p, "r+") do f
            delete_attribute(f, "lbd_version")
            write_attribute(f, "lbd_version", "2.3")
        end
        @test_logs (:warn, r"newer than 2.2") LBD.load(p)
        h5open(p, "r+") do f
            delete_attribute(f, "lbd_version")
            write_attribute(f, "lbd_version", "3.0")
        end
        @test_logs LBD.load(p)                      # 3.0 (data points on the value) is known
        h5open(p, "r+") do f
            delete_attribute(f, "lbd_version")
            write_attribute(f, "lbd_version", "4.0")
        end
        @test_throws LBDVersionError LBD.load(p)
        @test LBD.version().lbd_version == "3.0"
    end

    @testset "robust reading" begin
        p = joinpath(dir, "robust.lbd")
        LBD.save(p, make_sweep())
        # one name, not its characters
        r = LBD.load(p; values="S21")
        @test r["S21"].data !== nothing
        @test_throws ArgumentError LBD.load(p; values=[1, 2])
        # a dataset inside /meta and a saved view that isn't a JSON object
        h5open(p, "r+") do f
            f["meta"]["table"] = [1, 2, 3]
            g = create_group(f, "plot")
            write_attribute(g, "spec", "[1, 2]")
        end
        r = @test_logs (:warn, r"/meta/table is a dataset") (:warn, r"must be a JSON object") match_mode=:any LBD.load(p)
        @test r.plot === nothing
        # an HDF5 type LBD doesn't support
        q = joinpath(dir, "strings.lbd")
        LBD.save(q, make_sweep())
        h5open(q, "r+") do f
            f["values"]["names"] = ["a", "b"]
            write_attribute(f["values"]["names"], "axes", "x")
        end
        @test_throws LBDError LBD.load(q)
    end

    @testset "elements of an axis (format 1.2)" begin
        p = joinpath(dir, "elements.lbd")
        d = Dataset("elements")
        add_axis!(d, "state"; elements=["ground", "excited"], label="Prepared state")
        add_axis!(d, "device", [1, 2, 5]; elements=["Q1", "état 1", "量子"])
        add_axis!(d, "one", [7]; elements=["only"])
        add_axis!(d, "t", range(0, 1, length=3))
        add_value!(d, "I", zeros(2, 3), ["state", "t"])
        LBD.save(p, d)
        r = LBD.load(p)
        @test r["state"].elements == ["ground", "excited"]
        @test r["state"].data == [0, 1]
        @test r["device"].elements == ["Q1", "état 1", "量子"]
        @test r["one"].elements == ["only"]
        @test r["t"].elements === nothing
        @test r.lbd_version == "1.2"
        @test_throws LBDError add_axis!(d, "x", [0, 1]; elements=["a", "b", "c"])
        @test_throws LBDError add_axis!(d, "y")
    end

    @testset "the shape of a data point (format 3.0)" begin
        p = joinpath(dir, "shape.lbd")
        d = Dataset("shape")
        add_axis!(d, "amp", range(0, 0.5, length=4); unit="V")
        b = reshape(collect(1.0:12.0), 4, 3)
        v = add_value!(d, "bloch", b, "amp"; shape=(3,), elements=["x", "y", "z"])
        @test v.axes == ["amp"] && v.point_shape == (3,) && v.dims == Tuple[("amp",)]
        @test !haskey(d.axes, "bloch_dim1")                 # a data point isn't a sweep axis
        add_value!(d, "cov", zeros(4, 2, 2), "amp"; shape=(2, 2), elements=[["I", "Q"], nothing],
                   point_labels=["row", "column"])
        LBD.save(p, d)
        r = LBD.load(p)
        @test r["bloch"].data == b
        @test r["bloch"].axes == ["amp"] && collect(keys(r.axes)) == ["amp"]
        @test LBD.point_shape(r["bloch"]) == (3,)
        h5open(p) do f                                     # on the value; only swept axes are axes
            @test read_attribute(f, "lbd_version") == "3.0" && keys(f["axes"]) == ["amp"]
            @test read_attribute(f["values/bloch"], "axes") == "amp"
            @test read_attribute(f["values/bloch"], "point_shape") == [3]
            @test read_attribute(f["values/bloch"], "point_elements") == "[[\"x\",\"y\",\"z\"]]"
        end
        @test r["cov"].point_labels == Any["row", "column"] && r["bloch"].point_labels == Any[nothing]
        @test_throws LBDError add_value!(d, "c2", zeros(4, 2, 2), "amp"; shape=(2, 2), point_labels=["row"])
        @test r["bloch"].elements == Any[["x", "y", "z"]]
        @test r["cov"].elements == Any[["I", "Q"], nothing]
        @test LBD.point_shape(LBD.info(p)["cov"]) == (2, 2)
        @test_throws LBDError add_value!(d, "r", zeros(4, 3), "amp")              # the shape must be said
        @test_throws LBDError add_value!(d, "r", zeros(3, 4), "amp"; shape=(3,)) # the axes come first
        @test_throws LBDError add_value!(d, "r", zeros(4, 3), "amp"; shape=(3,), elements=["u", "v"])
    end

    @testset "categories name a value's numbers" begin
        p = joinpath(dir, "categories.lbd")
        d = Dataset("cat")
        add_axis!(d, "shot", collect(0.0:4.0))
        add_value!(d, "state", [0.0, 1.0, 1.0, NaN, 0.0], "shot"; categories=["ground", "excited"])
        LBD.save(p, d)
        r = LBD.load(p)
        @test r["state"].categories == ["ground", "excited"] && r.lbd_version == "1.4"
        @test_throws LBDError add_value!(d, "bad", [0, 2, 1, 0, 0], "shot"; categories=["ground", "excited"])
        @test_throws LBDError add_value!(d, "half", [0, 0.5, 1, 0, 0], "shot"; categories=["ground", "excited"])
    end

    @testset "files of the old form (role \"point\" axes) read as the same data point" begin
        p = joinpath(dir, "old_form.lbd")
        d = Dataset("old")
        add_axis!(d, "amp", range(0, 0.5, length=4))
        b = reshape(collect(1.0:12.0), 4, 3)
        add_value!(d, "bloch", b, "amp"; shape=(3,), elements=["x", "y", "z"])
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
        @test collect(keys(r.axes)) == ["amp"] && r["bloch"].axes == ["amp"]
        @test r["bloch"].point_shape == (3,) && r["bloch"].elements == Any[["x", "y", "z"]] && r["bloch"].data == b
        LBD.save(p, r)                                     # written again: the new form
        @test h5open(f -> (read_attribute(f, "lbd_version"), keys(f["axes"])), p) == ("3.0", ["amp"])
    end

    function make_planned()
        d = LBD.Dataset("planned")
        add_axis!(d, "power", collect(range(-60.0, 0, 4)); unit="dBm")
        add_axis!(d, "freq", collect(range(6e9, 7e9, 5)); unit="Hz")
        add_axis!(d, "state"; elements=["ground", "excited"])
        add_value!(d, "S21"; axes=["power", "freq"], dtype=ComplexF64)
        add_value!(d, "T"; axes="power")
        add_value!(d, "n"; axes=["state", "power"], dtype=Int32)
        return d
    end

    @testset "write!: filling values piece by piece" begin
        d = make_planned()
        @test all(isnan, d["S21"].data) && size(d["S21"].data) == (4, 5)
        @test d["S21"].measured === nothing
        @test d["n"].measured == falses(2, 4)
        write!(d; power=2, S21=(1:5) .* im, T=4.2)           # a trace and a point
        write!(d; power=3, freq=4, S21=1 + 2im)
        write!(d; state="excited", power=4, n=7)
        write!(d, Dict("state" => 1, "power" => 1); n=3)       # names as a Dict
        @test d["S21"].data[2, :] == (1:5) .* im
        @test d["S21"].data[3, 4] == 1 + 2im && isnan(d["S21"].data[3, 1])
        @test d["T"].data[2] == 4.2
        @test d["n"].data[2, 4] == 7 && count(d["n"].measured) == 2
        p = joinpath(dir, "filled.lbd")
        LBD.save(p, d)
        r = LBD.load(p)
        @test r["n"].measured == d["n"].measured
        @test r["T"].measured === nothing
        @test h5open(f -> collect(keys(f["measured"])), p) == ["n"]
        write!(d; n=ones(Int, 2, 4))                         # now everything is measured ...
        @test_throws LBDError LBD.save(p, d)                 # ... and 7 and 3, measured before, changed
        LBD.save(p, d; overwrite=true)
        @test LBD.load(p)["n"].measured === nothing
        # errors, and nothing half written
        @test_throws LBDError write!(d; power=2, S21=ones(4))
        @test_throws LBDError write!(d; power=9, T=1)
        @test_throws LBDError write!(d; power=0, T=1)          # 1-based
        @test_throws LBDError write!(d; freq=1, T=1)
        @test_throws LBDError write!(d; S21=1)
        @test_throws LBDError write!(d; state="mid", power=1, n=1)
        @test_throws LBDError write!(d; state=1, power=1, n=1.5)
        @test_throws LBDError write!(d; power=1, T=1im)
        @test_throws LBDError write!(d; power=1)
        @test_throws LBDError write!(d; nope=1, T=1)
        @test_throws LBDError write!(d, Dict("power" => 1); power=2, T=1)
        @test isnan(d["T"].data[1])
    end

    @testset "write!: a growing axis" begin
        d = LBD.Dataset("log")
        add_axis!(d, "time"; unit="s", grows=true)
        add_axis!(d, "ch", [1, 2])
        add_value!(d, "T"; axes="time")
        add_value!(d, "V"; axes=["time", "ch"])
        add_value!(d, "ok"; axes="time", dtype=Bool)
        @test_throws LBDError add_value!(d, "bad"; axes=["ch", "time"])
        @test_throws LBDError LBD.save(joinpath(dir, "empty.lbd"), d)
        write!(d; time=0.5, T=1, V=[1, 2], ok=true)
        write!(d; time=[1, 1.5], T=[2, 3])
        @test d["time"].data == [0.5, 1, 1.5]
        @test d["T"].data == [1, 2, 3]
        @test all(isnan, d["V"].data[2:3, :])
        @test d["ok"].measured == [true, false, false]
        @test_throws LBDError write!(d; T=1)
        p = joinpath(dir, "log.lbd")
        LBD.save(p, d)
        r = LBD.load(p)
        @test r["time"].data == [0.5, 1, 1.5]
        @test r["ok"].measured == [true, false, false]
    end

    function live_writer(path; kw...)
        w = LBD.Writer(path; title="live", flush_every=60, kw...)
        add_axis!(w, "power", 1:3)
        add_axis!(w, "freq", collect(range(0, 1, 4)))
        add_value!(w, "S21"; axes=["power", "freq"], dtype=ComplexF64)
        add_value!(w, "n"; axes="power", dtype=Int64)
        add_axis!(w, "time"; grows=true)
        add_value!(w, "T"; axes="time")
        return w
    end

    @testset "Writer: writing while measuring" begin
        p = joinpath(dir, "live.lbd")
        w = live_writer(p)
        w.meta["sample"] = "R7"
        write!(w; power=1, S21=(1:4) .+ 1im, n=5)
        write!(w; time=[0, 1], T=[10, 11])
        write!(w; time=2, T=12)
        @test isfile(p * ".writing") && !isfile(p)
        @test writing_status(p * ".writing") == "measuring"
        r = @test_logs (:warn, r"still being written") LBD.load(p * ".writing")
        @test r["S21"].data[1, :] == (1:4) .+ 1im
        @test r["time"].data == [0, 1, 2] && r["T"].data == [10, 11, 12]
        @test_throws LBDError add_axis!(w, "late", [1])
        @test_throws LBDError LBD.Writer(p)
        @test_throws LBDError recover(p * ".writing")
        write!(w; power=2, S21=ones(4), n=6)
        w.description = "changed while measuring"
        out = @test_logs (:warn, r"n not measured everywhere") close(w)
        @test out == p && !isfile(p * ".writing")
        r = LBD.load(p)
        @test r.description == "changed while measuring"
        @test r.meta["sample"] == "R7"
        @test r["S21"].data[2, :] == ones(4)
        @test all(isnan, r["S21"].data[3, :])
        @test r["n"].measured == [true, true, false]
        @test r.id == w.id
        @test_throws LBDError write!(w; power=3, n=1)
    end

    @testset "Writer: an error in the block, recover" begin
        p = joinpath(dir, "stopped.lbd")
        wref = Ref{Any}(nothing)
        @test_logs (:warn, r"stopped with an error") match_mode=:any @test_throws ErrorException LBD.Writer(p; flush_every=60) do w
            wref[] = w
            add_axis!(w, "x", 1:4)
            add_value!(w, "y"; axes="x")
            write!(w; x=1, y=1.0)
            write!(w; x=2, y=2.0)                            # not flushed yet: written on the way out
            error("instrument did not answer")
        end
        @test !isfile(p) && writing_status(p) == "stopped"
        @test recover(p * ".writing") == p
        @test !isfile(p * ".writing")
        r = LBD.load(p)
        @test r.id == wref[].id
        @test r["y"].data[1:2] == [1.0, 2.0] && isnan(r["y"].data[3])
    end

    @testset "Writer: the old name lbd_writer says the new form" begin
        e = try
            lbd_writer(joinpath(dir, "old.lbd")) do w end
            nothing
        catch err
            err
        end
        @test e isa LBDError && occursin("LBD.Writer(path; ...) do w", e.msg)
        @test !isfile(joinpath(dir, "old.lbd.writing"))
    end

    @testset "Writer: stopped early, a name taken, bad metadata" begin
        p = joinpath(dir, "taken.lbd")
        w = live_writer(p)
        write!(w; power=1, n=1)
        w.meta["bad"] = nothing
        @test_throws LBDError close(w)
        @test writing_status(p) == "measuring"
        delete!(w.meta, "bad")
        write(p, "someone else's")
        out = @test_logs (:warn, r"saved as taken \(2\)\.lbd") close(w; stopped=true)
        @test out == joinpath(dir, "taken (2).lbd")
        @test LBD.load(out)["n"].measured == [true, false, false]
        @test read(p, String) == "someone else's"
        @test_throws LBDError LBD.Writer(joinpath(dir, "a.h5"))
        d = LBD.Dataset()
        add_axis!(d, "x", [1])
        add_value!(d, "y", [1.0], "x")
        @test_throws LBDError LBD.save(joinpath(dir, "a.lbd.writing"), d)
    end

    Sys.iswindows() && @testset "a measurement held for a moment when it is finished" begin
        path = joinpath(dir, "briefly.lbd")
        w = LBD.Writer(path; title="t")
        add_axis!(w, "x", [1.0, 2.0])
        add_value!(w, "v"; axes="x", dtype=Float64)
        LBD.write!(w; x=1, v=1.0)
        LBD.write!(w; x=2, v=2.0)
        flush(w)
        flag = joinpath(dir, "holding")
        holder = run(`$(Base.julia_cmd()) --startup-file=no -e "f = open(ARGS[1]); touch(ARGS[2]); sleep(3)" $(w.writing_path) $flag`;
                     wait=false)
        while !isfile(flag) && process_running(holder)
            sleep(0.05)
        end
        @test close(w) == path                       # waited for, not left as a copy and a .writing file
        @test LBD.load(path)["v"].data == [1.0, 2.0] && !ispath(path * ".writing")
        wait(holder)
    end

    @testset "the program holding a file is named; network shares are noticed" begin
        path = joinpath(dir, "held.txt")
        write(path, "x")
        holder = run(`$(Base.julia_cmd()) --startup-file=no -e "f = open(ARGS[1]); println(); sleep(60)" $path`;
                     wait=false)
        try
            named = ""
            for _ in 1:150                               # the other Julia starts in a few seconds
                named = LBD.who_has_open(path)
                isempty(named) || break
                sleep(0.1)
            end
            if Sys.iswindows() || Sys.which("lsof") !== nothing
                @test occursin("ulia", named)            # "Julia Programming Language (process …)" / "julia"
            end
        finally
            kill(holder)
        end
        @test LBD.who_has_open(joinpath(dir, "nobody.txt")) == ""
        @test !LBD.on_network_share(dir)
        Sys.iswindows() && @test LBD.on_network_share("\\\\server\\share\\data")
    end

    @testset "reads Python-written examples" begin
        ex = joinpath(@__DIR__, "..", "..", "..", "examples", "data")
        if isdir(ex)
            r = LBD.load(joinpath(ex, "2026", "resonator", "power_sweep.lbd"))
            @test r["S21"].axes == ["power", "freq"]
            @test size(r["S21"].data) == (length(r["power"]), length(r["freq"]))
            @test r.meta["vna"]["averages"] == 4
            @test r.plot["complex"] == "db"
            t = LBD.load(joinpath(ex, "temperature_map.lbd"))
            @test size(t["temperature"].data) == (81, 121)
        else
            @warn "examples/data not found; make it with: uv run python examples/make_examples.py"
        end
    end
end

# ---- axis groups (format 2.0): the data API's cases --------------------------------

function group_case2()
    # Case 2: group A -> B, B chosen per A (A=1: B=10; A=2: B=10, 20; A=3: B=15, 25, 35)
    d = Dataset("case 2")
    add_group!(d, "AB")
    add_axis!(d, "A"; group="AB"); add_axis!(d, "B"; group="AB")
    add_value!(d, "f"; axes=["A", "B"])
    add_value!(d, "q"; axes="A")
    for (a, bs) in [1 => [10], 2 => [10, 20], 3 => [15, 25, 35]]
        for b in bs
            write!(d; A=a, B=b, f=100a + b)
        end
        write!(d; A=a, q=1.5a)
    end
    return d
end

function group_case4(by_parent)
    # Case 4: group A -> B -> C, B in 0:A-1, C in 0:B-1; f per (A, B), g per (A, B, C)
    d = Dataset("case 4")
    add_group!(d, "ABC")
    for a in ("A", "B", "C")
        add_axis!(d, a; group="ABC")
    end
    add_value!(d, "f"; axes=["A", "B"])
    add_value!(d, "g"; axes="ABC")
    for a in 1:3
        i = by_parent ? write!(d; A=a) : nothing
        for b in 0:a-1
            c = collect(0:b-1)
            if by_parent
                k = write!(d; parent=i, B=b, f=10a + b)
                write!(d; parent=k, C=c, g=100a .+ 10b .+ c)
            else
                write!(d; A=a, B=b, f=10a + b)
                write!(d; A=a, B=b, C=c, g=100a .+ 10b .+ c)
            end
        end
    end
    return d
end

@testset "axis groups" begin
    dir = mktempdir()
    @testset "case 2, built and loaded" begin
        for loaded in (false, true)
            d = group_case2()
            if loaded
                p = joinpath(dir, "case2.lbd")
                LBD.save(p, d)
                d = LBD.load(p)
                @test d.lbd_version == "2.0"
            end
            @test d.groups["AB"].order == ["A", "B"]
            @test d.axes["A"].data == [1, 2, 3]
            @test d.axes["B"].data == [10, 10, 20, 15, 25, 35]
            @test d.axes["B"].parent == [1, 2, 2, 3, 3, 3]          # from 1 in Julia
            @test d.axes["B"].group == "AB"
            f = d["f"]
            @test f.axes == ["A", "B"] && f.dims == Tuple[("A", "B")] && f.shape == (6,)
            @test f.data == [110, 210, 220, 315, 325, 335]
            @test d["q"].dims == Tuple[("A",)]
            c = coords(d, "f")
            @test c["A"] == [1, 2, 2, 3, 3, 3] && c["B"] == [10, 10, 20, 15, 25, 35]
            m = to_dense(d, "f")
            @test m.axes["B"].data == [10, 15, 20, 25, 35] && isempty(m.groups)
            expected = fill(NaN, 3, 5)
            expected[1, 1], expected[2, 1], expected[2, 3] = 110, 210, 220
            expected[3, 2], expected[3, 4], expected[3, 5] = 315, 325, 335
            @test isequal(m["f"].data, expected)
            r = rows(d, "f"; by="A")
            @test first.(r) == [1, 2, 3]
            @test last(r[3]).axes["B"].data == [15, 25, 35] && last(r[3])["f"].data == [315, 325, 335]
        end
    end
    @testset "case 4, by coordinates and by parent" begin
        a, b = group_case4(false), group_case4(true)
        for d in (a, b)
            @test d.axes["B"].data == [0, 0, 1, 0, 1, 2]
            @test d.axes["C"].data == [0, 0, 0, 1] && d.axes["C"].parent == [3, 5, 6, 6]
            @test d["f"].data == [10, 20, 21, 30, 31, 32] && d["g"].data == [210, 310, 320, 321]
        end
        p = joinpath(dir, "case4.lbd")
        LBD.save(p, a)
        h5open(p) do f
            @test read(f["axes/ABC/C._parent"]) == [2, 4, 5, 5]                  # from 0 in the file
            @test read_attribute(f["values/g"], "axes") == "A,B,C"
        end
        r = LBD.load(p)
        g = to_dense(r, "g")
        @test size(g["g"].data) == (2, 2, 2) && g.axes["A"].data == [2, 3]
        byA = rows(r, "g"; by="A")
        row = last(byA[3])
        @test row.groups["ABC"].order == ["B", "C"] && row.axes["C"].parent == [2, 3, 3]
        @test row["g"].data == [310, 320, 321]
        byB = rows(r, "g"; by="B")
        @test first(byB[6]) == (3, 2) && last(byB[6]).axes["C"].data == [0, 1]
        @test size(last(byB[1])["g"].data) == (0,)
    end
    @testset "a group, a fixed axis and a matrix per point" begin
        d = Dataset("case 3 and 5b")
        add_group!(d, "AB")
        add_axis!(d, "A"; group="AB"); add_axis!(d, "B"; group="AB")
        add_axis!(d, "C", [0.1, 0.2, 0.3])
        add_value!(d, "h"; axes=["A", "B", "C"])
        add_value!(d, "cov"; axes=["A", "B"], shape=(2, 2))
        write!(d; A=1, B=[10, 20], h=[1.0 2 3; 4 5 6], cov=ones(2, 2, 2))
        write!(d; A=2, B=10, C=2, h=7.0)
        @test d["h"].dims == Tuple[("A", "B"), ("C",)]
        @test isequal(d["h"].data[3, :], [NaN, 7.0, NaN])
        p = joinpath(dir, "case3.lbd")
        LBD.save(p, d)
        r = LBD.load(p)
        @test isequal(r["h"].data, d["h"].data) && r["cov"].point_shape == (2, 2)
        m = to_dense(r, "h")
        @test size(m["h"].data) == (2, 2, 3) && m["h"].data[1, 2, :] == [4, 5, 6]
    end
    @testset "refusals and near-equal coordinates" begin
        d = group_case2()
        @test_throws LBDError write!(d; B=10, f=1.0)
        @test_throws LBDError write!(d; A=3, f=1.0)
        @test_throws LBDError write!(d; A=NaN, B=1, f=1.0)
        @test_throws LBDError add_value!(d, "x"; axes=["B"])
        @test_throws LBDError to_dense(d, "f"; limit=10)
        @test length(d.axes["B"].data) == 6
        e = Dataset()
        add_group!(e, "AB")
        add_axis!(e, "A"; group="AB"); add_axis!(e, "B"; group="AB")
        add_value!(e, "f"; axes=["A", "B"])
        write!(e; A=0.3, B=1, f=1.0)
        @test_logs (:warn, r"new point next to") write!(e; A=0.1 + 0.2, B=2, f=2.0)
        @test_logs (:warn, r"differ only by rounding") to_dense(e, "f")
        @test size(to_dense(e, "f"; round=9)["f"].data) == (1, 2)
        @test to_dense(e, "f"; rtol=1e-9)["f"].data == [1.0 2.0]
    end
    @testset "LBD.Writer with a group" begin
        p = joinpath(dir, "live_group.lbd")
        LBD.Writer(p; title="variable") do w
            add_group!(w, "ABC")
            for a in ("A", "B", "C")
                add_axis!(w, a; group="ABC")
            end
            add_value!(w, "f"; axes=["A", "B"])
            add_value!(w, "g"; axes="ABC")
            add_value!(w, "n"; axes="A", dtype=Int16)
            for a in 1:3
                i = write!(w; A=a, n=a)
                @test i == a
                for b in 0:a-1
                    k = write!(w; parent=i, B=b, f=10a + b)
                    c = collect(0:b-1)
                    write!(w; parent=k, C=c, g=100a .+ 10b .+ c)
                end
            end
        end
        r = LBD.load(p)
        @test r.lbd_version == "2.0" && r.axes["C"].parent == [3, 5, 6, 6]
        @test r["g"].data == [210, 310, 320, 321] && r["f"].data == [10, 20, 21, 30, 31, 32]
        @test r["n"].data == Int16[1, 2, 3] && r["n"].measured === nothing
    end
end

@testset "LBD.Writer heartbeat (name.lbd.live, spec section 7)" begin
    mktempdir() do dir
        p = joinpath(dir, "beat.lbd")
        w = LBD.Writer(p; flush_every=60)
        add_axis!(w, "power", [1.0, 2, 3])
        add_axis!(w, "freq", collect(range(0, 1; length=4)))
        add_value!(w, "S21"; axes=["power", "freq"], dtype=ComplexF64)
        write!(w; power=1, S21=ComplexF64[1, 2, 3, 4])
        text = read(p * ".live", String)
        @test occursin("\"lbd_live\": 1", text) && occursin("\"program\": \"julia lbd", text)
        @test occursin("\"points\": 4, \"total\": 12, \"per_write\": 4", text)
        @test occursin("\"name\": \"power\", \"index\": 0, \"length\": 3", text)
        LBD.abort!(w)
        @test isfile(p * ".live")                       # a stopped measurement keeps it
        recover(p * ".writing")
        @test !isfile(p * ".live")
        q = joinpath(dir, "beat2.lbd")
        w2 = LBD.Writer(q; flush_every=60)
        add_axis!(w2, "power", [1.0, 2])
        add_value!(w2, "y"; axes=["power"])
        write!(w2; power=1, y=1.0)
        close(w2)
        @test !isfile(q * ".live")
    end
end

@testset "recover and replace: keep, another computer's heartbeat, a file stopped while finished (plan 23)" begin
    mktempdir() do dir
        function stopped(path)
            w = LBD.Writer(path; flush_every=60)
            add_axis!(w, "x", 1:3)
            add_value!(w, "y"; axes="x")
            write!(w; x=1, y=1.5)
            LBD.abort!(w)
            return w
        end
        function heartbeat(path, computer)
            write(path * ".live", """{"lbd_live": 1, "computer": "$computer", "beat_every": 30, "longest_gap": 1.0}""")
        end
        # a writer stopped while finishing: the file is left flagged "open for writing" outside SWMR
        function stopped_while_finishing(path)
            w = stopped(joinpath(dir, "src-" * basename(path)))
            h5open(w.writing_path, "r+") do f
                cp(w.writing_path, path * ".writing")           # the file as a crash right now leaves it
            end
            rm(w.writing_path)
            return w
        end

        # F-107: the Writer's description is set with the Dataset's checks and conversions
        w = LBD.Writer(joinpath(dir, "props.lbd"))
        w.meta = Dict{String,Any}("k" => 1.0)
        @test w.meta isa LBD.OrderedDict{String,Any} && w.meta["k"] == 1.0
        w.plot = Dict("kind" => "curve")
        @test w.plot["kind"] == "curve"
        @test_throws LBDError (w.style_name = "")
        @test_throws LBDError (w.plot = 5)
        @test_throws LBDError (w.meta = 5)

        # F-108: keep=true leaves the .writing file and its heartbeat, the copy is "(recovered)"
        p = joinpath(dir, "kept.lbd")
        w = stopped(p)
        @test isfile(p * ".live")
        out = recover(p * ".writing"; keep=true)
        @test out == joinpath(dir, "kept (recovered).lbd")
        @test isfile(p * ".writing") && isfile(p * ".live") && !isfile(p)
        @test LBD.load(out)["y"].data[1] == 1.5 && LBD.load(out).id == w.id

        # a heartbeat of another computer, changed lately: kept, and said why
        p = joinpath(dir, "elsewhere.lbd")
        stopped(p)
        heartbeat(p, "OTHER-PC")
        out = @test_logs (:warn, r"may still be measured on OTHER-PC.*kept") recover(p * ".writing")
        @test out == joinpath(dir, "elsewhere (recovered).lbd") && isfile(p * ".writing") && isfile(p * ".live")
        # this computer's own heartbeat: a crash here, removed as before
        heartbeat(p, gethostname())
        @test recover(p * ".writing") == p && !isfile(p * ".writing") && !isfile(p * ".live")

        # F-100: stopped while being finished: readers say so, recover repairs it
        p = joinpath(dir, "finishing.lbd")
        w = stopped_while_finishing(p)
        @test LBD.being_finished(p * ".writing")
        e = try LBD.load(p * ".writing"; quiet=true); nothing catch x; x end
        @test e isa LBDError && occursin("was being finished when its program stopped", e.msg) &&
              occursin("LBD.recover", e.msg)
        kept = @test_logs (:warn, r"open for writing") recover(p * ".writing"; keep=true)
        @test LBD.being_finished(p * ".writing")              # kept as it was: a copy was repaired
        @test LBD.load(kept)["y"].data[1] == 1.5
        out = @test_logs (:warn, r"open for writing") recover(p * ".writing")
        @test out == p && !isfile(p * ".writing")
        r = LBD.load(p)
        @test r["y"].data[1] == 1.5 && isnan(r["y"].data[3]) && r.id == w.id
        @test LBD.lookup3(UInt8[]) == 0xdeadbeef                # the hash HDF5 uses, checked on known values
        @test LBD.lookup3(Vector{UInt8}("Four score and seven years ago")) == 0x17770551

        # R-1: mode "x" (the default) refuses an existing file and names the way out
        p = joinpath(dir, "again.lbd")
        stopped(p)
        recover(p * ".writing")
        e = try LBD.Writer(p); nothing catch x; x end
        @test e isa LBDError && occursin("exists; use mode=\"w\" to replace it", e.msg)
        @test_throws LBDError LBD.Writer(p; mode="a")
        # "w" over a finished file
        w = LBD.Writer(p; mode="w", flush_every=60)
        add_axis!(w, "x", 1:2)
        add_value!(w, "z"; axes="x")
        @test isfile(p)
        write!(w; x=1, z=7.0)
        @test isfile(p) && isfile(p * ".writing")         # replaced only at the finish (plan 24, B5)
        @test LBD.load(p)["y"].data[1] == 1.5
        write!(w; x=2, z=8.0)
        @test close(w) == p && LBD.load(p)["z"].data == [7.0, 8.0] && !haskey(LBD.load(p).values, "y")
        # "w" over a stopped .writing file with its heartbeat
        q = joinpath(dir, "stopped.lbd")
        stopped(q)
        @test isfile(q * ".writing") && isfile(q * ".live")
        w = LBD.Writer(q; mode="w", flush_every=60)
        add_axis!(w, "x", 1:1)
        add_value!(w, "z"; axes="x")
        write!(w; x=1, z=3.0)
        @test close(w) == q && LBD.load(q)["z"].data == [3.0] && !isfile(q * ".writing") && !isfile(q * ".live")
        # "w" refused for a file being measured: here (its writer holds it), or elsewhere (a fresh heartbeat)
        m = joinpath(dir, "measuring.lbd")
        running = LBD.Writer(m; flush_every=60)
        add_axis!(running, "x", 1:2)
        add_value!(running, "y"; axes="x")
        write!(running; x=1, y=1.0)
        e = try LBD.Writer(m; mode="w"); nothing catch x; x end
        @test e isa LBDError && occursin("being measured now", e.msg) && occursin("mode=\"w\"", e.msg)
        close(running; stopped=true)
        o = joinpath(dir, "other.lbd")
        stopped(o)
        heartbeat(o, "OTHER-PC")
        e = try LBD.Writer(o; mode="w"); nothing catch x; x end
        @test e isa LBDError && occursin("may be measured now on OTHER-PC; it is never replaced from here", e.msg)
        @test isfile(o * ".writing") && isfile(o * ".live")
    end
end

@testset "load → save keeps what LBD doesn't read: /extra, other groups, unknown attributes (plan 23)" begin
    mktempdir() do dir
        p = joinpath(dir, "extras.lbd")
        d = LBD.Dataset("extras")
        add_group!(d, "scan")
        add_axis!(d, "A"; group="scan")
        add_axis!(d, "x", [1.0, 2.0, 3.0])
        add_value!(d, "y", [1.0, 2.0, 3.0], "x")
        add_value!(d, "f"; axes=["A"])
        write!(d; A=[1.0, 2.0], f=[5.0, 6.0])
        d.meta["k"] = 1
        LBD.save(p, d)
        h5open(p, "r+") do f
            ex = create_group(f, "extra")
            LBD.write_str_attr(ex, "note", "tool data")
            write_dataset(ex, "table", [1.0 2.0; 3.0 4.0])
            create_group(ex, "deeper")["n"] = Int32[7, 8]
            attributes(create_group(f, "zz_unknown_group"))["k"] = 1
            attributes(f)["zz_root"] = 1.5
            attributes(f["axes/x"])["zz_axis"] = Int32(7)
            LBD.write_str_attr(f["values/y"], "zz_value", "kept?")
            attributes(f["axes/scan"])["zz_group"] = UInt8(1)
            attributes(f["axes/scan/A"])["zz_group_axis"] = [1.0, 2.0]
        end
        function check(q)
            h5open(q, "r") do f
                @test read(f["extra/table"]) == [1.0 2.0; 3.0 4.0]
                @test read(f["extra/deeper/n"]) == Int32[7, 8]
                @test read_attribute(f["extra"], "note") == "tool data"
                @test read_attribute(f["zz_unknown_group"], "k") == 1
                @test read_attribute(f, "zz_root") === 1.5
                @test read_attribute(f["axes/x"], "zz_axis") === Int32(7)
                @test read_attribute(f["values/y"], "zz_value") == "kept?"
                @test read_attribute(f["axes/scan"], "zz_group") === UInt8(1)
                @test read_attribute(f["axes/scan/A"], "zz_group_axis") == [1.0, 2.0]
            end
        end
        r = LBD.load(p)
        r.meta["k"] = 2                                   # a change of one entry keeps the rest
        q = joinpath(dir, "extras2.lbd")
        LBD.save(q, r)
        check(q)
        @test LBD.load(q).meta["k"] == 2
        LBD.save(p, LBD.load(p))                          # saved in its own place
        check(p)
        o = LBD.open(p; mode="r+")                        # opened, saved as a copy
        LBD.save(joinpath(dir, "extras3.lbd"), o)
        close(o)
        check(joinpath(dir, "extras3.lbd"))
        LBD.open(p; mode="r+") do o2                      # opened, saved in place
            o2.meta["k"] = 3
            LBD.save(o2)
        end
        check(p)
        # read without it (LBD.info): a save says what it leaves out
        i = LBD.info(p)
        for v in values(i.values)
            v.data = zeros(v.shape...)
        end
        @test_logs (:warn, r"/extra isn't saved") match_mode=:any LBD.save(joinpath(dir, "extras4.lbd"), i)
    end
end

@testset "LBD.open: read only what is needed" begin
    dir = mktempdir()
    function big()
        p = joinpath(dir, "big$(rand(UInt32)).lbd")
        d = Dataset("big")
        add_axis!(d, "power", collect(1.0:6))
        add_axis!(d, "freq", collect(1.0:50))
        add_value!(d, "S", [ComplexF64(50i + j, 1) for i in 0:5, j in 0:49], ["power", "freq"])
        add_value!(d, "ok", [iseven(i) for i in 0:5], "power")
        add_value!(d, "n"; axes="power", dtype=Int16)
        write!(d; power=2, n=7)
        add_value!(d, "q", 2.5)
        d.meta["T_mK"] = 12
        LBD.save(p, d; compression=true)
        return p
    end
    p = big()
    whole = LBD.load(p)
    LBD.open(p) do d
        x = d["S"].data
        @test x isa LBD.OnDisk && size(x) == (6, 50) && eltype(x) == ComplexF64
        @test x[4, :] == whole["S"].data[4, :]
        @test x[2:3, [10, 3, 3]] == whole["S"].data[2:3, [10, 3, 3]]
        @test x[end, end] == whole["S"].data[end, end]
        @test collect(x) == whole["S"].data
        @test d["ok"].data[:] == whole["ok"].data
        @test d["n"].measured[:] == whole["n"].measured
        @test d["q"].data[] == 2.5 && d.meta["T_mK"] == 12
        @test_throws BoundsError x[7, 1]
    end
    d = LBD.open(p)
    x = d["S"].data
    close(d)
    @test_throws LBDError x[1, 1]

    d = LBD.open(p)
    @test_throws LBDError write!(d; power=1, n=1)
    @test_throws LBDError LBD.save(joinpath(dir, "nope.lbd"), d)
    close(d)
    copy = joinpath(dir, "copy.lbd")
    LBD.open(p; mode="r+") do d                     # S is measured: changing it needs overwrite=true
        @test_throws LBDError write!(d; power=3, S=zeros(ComplexF64, 50))
        write!(d; power=5, n=9)                      # n at power 5 was never measured: free
        @test isempty(d.edited)
    end
    @test !h5open(f -> haskey(attributes(f), "edited"), p)
    LBD.open(p; mode="r+", overwrite=true) do d
        write!(d; power=3, S=zeros(ComplexF64, 50))
        @test d.edited[end]["changed"] == ["values/S"]
        d.meta["checked"] = 1
        LBD.save(d)
        LBD.save(copy, d)
        @test d.path == p
    end
    r = LBD.load(p)
    @test all(iszero, r["S"].data[3, :]) && r["n"].data[5] == 9 && r.meta["checked"] == 1
    @test r["n"].measured == [false, true, false, false, true, false]
    c = LBD.load(copy)
    @test c["S"].data == r["S"].data && c.parent_id == r.id && c["ok"].data isa AbstractVector{Bool}

    g = joinpath(dir, "groups.lbd")
    LBD.save(g, group_case4(true))
    LBD.open(g) do d
        @test last(rows(d, "g"; by="A")[3])["g"].data == [310, 320, 321]
        @test to_dense(d, "f")["f"].data[3, :] == [30, 31, 32]
        @test coords(d, "g")["C"] == [0, 0, 0, 1]
    end
end

@testset "labels (spec §1.9)" begin
    dir = mktempdir()
    d = make_sweep()
    @test d.labels.written === nothing
    d.labels.star = true
    d.labels.project = " Chip 3 / Cooldown 7 "
    d.labels.users = ["Ana"]
    add_tags!(d, "calibration", "b")
    d.labels.comment = "first try"
    p = LBD.save(joinpath(dir, "labels.lbd"), d)
    r = LBD.load(p)
    @test r.lbd_version == "1.3"
    @test r.labels == d.labels && r.labels.written == d.labels.written
    @test r.labels.project == "Chip 3/Cooldown 7" && r.labels.tags == ["b", "calibration"]
    r.title = "again"
    LBD.save(p, r)                                  # kept by a save, and by a copy
    @test LBD.labels(p).tags == ["b", "calibration"]
    c = LBD.save(joinpath(dir, "copy.lbd"), r)
    @test LBD.labels(c).written == d.labels.written
    LBD.open(p; mode="r+") do o
        o.labels.users = vcat(o.labels.users, "Bo")
        LBD.save(o)
    end
    @test LBD.labels(p).users == ["Ana", "Bo"]

    # checked when set
    e = make_sweep()
    @test_throws LBDError (e.labels.star = "yes")
    @test_throws LBDError add_tags!(e, "a//b")
    @test_throws LBDError (e.labels.tags = "one text")
    @test_throws LBDError (e.labels = (stars=true,))
    @test !e.labels.star && e.labels.written === nothing
    e.labels = (tags=["x"], star=true)
    @test e.labels.tags == ["x"] && e.labels.written !== nothing

    # an existing file
    q = LBD.save(joinpath(dir, "set.lbd"), make_sweep())
    @test LBD.labels(q) === nothing
    l = LBD.set_labels(q; tags=["a"], users=["Ana"], star=true)
    @test l.tags == ["a"] && LBD.info(q).lbd_version == "1.3"
    LBD.set_labels(q; tags=["b"])
    @test LBD.labels(q).tags == ["a", "b"]
    LBD.set_labels(q; tags=["c"], replace=true)
    @test LBD.labels(q).tags == ["c"] && LBD.labels(q).users == ["Ana"]
    l = LBD.remove_labels(q; tags=["c", "not there"], users=["Ana"])
    @test isempty(l.tags) && isempty(l.users) && l.star
    @test_throws LBDError LBD.set_labels(q)
    @test_throws LBDError LBD.set_labels(q; tags=["/"])
    @test_throws LBDError LBD.set_labels(q * ".writing"; star=true)
    g = LBD.save(joinpath(dir, "group.lbd"), group_case2())
    LBD.set_labels(g; star=true)
    @test LBD.info(g).lbd_version == "2.1"

    # a bad label in a file: left out with a warning
    h5open(q, "r+") do f
        delete_attribute(f["labels"], "tags")
        write_attribute(f["labels"], "tags", "not json")
    end
    l = @test_logs (:warn, r"'tags' can't be read") LBD.labels(q)
    @test l.star && isempty(l.tags)

    # the Writer: labels set while measuring keep their time
    wp = joinpath(dir, "live.lbd")
    w = LBD.Writer(wp; flush_every=60)
    add_axis!(w, "x", [1.0, 2.0])
    add_value!(w, "y"; axes=["x"])
    w.labels.star = true
    write!(w; x=1, y=1.0)
    write!(w; x=2, y=2.0)
    sleep(0.01)
    add_tags!(w, "while measuring")
    at = w.labels.written
    close(w)
    r = LBD.load(wp)
    @test r.lbd_version == "1.3" && r.labels.star && r.labels.tags == ["while measuring"] && r.labels.written == at
end

@testset "a save never loses the data (plan 17)" begin
    dir = mktempdir()
    d = make_sweep()
    @test_throws LBDError (d.meta = Dict("x" => nothing))       # checked when set
    @test_throws LBDError (d.created = "yesterday")
    @test_throws LBDError (d.style_name = "")
    @test isempty(LBD.check(d))
    d.meta["ok"] = 1
    d.meta["bad"] = nothing                                      # changed by hand: left out at save
    p = joinpath(dir, "a.lbd")
    r = @test_logs (:warn, r"saved without meta/bad.*/extra/not_saved") LBD.save(p, d; report=true)
    @test r.path == p && [l.where for l in r.left_out] == ["meta/bad"]
    e = LBD.load(p)
    @test e["S21"].data == d["S21"].data && e.meta["ok"] == 1 && !haskey(e.meta, "bad")
    @test occursin("nothing", h5open(f -> attr_string(f["extra/not_saved"], "meta.bad"), p))
    @test [x.where for x in LBD.check(d)] == ["meta/bad"]
    delete!(d.meta, "bad")
    d.values["mag"].data = ones(3)                               # no longer fits its axes
    @test [x.where for x in LBD.check(d)] == ["data"]
    dr = LBD.save(joinpath(dir, "nowhere", "b.lbd"), d; dry_run=true)
    @test [x.where for x in dr.problems] == ["data", "path"] && !isdir(joinpath(dir, "nowhere"))
    err = try LBD.save(joinpath(dir, "b.lbd"), d); nothing catch x; x end
    @test err isa LBDError && occursin("b.lbd.rescue", err.msg) && !isfile(joinpath(dir, "b.lbd"))
    rescued = LBD.recover(joinpath(dir, "b.lbd.rescue"))
    @test rescued["values"]["mag"]["data"] == ones(3) && occursin("size", rescued["error"])
    @test rescued["axes"]["power"]["unit"] == "dBm" && rescued["values"]["S21"]["axes"] == ["power", "freq"]
end

@testset "numbers metadata can't hold are refused in plain words (F-1005)" begin
    d = make_sweep()
    for (val, T) in ((big(2)^70, "BigInt"), (BigInt[1, 2], "Vector{BigInt}"), (1//3, "Rational{Int64}"),
                     ([1//3, 2//3], "Vector{Rational{Int64}}"))
        err = try d.meta = Dict("n" => val); nothing catch x; x end
        @test err isa LBDError && err.msg == "meta/n: can't store value of type $T in meta"
    end
    d.meta = Dict("f" => big(1.5))                                 # a BigFloat is stored as a Float64
    @test LBD.load(LBD.save(joinpath(mktempdir(), "b.lbd"), d)).meta["f"] == 1.5
end

@testset "a metadata entry holds at most 64 KB (spec 1.4, F-1000)" begin
    dir = mktempdir()
    big = collect(0.0:99999.0)
    msg = "metadata 'big_array' is 800 KB; metadata holds at most 64 KB: store it as a value"
    d = make_sweep()
    err = try d.meta = Dict("big_array" => big); nothing catch x; x end
    @test err isa LBDError && err.msg == msg && isempty(d.meta)
    err = try d.meta = Dict("vna" => Dict("trace" => zeros(10000))); nothing catch x; x end
    @test err isa LBDError && startswith(err.msg, "metadata 'vna/trace' is 80 KB; metadata holds at most 64 KB")
    err = try d.meta = Dict("names" => fill("x", 5000)); nothing catch x; x end
    @test err isa LBDError && startswith(err.msg, "metadata 'names' is 85 KB")
    d.meta = Dict("ok" => collect(1.0:7000.0))                    # 56 KB: stored
    @test LBD.load(LBD.save(joinpath(dir, "ok.lbd"), d)).meta["ok"] == collect(1.0:7000.0)

    w = LBD.Writer(joinpath(dir, "w.lbd"))
    err = try w.meta = Dict("big_array" => big); nothing catch x; x end
    @test err isa LBDError && err.msg == msg && readdir(dir) == ["ok.lbd"]

    # set by hand into the Dict (not checked then): the save leaves it out, its whole text kept
    d = make_sweep()
    d.meta["big_array"] = big
    p = joinpath(dir, "left.lbd")
    r = @test_logs (:warn, r"saved without meta/big_array: metadata 'big_array' is 800 KB.*/extra/not_saved") LBD.save(p, d; report=true)
    @test [l.where for l in r.left_out] == ["meta/big_array"]
    kept = h5open(f -> attr_string(f["extra/not_saved"], "meta.big_array"), p)
    @test occursin("99999.0", kept) && count(",", kept) == 99999

    # an older writer's file holding one: read, changed and saved, it keeps the entry as it was
    old = joinpath(dir, "old.lbd")
    LBD.save(old, make_sweep())
    h5open(f -> write_attribute(f["meta"], "big_array", big), old, "r+")
    e = LBD.load(old)
    @test e.meta["big_array"] == big
    e.title = "edited"
    e.meta["note"] = "changed"
    LBD.save(old, e)                                              # no warning: nothing left out
    g = LBD.load(old)
    @test g.title == "edited" && g.meta["note"] == "changed" && g.meta["big_array"] == big
    g.meta = merge(g.meta, Dict("more" => 1))                     # given again, with the entry read
    LBD.save(joinpath(dir, "copy.lbd"), g)
    @test LBD.load(joinpath(dir, "copy.lbd")).meta["big_array"] == big
    o = LBD.open(old; mode="r+")
    o.description = "in place"
    LBD.save(o)
    close(o)
    @test LBD.load(old).meta["big_array"] == big && LBD.load(old).description == "in place"
end

@testset "a plugin's results (spec §1.10)" begin
    # read whole in the cross-language tests; here: none, a wrong id, a group that isn't one, a bad from
    p = LBD.save(joinpath(mktempdir(), "plugins.lbd"), make_sweep())
    @test LBD.plugin_data(p, "lbd-demo") === nothing              # no /plugins at all
    @test_throws LBDError LBD.plugin_data(p, "a/b")
    @test_throws LBDError LBD.plugin_data(p, "")
    h5open(p, "r+") do f
        g = create_group(f, "plugins")
        g["lbd-flat"] = [0.0, 0.0]                                 # a dataset, not a group
        demo = create_group(g, "lbd-demo")
        attributes(demo)["from"] = "{not json"
        demo["x"] = [1.0, 2.0]
    end
    @test LBD.plugin_data(p, "lbd-other") === nothing             # another plugin's only
    @test_throws LBDError LBD.plugin_data(p, "lbd-flat")
    r = @test_logs (:warn, r"/plugins/lbd-demo@from is not valid JSON") LBD.plugin_data(p, "lbd-demo")
    @test r["from"] == "{not json" && r["x"] == [1.0, 2.0]
end

include("style_base.jl")

include("write_once.jl")

include("broken.jl")

include("file_safety.jl")
