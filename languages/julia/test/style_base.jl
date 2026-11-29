# The complete style saved with the data (/plot style_base, spec §1.5): set_style!, reading, keeping.
# Included by runtests.jl (attr_string comes from there).

using JSON3

function style_file(dir, name, text)
    p = joinpath(dir, name)
    write(p, text)
    return p
end

function small_dataset()
    d = LBD.Dataset("styled")
    add_axis!(d, "x", collect(0.0:4); unit="s")
    add_value!(d, "y", collect(0.0:4) .^ 2, ["x"])
    return d
end

# A partial style file: a key with dots, a one-item list, nested settings.
paper_style(dir) = style_file(dir, "paper.lbd.json", """{"lbd_style": 4, "name": "Paper ü",
    "rcparams": {"figure.figsize": [4.72, 3.0], "font.family": ["DejaVu Sans"], "xtick.major.pad": 2},
    "kwargs": {"scatter": {"alpha": 0.5}}, "quantities": {"signal.db": {"vmin": -20, "vmax": 0}}}""")

builtin_style() = JSON3.read(read(joinpath(pkgdir(LBD), "src", "builtin-style.json"), String), Dict{String,Any})

@testset "the complete style saved with the data" begin
    dir = mktempdir()

    @testset "the built-in style is LBD's style version" begin
        @test builtin_style()["lbd_style"] == LBD.STYLE_VERSION == 4
    end

    @testset "set_style! saves the complete style" begin
        d = small_dataset()
        d.style = Dict{String,Any}("rcparams" => Dict{String,Any}("font.size" => 9))   # the file's own changes stay
        @test set_style!(d, paper_style(dir)) === d
        @test d.style_name == "Paper ü"
        @test d.style_base["rcparams"]["xtick.major.pad"] == 2
        p = LBD.save(joinpath(dir, "styled.lbd"), d)
        got, style, name = h5open(p) do f
            attr_string(f["plot"], "style_base"), attr_string(f["plot"], "style"), attr_string(f["plot"], "style_name")
        end
        want = builtin_style()
        want["rcparams"]["figure.figsize"] = [4.72, 3.0]       # the file's settings over the defaults
        want["rcparams"]["font.family"] = ["DejaVu Sans"]      # a list is replaced, not merged
        want["rcparams"]["xtick.major.pad"] = 2
        want["kwargs"]["scatter"]["alpha"] = 0.5               # objects are merged key by key
        want["quantities"] = Dict{String,Any}("signal.db" => Dict{String,Any}(   # each quantity complete
            "vmin" => -20, "vmax" => 0, "cmap" => nothing, "scale" => "linear", "prefix" => nothing))
        @test JSON3.read(got, Dict{String,Any}) == want
        @test !haskey(JSON3.read(got), :name)
        @test startswith(got, """{"lbd_style":4,""")
        @test name == "Paper ü"
        @test JSON3.read(style, Dict{String,Any}) == Dict("lbd_style" => 4, "rcparams" => Dict("font.size" => 9))
    end

    @testset "read back and kept" begin
        d = small_dataset()
        set_style!(d, paper_style(dir))
        p = LBD.save(joinpath(dir, "kept.lbd"), d)
        raw = h5open(f -> attr_string(f["plot"], "style_base"), p)
        r = LBD.load(p)
        @test r.style_base["kwargs"]["scatter"]["alpha"] == 0.5 && r.style_base["rcparams"]["xtick.major.pad"] == 2
        @test r.style_name == "Paper ü"
        q = LBD.save(joinpath(dir, "kept2.lbd"), r)
        @test h5open(f -> attr_string(f["plot"], "style_base"), q) == raw
        o = LBD.open(p; mode="r+")                             # saved in place
        o.title = "renamed"
        LBD.save(o)
        close(o)
        @test h5open(f -> attr_string(f["plot"], "style_base"), p) == raw
    end

    @testset "the name from the file name" begin
        d = small_dataset()
        set_style!(d, style_file(dir, "thesis-wide.lbd.json", """{"lbd_style": 4, "rcparams": {"font.size": 12}}"""))
        @test d.style_name == "thesis-wide"
        set_style!(d, style_file(dir, "plain.json", """{"lbd_style": 4, "name": "", "description": "no name"}"""))
        @test d.style_name == "plain"
        @test d.style_base["description"] == "no name"
        @test d.style_base["rcparams"]["font.size"] == 10      # LBD's built-in default
    end

    @testset "a style file of an older LBD is refused" begin
        d = small_dataset()
        for (name, text, made) in (("old3.lbd.json", """{"lbd_style": 3, "figure": {"width_mm": 120}}""", "style version 3"),
                                   ("old.lbd.json", """{"figure": {"width_mm": 120}}""", "no style version"))
            e = try set_style!(d, style_file(dir, name, text)); nothing catch e; e end
            @test e isa LBDError
            @test occursin("$name: this style was made by an older LBD ($made; this LBD reads version 4)", e.msg)
            @test occursin("not converted", e.msg)
        end
        @test d.style_base === nothing && d.style_name === nothing   # nothing set
    end

    @testset "unreadable style files" begin
        d = small_dataset()
        @test_throws LBDError set_style!(d, joinpath(dir, "missing.lbd.json"))
        @test_throws LBDError set_style!(d, style_file(dir, "bad.lbd.json", """{"figure": """))
        @test_throws LBDError set_style!(d, style_file(dir, "list.lbd.json", "[1, 2]"))
        @test_throws LBDError set_style!(d, style_file(dir, "num.lbd.json", """{"lbd_style": 4, "name": 3}"""))
        @test d.style_base === nothing && d.style_name === nothing   # nothing set by a failed call
        @test_throws LBDError (d.style_base = Dict("big" => repeat("x", 70_000)))
    end

    @testset "the Writer saves the style" begin
        p = joinpath(dir, "live-styled.lbd")
        w = LBD.Writer(p; title="live", flush_every=60)
        add_axis!(w, "x", [0.0, 1, 2])
        add_value!(w, "y"; axes=["x"])
        set_style!(w, paper_style(dir))
        write!(w; x=2, y=5.0)
        close(w)
        r = LBD.load(p)
        @test r.style_name == "Paper ü"
        @test r.style_base["kwargs"]["scatter"]["alpha"] == 0.5 && r.style_base["rcparams"]["font.size"] == 10
    end
end
