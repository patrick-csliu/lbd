function ver = lbd_version_needed(d)
%LBD_VERSION_NEEDED  The lowest format version that holds d's content (spec section 6): 1.2 for a
%grid, 2.0 with an axis group, 3.0 with a data point of a shape; 1.3 and 2.1 with labels, 1.4
%and 2.2 with a value's categories (3.0 has both).
for name = string(fieldnames(d.Values))'
    if ~isempty(d.Values.(name).PointShape)
        ver = "3.0";
        return
    end
end
if isempty(fieldnames(d.Groups))
    ver = "1.2";
else
    ver = "2.0";
end
if lbd_labels_has(d.Labels)
    ver = lbd_labels_version(ver);
end
for name = string(fieldnames(d.Values))'
    if isfield(d.Values.(name), 'Categories') && ~isempty(d.Values.(name).Categories)
        p = str2double(split(ver, "."));
        ver = sprintf("%d.%d", p(1), max(p(2), 4 - 2 * (p(1) - 1)));   % 1.4, 2.2
        ver = string(ver);
        break
    end
end
end
