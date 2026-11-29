function lbd_write_point(did, v)
%LBD_WRITE_POINT  A value's categories (what its numbers stand for), and its data point on its
%dataset (format 3.0, spec section 1.3): point_shape,
%a 1-D integer array; where given, the names of its positions (point_elements) and of its
%dimensions (point_labels), as JSON lists with one entry per dimension (null: none).
if isfield(v, 'Categories') && ~isempty(v.Categories)   % what its numbers stand for
    lbd_write_attr(did, 'categories', string(v.Categories), true);
end
if isempty(v.PointShape), return; end
n = numel(v.PointShape);
sp = H5S.create_simple(1, n, []);
a = H5A.create(did, 'point_shape', 'H5T_STD_I64LE', sp, 'H5P_DEFAULT');
H5A.write(a, 'H5ML_DEFAULT', int64(v.PointShape(:)));
H5A.close(a); H5S.close(sp);
parts = repmat("null", 1, n);
for k = 1:min(n, numel(v.Elements))
    e = string(v.Elements{k});
    if ~isempty(e)
        parts(k) = "[" + strjoin(arrayfun(@(t) string(jsonencode(t)), e), ", ") + "]";
    end
end
if any(parts ~= "null")
    lbd_write_attr(did, 'point_elements', "[" + strjoin(parts, ", ") + "]");
end
labels = strings(1, n);
if isfield(v, 'PointLabels'), labels(1:numel(v.PointLabels)) = v.PointLabels; end
if any(strlength(labels) > 0)
    parts = arrayfun(@(t) string(jsonencode(t)), labels);
    parts(strlength(labels) == 0) = "null";
    lbd_write_attr(did, 'point_labels', "[" + strjoin(parts, ", ") + "]");
end
end
