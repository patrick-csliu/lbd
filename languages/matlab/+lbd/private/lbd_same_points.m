function same = lbd_same_points(a, b)
%LBD_SAME_POINTS  Point by point, whether A and B (the same size) hold the same number: NaN equals
%   NaN; complex numbers part by part (each part equal, or both NaN). Used by the write-once
%   checks (plan 31).
if ~isreal(a) || ~isreal(b)
    same = sameReal(real(a), real(b)) & sameReal(imag(a), imag(b));
else
    same = sameReal(a, b);
end
end

function same = sameReal(a, b)
same = a == b;
if isfloat(a) || isfloat(b)
    same = same | (isnan(a) & isnan(b));
end
end
