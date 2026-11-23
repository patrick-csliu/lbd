function lbd_write_attr(loc, name, val, asArray, nd)
% Write an attribute: strings as variable-length UTF-8, numbers per spec. ASARRAY true: texts are
% written as a 1-D array even when there is one (an axis's elements). ND (optional): the number
% of dimensions to store it with, as it was read (lbd_read_attr): 0 a scalar, 1 a list (also of
% one item), 2 a matrix (also of one row); otherwise taken from the value.
if nargin < 4 || isempty(asArray), asArray = false; end
if nargin < 5, nd = []; end
name = char(name);
acpl = H5P.create('H5P_ATTRIBUTE_CREATE');          % the name in UTF-8, as every LBD writes it
H5P.set_char_encoding(acpl, H5ML.get_constant_value('H5T_CSET_UTF8'));
acplCloser = onCleanup(@() H5P.close(acpl));
if ischar(val) || isstring(val) || iscellstr(val)
    if ~isempty(nd), asArray = nd >= 1; end
    t = H5T.copy('H5T_C_S1');
    H5T.set_size(t, 'H5T_VARIABLE');
    H5T.set_cset(t, H5ML.get_constant_value('H5T_CSET_UTF8'));
    if ~asArray && (ischar(val) || (isstring(val) && isscalar(val)))
        sp = H5S.create('H5S_SCALAR');
        buf = {char(val)};
    else
        s = string(val);
        sp = H5S.create_simple(1, numel(s), []);
        buf = cellstr(s(:));
    end
    a = H5A.create(loc, name, t, sp, acpl);
    H5A.write(a, t, buf);
    H5A.close(a); H5S.close(sp); H5T.close(t);
    return
end
if islogical(val), val = int64(val); end
if ~isempty(nd) && (nd == 0 && isscalar(val) || nd == 1 && isvector(val) || nd >= 2 && ndims(val) <= nd)
    % as it was read
elseif isscalar(val)
    nd = 0;
elseif isvector(val)
    nd = 1;
else
    nd = ndims(val);
end
[buf, dims] = lbd_layout(val, nd);
[ft, mt, toClose] = lbd_h5_types(val);
if nd == 0
    sp = H5S.create('H5S_SCALAR');
else
    sp = H5S.create_simple(nd, dims, []);
end
a = H5A.create(loc, name, ft, sp, acpl);
H5A.write(a, mt, buf);
H5A.close(a); H5S.close(sp);
cellfun(@H5T.close, toClose);
end
