% Uses: addValue (Shape, Elements)
voltage = linspace(0, 1, 4);
d = lbd.Dataset("A direction and a 2 × 2 matrix per voltage");
d.addAxis("voltage", voltage, Unit="V");
direction = [cos(voltage') sin(voltage') zeros(4, 1)];                          % 4 × 3
d.addValue("direction", direction, "voltage", Shape=3, Elements=["x" "y" "z"]);
matrix = zeros(4, 2, 2);                                                        % 4 × 2 × 2
for k = 1:4
    matrix(k, :, :) = [1 voltage(k); voltage(k) 1];
end
d.addValue("matrix", matrix, "voltage", Shape=[2 2], Elements={["A" "B"], ["A" "B"]});
d.save("points.lbd");

d = lbd.load("points.lbd");
m = d.Values.matrix;
fprintf("matrix: axes %s data point %s data %s\n", strjoin(m.Axes), mat2str(m.PointShape), mat2str(size(m.Data)));
fprintf("its rows and columns: %s / %s\n", strjoin(m.Elements{1}), strjoin(m.Elements{2}));
fprintf("direction at %.3f V: %s\n", voltage(3), mat2str(d.Values.direction.Data(3, :), 3));
fprintf("matrix at 1 V, row B: %s\n", mat2str(squeeze(m.Data(4, 2, :))'));
