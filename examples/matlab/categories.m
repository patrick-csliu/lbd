% Uses: addAxis (Elements), addValue (Categories)
d = lbd.Dataset("Outcome per state");
d.addAxis("state", [], Elements=["A" "B"]);           % named positions: 0 is A, 1 is B
d.addAxis("repeat", 0:4);
outcome = [0 0 1 0 0                                  % state A, five repeats
           1 1 0 1 1];                                % state B
d.addValue("outcome", outcome, ["state" "repeat"], Categories=["low" "high"]);   % 0 low, 1 high
d.save("states.lbd");

d = lbd.load("states.lbd");
names = d.Values.outcome.Categories;
states = d.Axes.state.Elements;
for k = 1:numel(states)
    row = d.Values.outcome.Data(k, :);
    fprintf("state %s: %s\n", states(k), strjoin(names(row + 1)));   % number x is names(x + 1)
end
fprintf("high in B: %d of 5\n", nnz(d.Values.outcome.Data(2, :) == find(names == "high") - 1));
