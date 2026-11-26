1. *A data point with a shape.* `shape` says what one data point is: a vector of 3, a 2 × 2
   matrix. The data's dimensions are the value's axes first (voltage), then the data point's.
2. *Its axes are only what was swept:* both values lie on `voltage` alone; the data point's size
   is `point_shape` (MATLAB `PointShape`).
3. *Elements* name the positions in a data point: `x y z`, or a list per dimension for a matrix.
   LBD Viewer shows them instead of the numbers 0, 1, 2.
