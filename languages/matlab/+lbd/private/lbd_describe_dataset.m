function [shape, dtype] = lbd_describe_dataset(did, name)
% Logical shape (row vector, C order) and LBD dtype name of a dataset.
sp = H5D.get_space(did);
[nd, dims] = H5S.get_simple_extent_dims(sp);
H5S.close(sp);
if nd == 0
    shape = zeros(1, 0);
else
    shape = double(dims(:)');
end
if nargin < 2, name = ""; end
t = H5D.get_type(did);
try
    dtype = typeName(t);
catch err
    H5T.close(t);
    error('lbd:invalid', 'value "%s": %s', name, err.message);
end
H5T.close(t);
if lbd_attr_or(did, 'lbd_bool', 0) == 1
    if dtype ~= "uint8"
        error('lbd:invalid', ['value "%s" is marked as booleans (lbd_bool) but stored as %s; booleans are stored ' ...
            'as uint8 0/1. Reading it as booleans would change its data, so it is refused'], name, dtype);
    end
    dtype = "bool";
end
end

function name = typeName(t)
cls = H5T.get_class(t);
sz = H5T.get_size(t);
if cls == H5ML.get_constant_value('H5T_FLOAT')
    name = "float" + string(8*sz);
elseif cls == H5ML.get_constant_value('H5T_INTEGER')
    if H5T.get_sign(t) == H5ML.get_constant_value('H5T_SGN_NONE')
        name = "uint" + string(8*sz);
    else
        name = "int" + string(8*sz);
    end
elseif cls == H5ML.get_constant_value('H5T_COMPOUND')
    % complex: two floats named r and i, in that order (spec section 3)
    if H5T.get_nmembers(t) ~= 2 || ~strcmp(H5T.get_member_name(t, 0), 'r') || ~strcmp(H5T.get_member_name(t, 1), 'i') ...
            || H5T.get_member_class(t, 0) ~= H5ML.get_constant_value('H5T_FLOAT')
        error('lbd:invalid', 'a compound type that isn''t complex (members r and i, in that order)');
    end
    name = "complex" + string(8*sz);
else
    error('lbd:invalid', 'a value uses an HDF5 type LBD does not support (class %d)', cls);
end
end
