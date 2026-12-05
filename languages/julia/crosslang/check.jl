using LBD
using Test
using HDF5, JSON3
using Logging

# The saved view's attributes as written (JSON ones parsed; matplotlib left out: a writer records
# its own version).
function plot_attrs(path)
    HDF5.h5open(path, "r") do f
        haskey(f, "plot") || return Dict{String,Any}()
        g = f["plot"]
        Dict{String,Any}(k => (k in ("spec", "style") ? JSON3.read(HDF5.read_attribute(g, k), Dict{String,Any}) :
                               HDF5.read_attribute(g, k))
                         for k in keys(HDF5.attributes(g)) if k != "matplotlib")
    end
end

# A plugin's results (spec §1.10), in plugins/ only (README.md, "Plugins fixture definition").
function check_plugin_data(path, there)
    r = LBD.plugin_data(path, "lbd-demo")
    if !there
        @test r === nothing
        return
    end
    @test (r["plugin"], r["version"], r["written"]) == ("lbd-demo", "1.2.0", "2026-12-04T09:30:00.125Z")
    @test r["from"] == Dict("contribution" => "find-peaks", "parameters" => Dict("height" => 0.5))
    @test r["count"] == 2
    @test r["positions"] == [1.0, 3.0]
    @test r["table"] == [0.0 1 2; 10 11 12]
    @test r["names"] == ["first", "zweite – ü"]
    @test r["details"]["method"] == "local maxima" && r["details"]["widths"] == [0.1, 0.2]
end

function check(path)
    d = LBD.load(path)
    @test d.title == "Fixture – ünïcode"
    @test d.created == "2025-03-01T23:30:00+08:00"
    again = joinpath(mktempdir(), "again.lbd")              # loaded and saved again: created kept
    LBD.save(again, LBD.load(path))
    @test LBD.load(again).created == "2025-03-01T23:30:00+08:00"
    @test plot_attrs(again) == plot_attrs(path)           # /plot kept as written after saving again
    check_plugin_data(path, basename(dirname(path)) == "plugins")
    check_plugin_data(again, basename(dirname(path)) == "plugins")   # kept by the save
    # the id: a UUID version 7; saved to another file: a new one, made from this one
    @test d.id !== nothing && occursin(r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$", d.id)
    @test LBD.load(again).id != d.id && LBD.load(again).parent_id == d.id
    # a copy made by the file system, loaded and saved at its own place: the same id
    copied = joinpath(mktempdir(), "copied.lbd")
    cp(path, copied)
    LBD.save(copied, LBD.load(copied))
    @test LBD.load(copied).id == d.id
    @test d["x"].data == collect(0.0:9.0)
    @test (d["x"].unit, d["a"].unit, d["b"].unit, d["c"].unit) == ("s", "V", "A", "Hz")
    @test d["y"].data == collect(0.0:9.0) .^ 2
    @test d["y"].unit == "s^2"
    @test eltype(d["k"].data) == Int32
    @test d["k"].data == [(i + 1) * (-1)^i for i in 0:9]
    @test d["mask"].data == [iseven(i) for i in 0:9]
    @test d["M"].axes == ["a", "b"] && size(d["M"].data) == (3, 4)
    @test d["M"].data == [10.0 * i + j for i in 0:2, j in 0:3]
    @test eltype(d["Z"].data) == ComplexF64
    @test d["Z"].data == [ComplexF64(i + 1, j + 1) for i in 0:2, j in 0:3]
    @test d["T"].data == [100.0 * i + 10j + k for i in 0:2, j in 0:3, k in 0:1]
    @test isempty(d["q"].axes) && d["q"].data == 42.5
    @test d["state"].elements == ["ground", "état 1", "量子"]
    @test d["state"].data == [0, 1, 2]
    @test d["S"].data == [0.5, 1.5, 2.5]
    @test d["K"].categories == ["off", "on"] && d["K"].data == [1, 0, 1]
    @test d["C"].axes == ["a"] && LBD.point_shape(d["C"]) == (2, 2)
    @test d["C"].elements == Any[["I", "Q"], nothing]
    @test !haskey(d.axes, "C_dim1") && d["C"].point_labels == Any[nothing, nothing]
    @test d["C"].data == [100.0 * i + 10r + c for i in 0:2, r in 0:1, c in 0:1]
    m = d.meta
    @test m["sample"] == "chip – é"
    @test m["T_mK"] == 12
    @test m["names"] == ["a", "b"]
    @test vec(m["vec"]) == [1.0, 2.0, 3.0]
    @test m["mat"] == [0.0 1 2; 3 4 5]
    @test m["vna"]["ifbw_Hz"] == 1000.0 && m["vna"]["averages"] == 4
    @test d.style_name == "thesis"
    @test d.matplotlib isa String && !isempty(d.matplotlib)
    if basename(dirname(path)) == "plotolder"           # an older LBD's view and styles: not read (spec §1.5)
        @test d.plot === nothing && d.style === nothing && d.style_base === nothing
        @test d.plot_older && d.style_older && d.style_base_older
        return
    end
    # the writer's view and style, with their versions (spec §1.5)
    @test d.plot["lbd_view"] == 2 && d.plot["kind"] == "heatmap" && d.plot["values"] == ["M"]
    @test d.plot["plugins"] == Dict("lbd-demo" => "1.2.0")
    @test d.plot["steps"] == [Dict("op" => "subtract_mean", "along" => "x")]
    @test d.style["lbd_style"] == 4 && d.style["rcparams"]["font.size"] == 9
    basename(dirname(path)) == "plotkeep" && return     # (a view of its own: run_all.PLOT_KEEP)
    # the places added later (plan 30, 0f)
    @test length(d.plot["drawings"]) == 1 && d.plot["drawings"][1]["type"] == "crosslang_mark" &&
          d.plot["drawings"][1]["options"]["x"] == 1
    @test d.plot["lbd"]["heatmap"]["axis_formats"]["x"] == "number" &&
          d.plot["lbd"]["heatmap"]["plugins"]["crosslang"]["on"] == true
end

function check_live(path)
    @test !isfile(path * ".writing")
    d = LBD.load(path)
    @test d.title == "Live – ü"
    s = d["S21"].data
    @test eltype(s) == ComplexF64 && size(s) == (3, 3)
    @test s[1:2, :] == [ComplexF64(i, j) for i in 1:2, j in 1:3]
    @test all(isnan, s[3, :])
    @test d["time"].data == [0, 1, 2, 3]
    @test d["T"].data == [0, 10, 20, 30]
    @test d["T"].measured === nothing && d["S21"].measured === nothing
    @test eltype(d["n"].data) == Int32
    @test d["n"].data == [0 3 0; 7 0 0]
    @test d["n"].measured == [false true false; true false false]
    @test d["state"].elements == ["ground", "excited"]
    @test d.lbd_version == "1.3" && d.labels.tags == ["live"] && d.labels.star
end

function check_groups(path)
    d = LBD.load(path)
    # a group, labels and a data point (cov): 3.0; as LBD 2.0 wrote it (oldform/): 2.1
    @test d.lbd_version == (basename(dirname(path)) == "oldform" ? "2.1" : "3.0")
    @test d.labels.tags == ["groups"]
    @test d.groups["AB"].order == ["A", "B"] && d.groups["PQR"].order == ["P", "Q", "R"]
    @test d["A"].data == [1, 2, 3] && d["B"].data == [10, 10, 20, 15, 25, 35]
    @test d["B"].parent == [1, 2, 2, 3, 3, 3]                             # from 1 in Julia
    @test d["A"].unit == "V" && d["B"].group == "AB" && d["C"].group === nothing
    @test d["f"].dims == Tuple[("A", "B")] && d["h"].dims == Tuple[("A", "B"), ("C",)]
    @test d["f"].data == [110, 210, 220, 315, 325, 335]
    @test d["q"].data == [1.5, 3.0, 4.5]
    @test size(d["h"].data) == (6, 3) && d["h"].data[6, :] == [3, 35, 38]
    @test d["cov"].point_shape == (2, 2) && d["cov"].data[5, :, :] == [3 25; 25 -3]
    @test eltype(d["n"].data) == Int16 && d["n"].data == [1, 0, 0, 0, 2, 0]
    @test d["n"].measured == [true, false, false, false, true, false]
    @test d["Q"].data == [0, 0, 1, 0, 1, 2] && d["R"].parent == [3, 5, 6, 6]
    @test d["u"].data == [10, 20, 21, 30, 31, 32] && d["w"].data == [210, 310, 320, 321]
    m = to_dense(d, "f")
    @test m["B"].data == [10, 15, 20, 25, 35] && isnan(m["f"].data[1, 2]) && m["f"].data[3, 4] == 325
end

# lbd.open reads the same parts as LBD.load (plan 6d).
function check_open(path)
    whole = LBD.load(path)
    LBD.open(path) do d
        for (name, v) in whole.values
            o = d[name].data
            @test size(o) == size(v.data)
            @test isequal(collect(o), v.data isa AbstractArray ? v.data : fill(v.data))
            if ndims(o) >= 2
                @test isequal(o[end, ntuple(_ -> Colon(), ndims(o) - 1)...], selectdim(v.data, 1, size(v.data, 1)))
            end
        end
        isempty(d.groups) || @test isequal(to_dense(d, "f")["f"].data, to_dense(whole, "f")["f"].data)
    end
end

function check_rplus(path)
    d = LBD.load(path)
    @test d["y"].data == [0, 0, 7, 0, 0]
    @test d.meta["edit_count"] == 1 && d.title == "R plus"
    @test d.labels.tags == ["kept"]
    @test length(d.edited) == 1 && d.edited[1]["changed"] == ["values/y"]    # the overwrite, noted (plan 31)
end

function check_rfill(path)
    d = LBD.load(path)
    @test d["y"].data == [1.0, 2.0, 3.0, 4.0, 5.0]
    @test d.title == "R fill"
    @test isempty(d.edited)                       # filling points never measured is not an edit
end

# The first measured real floating-point point of `d`: (value name, linear index), or nothing.
function first_measured(d)
    for (name, v) in d.values
        data = v.data
        data isa AbstractArray{<:AbstractFloat} && !isempty(data) || continue
        m = .!isnan.(data)
        if v.measured !== nothing
            size(v.measured) == size(data) || continue
            m .&= v.measured
        end
        k = findfirst(m)
        k === nothing || return name, LinearIndices(data)[k]
    end
    return nothing
end

# The file loaded and saved back over a copy of itself with only the title changed, without
# overwrite: allowed, its data and `edited` kept. Then a save over a fresh copy that changes one
# measured number, without overwrite: refused, the copy byte-identical, nothing left beside it.
function check_resave(path)
    with_logger(NullLogger()) do                  # an older view, a setting not saved: said elsewhere
        original = LBD.load(path)
        tmp = mktempdir()
        copy = joinpath(tmp, basename(path))
        cp(path, copy)
        d = LBD.load(copy)
        d.title = "resaved by julia"
        LBD.save(copy, d)
        again = LBD.load(copy)
        @test again.title == "resaved by julia"
        for (name, v) in original.values
            @test isequal(again[name].data, v.data)
        end
        @test isequal(again.edited, original.edited)
        cp(path, copy; force=true)
        before = read(copy)
        d = LBD.load(copy)
        where = first_measured(d)
        @test where !== nothing
        where === nothing && return
        name, k = where
        d[name].data[k] += 1
        err = try
            LBD.save(copy, d)
            nothing
        catch e
            e
        end
        @test err isa LBDError && occursin("already holds measured data", err.msg) && occursin("values/$name", err.msg)
        @test read(copy) == before                # the refused save left the file as it was
        @test readdir(tmp) == [basename(path)]    # ... and nothing beside it
        rm(tmp; recursive=true)
    end
end

function check_notsaved(path)
    d = LBD.load(path)
    @test d["y"].data == [1.0, 2.0]
    @test collect(keys(d.meta)) == ["ok"] && d.meta["ok"] == 1
end

function check_labels(path)
    d = LBD.load(path)
    l = d.labels
    @test d.lbd_version == "1.3"
    @test l.star && l.project == "Chip – é/Run 1" && l.comment == "ü – note"
    @test l.users == ["Ana", "Bo"] && l.tags == ["checked"]
    @test occursin(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$", something(l.written, ""))
    copy = LBD.save(joinpath(mktempdir(), "copy.lbd"), d)     # saved to another file: the same labels and time
    c = LBD.labels(copy)
    @test c == l && c.written == l.written
end

# What every module says reading plotkeep/'s view (names a view doesn't have: kept, not used)
const PLOT_KEEP_WORDS = "fixture.lbd: the saved view has setting(s) this LBD doesn't know: 'annotations', 'title' " *
    "(did you mean 'axes.title'?), 'y_label' (did you mean 'axes.ylabel'?), 'zzz'. They are kept in the file but " *
    "not used. If a program wrote them, see Plot settings for the names LBD reads; if a newer LBD wrote them, update LBD."

# A demo table converted by LBD's test plugin (README.md, "Converted file definition").
function check_converted(path)
    d = LBD.load(path)
    @test d.title == "Demo table" && d.created == "2026-01-02T03:04:05+00:00"
    @test d["time"].data == [0.0, 1.0, 2.0] && d["signal"].data == [1.5, 2.5, 4.0]
    @test (d["time"].unit, d["time"].label, d["signal"].unit, d["signal"].label) == ("s", "Time", "V", "Signal")
    @test d.meta["rows"] == 3 && d.id !== nothing && d.parent_id === nothing
    note = d.meta["derived_from"]
    @test sort(collect(keys(note))) == sort(["layout", "plugin", "plugin_version", "contribution", "parameters", "files",
                                             "ids", "sha256", "size", "modified", "made", "lbd"])
    @test (note["layout"], note["plugin"], note["plugin_version"], note["contribution"], note["parameters"]) ==
          (1, "lbd-demo", "0.1.0", "converters/demo_table", "{}")
    @test note["files"] == ["converted.demo.txt"] && note["ids"] == [""] && note["size"] == [69]
    @test length(note["sha256"]) == 1 && occursin(r"^[0-9a-f]{64}$", note["sha256"][1])
    @test length(note["modified"]) == 1 && startswith(note["lbd"], "python lbd")
end

root = ARGS[1]
failed = false
for lang in sort(readdir(root))
    p = joinpath(root, lang, "fixture.lbd")
    isfile(p) || continue
    if lang == "plotolder"          # an older LBD's view and styles, said in words on every load
        @testset "julia reads plotolder: it says so" begin
            @test_logs((:warn, r"its saved view was made by an older LBD"), (:warn, r"\(/plot style\) were made by an older LBD"),
                       (:warn, r"\(/plot style_base\) was made by an older LBD"), LBD.load(p))
        end
        @testset "julia reads $lang" begin
            with_logger(() -> check(p), NullLogger())
        end
        @testset "julia opens $lang fixture.lbd" begin
            with_logger(() -> check_open(p), NullLogger())
        end
        continue
    end
    if lang == "plotkeep"           # names a view doesn't have: said in Python's words on every load
        @testset "julia reads plotkeep: it says so" begin
            @test_logs (:warn, PLOT_KEEP_WORDS) LBD.load(p)
        end
        @testset "julia reads $lang" begin
            with_logger(() -> check(p), NullLogger())
        end
        @testset "julia opens $lang fixture.lbd" begin
            with_logger(() -> check_open(p), NullLogger())
        end
        continue
    end
    ts = @testset "julia reads $lang" begin
        check(p)
    end
    for (name, test) in (("live.lbd", check_live), ("groups.lbd", check_groups), ("rplus.lbd", check_rplus),
                         ("rfill.lbd", check_rfill), ("labels.lbd", check_labels), ("notsaved.lbd", check_notsaved))
        f = joinpath(root, lang, name)
        isfile(f) || continue
        @testset "julia reads $lang $name" begin
            test(f)
        end
    end
    @testset "julia opens $lang fixture.lbd, groups.lbd" begin
        check_open(p)
        g = joinpath(root, lang, "groups.lbd")
        isfile(g) && check_open(g)
    end
end
# A plugin's analysis saved from Explore (README.md, "Derived result fixture definition").
let p = joinpath(root, "derived", "derived.lbd")
    isfile(p) && @testset "julia reads derived derived.lbd" begin
        d = LBD.load(p)
        @test d.title == "Sweep – Demo peak fit" && d.parent_id == "01936d2a-7e10-7000-8000-00000000c0de"
        @test d["f"].data == [4e9, 5e9, 6e9] && d["f"].unit == "Hz"
        @test d["power"].data == [-30.0, -20.0] && d["power"].unit == "dBm"
        @test d["data"].data == [1.0 5 2; 11 15 12] && d["data"].unit == "dB"
        @test isequal(d["centre"].data, [5e9, NaN]) && d["centre"].unit == "Hz"
        @test isequal(d["width"].data, [2e8, NaN])
        @test isequal(d["centre_error"].data, [1e8, NaN]) && isequal(d["width_error"].data, [2e6, NaN])
        @test isequal(d["curve"].data, [0.5 5 0.5; NaN NaN NaN])
        df = d.meta["derived_from"]
        @test df["layout"] == 1 && df["files"] == ["sweep.lbd"] && df["ids"] == [d.parent_id]
        @test (df["plugin"], df["plugin_version"], df["contribution"]) == ("lbd-demo", "0.1.0", "analyses/peak_fit")
        @test JSON3.read(df["parameters"])[:background] == "constant"
        @test df["seed"] == 2^53 - 1
        @test startswith(df["lbd"], "python lbd ") && occursin(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$", df["made"])
        @test df["errors"]["centre"] == "centre_error" && df["errors"]["width"] == "width_error"
        steps = JSON3.read(df["steps"])
        @test length(steps) == 3 && steps[1][:value] == "S21" && steps[1][:form] === nothing
        @test steps[2][:op] == "lbd-demo:add_offset" && steps[2][:params][:offset] == 2
        @test steps[3][:analysis] == "lbd-demo:peak_fit" && steps[3][:version] == "0.1.0"
        rows = steps[3][:rows]      # one entry per row, in order; a failed row has its error's text
        @test length(rows) == 2 && [r[:error] !== nothing for r in rows] == [false, true]
        @test steps[3][:stopped] == false
        @test d.meta["source_meta"]["sample"] == "chip – é"
    end
end
let p = joinpath(root, "converted", "converted.lbd")
    isfile(p) && @testset "julia reads converted converted.lbd" begin
        check_converted(p)
    end
end
# Every file of every folder, resaved on a scratch copy (README.md, "Resaving every file").
for lang in sort(readdir(root)), name in (isdir(joinpath(root, lang)) ? sort(readdir(joinpath(root, lang))) : String[])
    endswith(name, ".lbd") && isfile(joinpath(root, lang, "fixture.lbd")) || continue   # the fixtures' folders
    @testset "julia resaves $lang $name" begin
        check_resave(joinpath(root, lang, name))
    end
end
