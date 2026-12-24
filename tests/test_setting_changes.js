const assert = require("node:assert/strict");
const { settingChanges } = require("../extension/local.tableau.recorder/content/model.js");

function item(field, key, state, detail = state) {
  return { kind: "マークの色", field, key, state, detail };
}

const sales = item("合計(Sales)", "color-slot-0", "orange", "orange palette");
const shifted = settingChanges(
  [sales],
  [
    item("Profit Ratio", "color-slot-0", "blue", "blue palette"),
    item("合計(Sales)", "color-slot-1", "orange", "orange palette"),
  ],
);
assert.deepEqual(shifted, [
  ["マークの色追加", "Profit Ratio", "blue palette"],
]);

const switchedToSolid = settingChanges(
  [item("Profit Ratio", "color-encoding-profit", "continuous", "連続色")],
  [item("シート 1", "mark-color-format", "#75a1c7", "色 = #75a1c7")],
);
assert.deepEqual(switchedToSolid, [
  ["マークの色削除", "Profit Ratio", "連続色"],
  ["マークの色追加", "シート 1", "色 = #75a1c7"],
]);
assert.equal(switchedToSolid.some((change) => change[1].includes("→")), false);

const paletteEdited = settingChanges(
  [item("Profit Ratio", "old-style-rule", "blue", "blue palette")],
  [item("Profit Ratio", "new-style-rule", "orange", "orange palette")],
);
assert.deepEqual(paletteEdited, [
  ["マークの色変更", "Profit Ratio", "blue palette → orange palette"],
]);
