// The warning of the Styles page's Files using it… window (src/styleUsersCount.ts), review 30e #13:
// it counts only files known to have other settings, never those not compared or being measured.
import assert from "node:assert/strict";
import { test } from "node:test";

import { otherSettingsCount } from "../src/styleUsersCount.ts";

const diff = [{ setting: "rcparams.font.size", file: 9, computer: 11 }];

test("counts the compared files with other settings that can be ticked", () => {
  const groups = [
    { group: "same", differences: [], files: [{}, {}] },
    { group: "other", differences: diff, files: [{}, { writing: true }, {}] },
    { group: "other", problem: "its saved style was made by an older LBD", files: [{}, {}] },
  ];
  assert.equal(otherSettingsCount(groups), 2);
});

test("none when no group was compared", () => {
  assert.equal(otherSettingsCount([{ group: "other", problem: "damaged", files: [{}] }]), 0);
  assert.equal(otherSettingsCount([]), 0);
});
