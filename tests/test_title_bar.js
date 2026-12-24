const assert = require("node:assert/strict");
const {
  registerTitleBarItem,
} = require("../extension/local.tableau.recorder/content/model.js");

async function main() {
  let listener;
  let clicked = 0;
  let registered;
  let removed = 0;
  const tableau = {
    ApiMenuType: { DialogTitleBar: "dialog-title-bar" },
    MenuIconType: { Svg: "svg" },
    TableauEventType: { MenuItemClicked: "menu-item-clicked" },
    extensions: {
      ui: {
        addEventListener(type, callback) {
          assert.equal(type, "menu-item-clicked");
          listener = callback;
          return () => removed++;
        },
        async appendMenuItemAsync(target, item) {
          registered = { target, item };
          return "stopwatch-item";
        },
      },
    },
  };

  const wasRegistered = await registerTitleBarItem(
    tableau,
    "ストップウォッチ",
    "<svg>timer</svg>",
    () => clicked++,
  );
  assert.equal(wasRegistered, true);
  assert.deepEqual(registered, {
    target: "dialog-title-bar",
    item: {
      displayName: "ストップウォッチ",
      icon: { type: "svg", contents: "<svg>timer</svg>" },
    },
  });
  listener({ target: "worksheet-context-menu", menuItemId: "stopwatch-item" });
  listener({ target: "dialog-title-bar", menuItemId: "another-item" });
  assert.equal(clicked, 0);
  listener({ target: "dialog-title-bar", menuItemId: "stopwatch-item" });
  assert.equal(clicked, 1);
  assert.equal(removed, 0);

  assert.equal(await registerTitleBarItem({}, "時計", "<svg/>", () => {}), false);

  let failureRemoved = 0;
  const rejected = {
    TableauEventType: { MenuItemClicked: "menu-item-clicked" },
    extensions: {
      ui: {
        addEventListener() {
          return () => failureRemoved++;
        },
        async appendMenuItemAsync() {
          throw new Error("not supported");
        },
      },
    },
  };
  assert.equal(await registerTitleBarItem(rejected, "時計", "<svg/>", () => {}), false);
  assert.equal(failureRemoved, 1);
  console.log("title bar tests passed");
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
