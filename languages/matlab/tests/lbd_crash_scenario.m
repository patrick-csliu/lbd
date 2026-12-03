function lbd_crash_scenario(kind, folder)
%LBD_CRASH_SCENARIO  One step of LBD in a child MATLAB, for test_lbd's kills at each crash
%   point (plan 24): LBD_CRASH_AT names the step where the child is killed. KIND: "writer"
%   (LBD_TEST_COPY=1: FinishOnCopy; LBD_TEST_CHANGE=1: the description set after the start),
%   "save", "edit" (lbd.setLabels), "edit_open" (lbd.open, Mode="r+"), "edit_data" (lbd.open,
%   Mode="r+", Overwrite=true: measured n at x=2 made 20), "recover", "repair".
%   The file is FOLDER/f.lbd; its y is [1.5 2.5 3.5] in every case.
p = fullfile(string(folder), "f.lbd");
switch string(kind)
    case "writer"
        w = lbd.Writer(p, FlushEvery=60, FinishOnCopy=getenv('LBD_TEST_COPY') == "1");
        w.addAxis("x", 1:3);
        w.addValue("y", [], "x");
        w.addValue("n", [], "x", Dtype="int64");
        for i = 1:3
            w.write(x=i, y=i + 0.5, n=i);
        end
        if getenv('LBD_TEST_CHANGE') == "1"
            w.Description = "set after the start";
        end
        w.close();
    case "save"
        d = lbd.load(p);
        d.Title = "saved again";
        d.save(p);
    case "edit"
        lbd.setLabels(p, Star=true);
    case "edit_open"
        o = lbd.open(p, Mode="r+");
        o.Title = "in place";
        o.save();
        o.close();
    case "edit_data"                               % measured data changed on purpose (plan 31)
        o = lbd.open(p, Mode="r+", Overwrite=true);
        o.write(x=2, n=20);
        o.close();
    case "recover"
        lbd.recover(p + ".writing");
    case "repair"
        lbd.recover(p);
end
end
