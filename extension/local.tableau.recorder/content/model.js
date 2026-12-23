const roles = {
  color: "色",
  size: "サイズ",
  detail: "詳細",
  label: "ラベル",
  tooltip: "ツールヒント",
  shape: "形状",
  path: "パス",
  angle: "角度",
  geometry: "ジオメトリ",
};
function valueText(value) {
  if (value == null) return "なし";
  if (typeof value === "object") {
    if (value.hasAlias && value.aliasValue != null)
      return String(value.aliasValue);
    if (value.formattedValue != null) return String(value.formattedValue);
    if (value.value != null) return String(value.value);
    if (value.nativeValue != null) return String(value.nativeValue);
    try {
      return JSON.stringify(value);
    } catch {
      return String(value);
    }
  }
  return String(value);
}
function filterDescription(filter) {
  const type = String(filter.filterType || "");
  if (/categorical|hierarchical/i.test(type)) {
    const all = filter.isAllSelected === true;
    const values = (filter.appliedValues || []).map(valueText);
    const mode = filter.isExcludeMode ? "除外" : "含める";
    return [mode, all ? "すべて" : values.length ? values.join(", ") : "選択なし"].join("：");
  }
  if (/range/i.test(type))
    return [
      "範囲",
      valueText(filter.minValue),
      "〜",
      valueText(filter.maxValue),
      filter.includeNullValues ? "（Nullを含む）" : "",
    ].filter(Boolean).join(" ");
  if (/relative/i.test(type))
    return [
      "相対日付",
      valueText(filter.anchorDate),
      filter.periodType,
      filter.rangeType,
      filter.rangeN == null ? "" : String(filter.rangeN),
    ].filter(Boolean).join(" ");
  const values = (filter.appliedValues || []).map(valueText);
  return [type || "フィルター", ...values].join("：");
}
function viewSize(sheet, spec) {
  const state = {};
  const copy = (value) => {
    try {
      return JSON.parse(JSON.stringify(value));
    } catch {
      return String(value);
    }
  };
  for (const key of ["size", "viewSize", "fit", "fitMode", "displaySize", "zoom", "scale"]) {
    try {
      if (sheet?.[key] != null) state[key] = copy(sheet[key]);
    } catch {}
  }
  for (const [key, value] of Object.entries(spec || {}))
    if (/fit|view.?size|zoom|scale/i.test(key) && value != null)
      state[key] = copy(value);
  return Object.keys(state).length ? state : null;
}
function snapshot(spec, filters, sheet) {
  const fields = [];
  function add(f, place) {
    const name = f.name || f.fieldName || f.fieldId;
    const agg = f.aggregation;
    fields.push({
      id: f.fieldId || name,
      name,
      place,
      pos: 1 + fields.filter((x) => x.place === place).length,
      agg,
      kind: f.columnType,
    });
  }
  spec.rowFields.forEach((f) => add(f, "行"));
  spec.columnFields.forEach((f) => add(f, "列"));
  spec.marksSpecifications.forEach((m, i) =>
    m.encodings.forEach((e) =>
      add(e.field, "マーク " + (i + 1) + " / " + (roles[e.type] || e.type)),
    ),
  );
  filters.forEach((f) => add(f, "フィルター"));
  return {
    fields,
    marks: spec.marksSpecifications.map((m) => m.primitiveType),
    filters: filters.map((filter) => ({
      id: filter.fieldId || filter.fieldName,
      field: filter.fieldName || filter.fieldId || "フィルター",
      worksheet: filter.worksheetName || "",
      type: String(filter.filterType || ""),
      detail: filterDescription(filter),
    })),
    viewSize: viewSize(sheet, spec),
  };
}
function describe(f) {
  return [
    f.name,
    ...[f.agg, f.kind].filter(
      (v) => v && !/^(none|unknown|not-specified)$/i.test(v),
    ),
  ].join(" · ");
}
function locationOf(f) {
  return f.place + " [" + f.pos + "]";
}
function settingChanges(old, next) {
  const left = old.slice(),
    right = next.slice(),
    changes = [];
  // Match the same field before using Tableau's positional keys. New encodings
  // can be inserted before existing ones and shift those keys to another field.
  for (const match of [
    (a, b) => a.key === b.key && a.state === b.state && a.field === b.field,
    (a, b) => a.field === b.field && a.kind === b.kind,
    (a, b) => a.key === b.key,
  ]) {
    for (const b of [...right]) {
      const index = left.findIndex((a) => match(a, b));
      if (index < 0) continue;
      const [a] = left.splice(index, 1);
      right.splice(right.indexOf(b), 1);
      if (a.state === b.state && a.field === b.field) continue;
      const label = a.field === b.field ? b.field : a.field + " → " + b.field;
      changes.push([
        b.kind + "変更",
        label,
        a.detail === b.detail
          ? b.detail + "（設定変更）"
          : a.detail + " → " + b.detail,
      ]);
    }
  }
  for (const a of left)
    changes.push([
      a.kind + (a.kind === "並べ替え" ? "解除" : "削除"),
      a.field,
      a.detail,
    ]);
  for (const b of right)
    changes.push([
      b.kind + (b.kind === "並べ替え" ? "設定" : "追加"),
      b.field,
      b.detail,
    ]);
  return changes;
}
function changes(old, now) {
  const out = [],
    left = old.fields.slice(),
    right = now.fields.slice(),
    pairs = [];
  for (const test of [
    (a, b) => a.place === b.place && describe(a) === describe(b),
    (a, b) => a.place === b.place,
    (a, b) => describe(a) === describe(b),
    () => true,
  ]) {
    for (const b of [...right]) {
      const i = left.findIndex((a) => a.id === b.id && test(a, b));
      if (i < 0) continue;
      pairs.push([left.splice(i, 1)[0], b]);
      right.splice(right.indexOf(b), 1);
    }
  }
  for (const [a, b] of pairs) {
    if (a.place !== b.place)
      out.push(["移動", describe(b), locationOf(a) + " → " + locationOf(b)]);
    else if (
      a.pos !== b.pos &&
      pairs.some(
        ([x, y]) =>
          x.place === a.place &&
          y.place === a.place &&
          (x.pos - a.pos) * (y.pos - b.pos) < 0,
      )
    )
      out.push([
        "並べ替え",
        describe(b),
        locationOf(a) + " → " + locationOf(b),
      ]);
    if (describe(a) !== describe(b))
      out.push([
        "変更",
        b.name,
        locationOf(b) + " ｜ " + describe(a) + " → " + describe(b),
      ]);
  }
  left.forEach((a) => out.push(["削除", describe(a), locationOf(a)]));
  right.forEach((b) => out.push(["配置", describe(b), locationOf(b)]));
  for (let i = 0; i < Math.max(old.marks.length, now.marks.length); i++)
    if (old.marks[i] !== now.marks[i])
      out.push([
        "種類変更",
        "マーク " + (i + 1),
        (old.marks[i] || "なし") + " → " + (now.marks[i] || "なし"),
      ]);
  const oldFilters = old.filters || [],
    newFilters = now.filters || [],
    remaining = oldFilters.slice();
  for (const filter of newFilters) {
    const index = remaining.findIndex(
      (item) =>
        item.id === filter.id &&
        item.worksheet === filter.worksheet &&
        item.type === filter.type,
    );
    if (index < 0) {
      out.push(["フィルター設定", filter.field, filter.detail]);
      continue;
    }
    const [before] = remaining.splice(index, 1);
    if (before.detail !== filter.detail)
      out.push([
        "フィルター値変更",
        filter.field,
        before.detail + " → " + filter.detail,
      ]);
  }
  for (const filter of remaining)
    out.push(["フィルター解除", filter.field, filter.detail]);
  const beforeSize = JSON.stringify(old.viewSize || null),
    afterSize = JSON.stringify(now.viewSize || null);
  if (beforeSize !== afterSize)
    out.push([
      "ビュー表示サイズ変更",
      "ビュー",
      (beforeSize === "null" ? "未設定" : beforeSize) +
        " → " +
        (afterSize === "null" ? "未設定" : afterSize),
    ]);
  return out;
}
function normalizeStopwatchState(value) {
  const elapsed = Number(value?.elapsedMs);
  const started = value?.startedAtMs;
  const startedAtMs =
    started == null ? null : Number.isFinite(Number(started)) ? Number(started) : null;
  return {
    elapsedMs: Number.isFinite(elapsed) && elapsed >= 0 ? elapsed : 0,
    startedAtMs,
    visible: value?.visible === true,
  };
}
function stopwatchElapsedMs(state, now = Date.now()) {
  const current = normalizeStopwatchState(state);
  return (
    current.elapsedMs +
    (current.startedAtMs === null
      ? 0
      : Math.max(0, Number(now) - current.startedAtMs))
  );
}
function startStopwatch(state, now = Date.now()) {
  const current = normalizeStopwatchState(state);
  return current.startedAtMs === null
    ? { ...current, startedAtMs: Number(now) }
    : current;
}
function pauseStopwatch(state, now = Date.now()) {
  const current = normalizeStopwatchState(state);
  return current.startedAtMs === null
    ? current
    : { ...current, elapsedMs: stopwatchElapsedMs(current, now), startedAtMs: null };
}
function resetStopwatch(state) {
  return { ...normalizeStopwatchState(state), elapsedMs: 0, startedAtMs: null };
}
function formatStopwatchElapsed(milliseconds) {
  const seconds = Math.floor(Math.max(0, Number(milliseconds) || 0) / 1000);
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const remainder = seconds % 60;
  const two = (value) => String(value).padStart(2, "0");
  return hours
    ? `${two(hours)}:${two(minutes)}:${two(remainder)}`
    : `${two(minutes)}:${two(remainder)}`;
}
async function registerTitleBarItem(tableau, displayName, iconContents, onClick) {
  const ui = tableau?.extensions?.ui;
  const targetMenu = tableau?.ApiMenuType?.DialogTitleBar ?? "dialog-title-bar";
  const eventType = tableau?.TableauEventType?.MenuItemClicked;
  const iconType = tableau?.MenuIconType?.Svg ?? "svg";
  if (!ui?.appendMenuItemAsync || !eventType) return false;

  let removeListener;
  let itemId;
  try {
    removeListener = ui.addEventListener(eventType, (event) => {
      if (itemId && event.target === targetMenu && event.menuItemId === itemId)
        onClick();
    });
    itemId = await ui.appendMenuItemAsync(targetMenu, {
      displayName,
      icon: { type: iconType, contents: iconContents },
    });
  } catch {
    // The shared cleanup below also handles registrations that throw.
  }
  if (itemId) return true;
  removeListener?.();
  return false;
}
if (typeof module !== "undefined" && module.exports)
  module.exports = {
    settingChanges,
    normalizeStopwatchState,
    stopwatchElapsedMs,
    startStopwatch,
    pauseStopwatch,
    resetStopwatch,
    formatStopwatchElapsed,
    registerTitleBarItem,
  };
