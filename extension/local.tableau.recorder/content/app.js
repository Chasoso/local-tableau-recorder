const el = (id) => document.getElementById(id),
  key = "recorder-v1",
  stopwatchKey = "recorder-stopwatch-v1";
const stopwatchIcon = `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="#666666">
  <circle cx="8" cy="9.2" r="5.1" stroke-width="1.4"/>
  <path stroke-width="1.5" stroke-linecap="square" d="M6 1.7h4M8 6v3l2.4 1.35M11.7 4.6l1.1-1.1"/>
</svg>`;
const isWindows = /Windows/i.test(navigator.userAgent),
  installCommand = isWindows ? "Install.cmd" : "Install.command",
  startCommand = isWindows ? "Start.cmd" : "Start.command",
  openStartFolder = isWindows
    ? "エクスプローラーでフォルダを開き、Start.cmdを実行してください。起動すると自動で記録を始めます。"
    : "Finderで次のフォルダを開き、Start.commandを実行してください。起動すると自動で記録を始めます。",
  copiedStartFolder = isWindows
    ? "フォルダのパスをコピーしました。エクスプローラーのアドレスバーに貼り付けて Enter を押してください。"
    : "フォルダのパスをコピーしました。Finderで ⌘⇧G を押して貼り付けてください。";
let logs = [],
  shown = [],
  limit = 50,
  ws,
  active = false,
  epoch = 0,
  detach = [],
  timer,
  ctx = {},
  startPending = false,
  promptWatch,
  promptWatchBusy = false,
  stopwatchTick;
let stopwatchState, stopwatchRevision = 0;
try {
  logs = JSON.parse(localStorage.getItem(key) || "[]");
} catch {
  el("warn").textContent = "履歴を読み込めません。";
}
try {
  stopwatchState = normalizeStopwatchState(
    JSON.parse(localStorage.getItem(stopwatchKey) || "null"),
  );
} catch {
  stopwatchState = normalizeStopwatchState(null);
}
const expanded = new WeakSet();
function historyRow(r) {
  const a = document.createElement("article");
  a.dataset.type = r.action;
  a.innerHTML = `<details><summary><div class="top"><b></b><span class="field"></span><time></time></div><div class="sub"><span></span><em></em><span></span></div></summary><div class="full"></div></details>`;
  const get = (selector) => a.querySelector(selector);
  const details = get("details");
  details.open = expanded.has(r);
  details.ontoggle = () => {
    if (a.isConnected) details.open ? expanded.add(r) : expanded.delete(r);
  };
  get("b").textContent = r.action;
  const field = get(".field");
  const parts = r.field.split(" · ");
  const kind = parts[parts.length - 1].toLowerCase();
  if (parts.length > 1 && ["continuous", "discrete"].includes(kind)) {
    field.dataset.kind = kind;
    field.title = r.field + (kind === "continuous" ? "（連続）" : "（不連続）");
    field.textContent = parts[0];
  } else {
    field.textContent = r.field;
    field.title = r.field;
  }
  const when = new Date(r.time);
  get("time").dateTime = r.time;
  get("time").textContent = when.toLocaleTimeString("ja-JP", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  });
  get("time").title = when.toLocaleString("ja-JP");
  const lines = r.detail ? r.detail.split(" ｜ ") : [];
  const context = [r.book, r.sheet].filter(Boolean).join(" / ");
  const sub = get(".sub");
  sub.firstElementChild.textContent = lines[0] || context;
  if (lines.length > 1)
    get("em").textContent = "ほか " + (lines.length - 1) + " 件";
  sub.lastElementChild.textContent = lines.length ? r.sheet : "";
  if (!sub.textContent) sub.remove();
  const full = get(".full");
  for (const text of [r.field, ...lines]) {
    const line = document.createElement("div");
    line.textContent = text;
    full.append(line);
  }
  const meta = document.createElement("small");
  meta.textContent = [get("time").title, context].filter(Boolean).join("　");
  full.append(meta);
  return a;
}
function render() {
  const q = el("search").value.trim().toLowerCase();
  shown = logs.filter((r) =>
    Object.values(r).join(" ").toLowerCase().includes(q),
  );
  el("count").textContent =
    "履歴 " + shown.length + " / " + logs.length + " 件";
  el("empty").hidden = !!shown.length;
  el("empty").textContent = logs.length
    ? "該当する履歴はありません。"
    : "履歴はありません。";
  el("more").hidden = limit >= shown.length;
  el("list").replaceChildren();
  for (const r of shown.slice(0, limit)) {
    el("list").append(historyRow(r));
  }
  for (const id of ["copy", "csv", "json", "clear"])
    el(id).disabled = id === "clear" ? !logs.length : !shown.length;
}
function save() {
  try {
    localStorage.setItem(key, JSON.stringify(logs));
  } catch {
    el("warn").textContent =
      "永続保存できません。閉じる前に履歴を出力してください。";
  }
  el("manual").hidden = true;
  render();
}
function updateStopwatchDisplay() {
  el("stopwatchTime").textContent = formatStopwatchElapsed(
    stopwatchElapsedMs(stopwatchState),
  );
}
function renderStopwatch() {
  const running = stopwatchState.startedAtMs !== null;
  const visible = stopwatchState.visible;
  const toggle = el("timerToggle");
  const control = el("stopwatchControl");
  el("stopwatchPanel").hidden = !visible;
  toggle.setAttribute("aria-expanded", String(visible));
  toggle.dataset.running = String(running);
  toggle.setAttribute("aria-label", visible ? "タイマーを隠す" : "タイマーを表示");
  toggle.title = visible ? "タイマーを隠す" : "タイマーを表示";
  control.textContent = running ? "Ⅱ" : "▶";
  const controlLabel = running
    ? "一時停止"
    : stopwatchState.elapsedMs > 0
      ? "計測再開"
      : "計測開始";
  control.setAttribute("aria-label", controlLabel);
  control.title = controlLabel;
  el("stopwatchReset").disabled = !running && stopwatchState.elapsedMs === 0;
  updateStopwatchDisplay();
  clearInterval(stopwatchTick);
  stopwatchTick = undefined;
  if (running && visible) stopwatchTick = setInterval(updateStopwatchDisplay, 250);
}
function saveStopwatch() {
  stopwatchRevision++;
  try {
    localStorage.setItem(stopwatchKey, JSON.stringify(stopwatchState));
  } catch {
    el("warn").textContent = "タイマー状態を保存できません。";
  }
  renderStopwatch();
  void writeStopwatchToHelper(stopwatchState);
}
function toggleStopwatchVisibility() {
  stopwatchState = { ...stopwatchState, visible: !stopwatchState.visible };
  saveStopwatch();
}
async function stopwatchRequest(method, state) {
  if (!window.recorderKey) return null;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 1200);
  try {
    const response = await fetch("http://127.0.0.1:48372/stopwatch", {
      method,
      headers: {
        "X-Recorder-Key": window.recorderKey,
        ...(method === "POST" ? { "Content-Type": "application/json" } : {}),
      },
      ...(method === "POST" ? { body: JSON.stringify(state) } : {}),
      signal: controller.signal,
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
    });
    if (!response.ok) return null;
    return await response.json();
  } catch {
    return null;
  } finally {
    clearTimeout(timeout);
  }
}
async function writeStopwatchToHelper(state) {
  await stopwatchRequest("POST", state);
}
async function restoreStopwatchFromHelper() {
  const revision = stopwatchRevision;
  const result = await stopwatchRequest("GET");
  if (!result || revision !== stopwatchRevision) return;
  if (result.state == null) {
    if (
      stopwatchState.elapsedMs > 0 ||
      stopwatchState.startedAtMs !== null ||
      stopwatchState.visible
    )
      await writeStopwatchToHelper(stopwatchState);
    return;
  }
  stopwatchState = normalizeStopwatchState(result.state);
  try {
    localStorage.setItem(stopwatchKey, JSON.stringify(stopwatchState));
  } catch {}
  renderStopwatch();
}
el("timerToggle").onclick = toggleStopwatchVisibility;
el("stopwatchControl").onclick = () => {
  stopwatchState =
    stopwatchState.startedAtMs === null
      ? startStopwatch(stopwatchState)
      : pauseStopwatch(stopwatchState);
  saveStopwatch();
};
el("stopwatchReset").onclick = () => {
  stopwatchState = resetStopwatch(stopwatchState);
  saveStopwatch();
};
function record(...entries) {
  if (!active || !entries.length) return;
  for (const [action, field, detail = ""] of entries)
    logs.unshift({
      time: new Date().toISOString(),
      ...ctx,
      action,
      field,
      detail,
    });
  logs.length = Math.min(logs.length, 3000);
  save();
}
el("more").onclick = () => {
  limit += 50;
  render();
};
el("search").oninput = () => {
  limit = 50;
  render();
};
el("clear").onclick = () => {
  if (confirm("検索対象外も含め、履歴をすべて消去しますか？")) {
    logs = [];
    save();
  }
};
async function helperAvailable(timeoutMs = 3500) {
  if (!window.recorderKey) return false;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch("http://127.0.0.1:48372/state", {
      headers: { "X-Recorder-Key": window.recorderKey },
      signal: controller.signal,
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
    });
    return response.ok || response.status === 503;
  } catch {
    return false;
  } finally {
    clearTimeout(timeout);
  }
}
function closeStartPrompt() {
  clearInterval(promptWatch);
  promptWatch = undefined;
  el("startPrompt").hidden = true;
  el("toggle").focus();
}
function watchForHelper() {
  clearInterval(promptWatch);
  promptWatch = setInterval(async () => {
    if (promptWatchBusy || el("startPrompt").hidden) return;
    promptWatchBusy = true;
    try {
      const available = await helperAvailable(1200);
      if (!el("startPrompt").hidden && available) {
        closeStartPrompt();
        beginRecording();
      }
    } finally {
      promptWatchBusy = false;
    }
  }, 1500);
}
async function copyStartFolder() {
  const folder = window.recorderStartFolder;
  if (!folder) {
    el("promptStatus").textContent =
      `場所が未設定です。${installCommand} を再実行してください。`;
    return;
  }
  try {
    await navigator.clipboard.writeText(folder);
  } catch {
    const area = document.createElement("textarea");
    area.value = folder;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.left = "-10000px";
    document.body.append(area);
    area.select();
    const copied = document.execCommand("copy");
    area.remove();
    if (!copied) {
      el("promptStatus").textContent =
        "コピーできません。表示されたパスを選択してコピーしてください。";
      return;
    }
  }
  el("promptStatus").textContent = copiedStartFolder;
}
function csv() {
  const quote = (value) => {
    const v = String(value ?? "");
    return '"' + (/^[\s]*[=+@-]/.test(v) ? "'" : "") + v.replaceAll('"', '""') + '"';
  };
  return [
    "日時(UTC),ブック,シート,操作,対象,詳細",
    ...shown.map((r) =>
      [r.time, r.book, r.sheet, r.action, r.field, r.detail]
        .map(quote)
        .join(","),
    ),
  ].join("\r\n");
}
async function exportFile(format) {
  const button = el(format);
  const buttonLabel = button.querySelector(".action-label");
  const label = format.toUpperCase() + " 保存";
  const content = format === "csv"
    ? "\ufeff" + csv()
    : JSON.stringify(shown, null, 2);
  el("warn").textContent = "";
  try {
    if (!window.recorderKey) throw Error(`${installCommand} を実行してください`);
    const response = await fetch("http://127.0.0.1:48372/export", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Recorder-Key": window.recorderKey,
      },
      body: JSON.stringify({ format, content }),
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.error || "保存できませんでした");
    buttonLabel.textContent = format.toUpperCase() + " 保存済み";
    button.title = result.filename;
    setTimeout(() => {
      buttonLabel.textContent = label;
      button.title = label;
    }, 1800);
  } catch (error) {
    el("warn").textContent = error.message || "保存できません。";
    setTimeout(() => (el("warn").textContent = ""), 5000);
  }
}
for (const ext of ["csv", "json"])
  el(ext).onclick = () => exportFile(ext);
el("copy").onclick = async () => {
  const box = el("manual");
  const buttonLabel = el("copy").querySelector(".action-label");
  box.hidden = false;
  box.value = csv();
  box.select();
  try {
    if (!document.execCommand("copy"))
      await navigator.clipboard.writeText(box.value);
    box.hidden = true;
    buttonLabel.textContent = "コピー済み";
    setTimeout(() => (buttonLabel.textContent = "コピー"), 1500);
  } catch {
    box.focus();
    box.select();
  }
};
// Only group differences from a single before/after comparison.
// Separate reads remain separate even when their timestamps are identical.
function recordChanges(events) {
  if (!events.length) return;
  const ordered = [...events].sort(
    (a, b) => Number(/書式/.test(a[0])) - Number(/書式/.test(b[0])),
  );
  const [[action, field, detail], ...rest] = ordered;
  const parts = rest.map(([type, target, value]) =>
    type === "種類変更"
      ? target + " の種類変更 " + value
      : [type, target, value].join(" "),
  );
  record([action, field, [detail, ...parts].join(" ｜ ")]);
}
let lastBookSettings;
function observeSettings(token) {
  const status = el("extra");
  if (!window.recorderKey) {
    status.textContent =
      `詳細記録は未設定です。${installCommand} を実行してください。`;
    return;
  }
  let last,
    busy = false;
  async function poll() {
    if (busy || token !== epoch) return;
    busy = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5500);
    try {
      const r = await fetch("http://127.0.0.1:48372/state", {
        headers: { "X-Recorder-Key": window.recorderKey },
        signal: controller.signal,
        cache: "no-store",
        credentials: "omit",
        redirect: "error",
      });
      const current = await r.json();
      if (token !== epoch) return;
      if (
        !r.ok ||
        !Array.isArray(current.items) ||
        current.sheet !== ctx.sheet ||
        current.book !== ctx.book
      ) {
        status.textContent =
          r.error ||
          current.error ||
          "詳細記録は未接続です。対象ブックとシートを確認してください。";
        return;
      }
      const bookItems = current.items.filter(
        (item) => item.scope === "workbook",
      );
      const sheetItems = current.items.filter(
        (item) => item.scope !== "workbook",
      );
      const bookEvents =
        current.bookIdentity &&
        lastBookSettings?.identity === current.bookIdentity
          ? settingChanges(lastBookSettings.items, bookItems)
          : [];
      if (last?.identity === current.identity) {
        recordChanges([
          ...bookEvents,
          ...settingChanges(last.items, sheetItems),
        ]);
      } else {
        recordChanges(bookEvents);
        record(
          ...sheetItems
            .filter((item) => item.baseline !== false)
            .map((item) => [
              "初期設定",
              item.field,
              item.kind + " ｜ " + item.detail,
            ]),
        );
      }
      lastBookSettings = { identity: current.bookIdentity, items: bookItems };
      current.items = sheetItems;
      last = current;
      status.textContent =
        current.version === "1.4"
          ? "詳細設定を記録中"
          : "並べ替え・リファレンスラインを記録中（旧補助プログラム）";
    } catch {
      if (token === epoch)
        status.textContent =
          `配置のみ記録中。詳細記録には ${startCommand} を起動してください。`;
    } finally {
      clearTimeout(timeout);
      busy = false;
    }
  }
  poll();
  return setInterval(poll, 1200);
}
let settingsTimer;
function uniqueFilters(filters) {
  const unique = new Map();
  for (const filter of filters) {
    const key = [
      filter.fieldId || filter.fieldName,
      filter.worksheetName || "",
      filter.filterType || "",
    ].join("|");
    unique.set(key, filter);
  }
  return [...unique.values()];
}
function displayValue(value) {
  if (value == null) return "Null";
  if (typeof value === "object")
    return String(
      value.hasAlias && value.aliasValue != null
        ? value.aliasValue
        : value.formattedValue ?? value.value ?? value.nativeValue ?? "",
    );
  return String(value);
}
function selectedMarksText(collection) {
  const rows = [];
  for (const table of collection?.data || []) {
    const names = (table.columns || []).map(
      (column) => column.fieldName || column.caption || column.name || "値",
    );
    for (const row of table.data || [])
      rows.push(
        names
          .map((name, index) => name + "=" + displayValue(row[index]))
          .join(", "),
      );
  }
  const shownRows = rows.slice(0, 500);
  return rows.length
    ? rows.length + "件: " + shownRows.join(" ｜ ") +
        (rows.length > shownRows.length
          ? " ｜ ほか " + (rows.length - shownRows.length) + " 件"
          : "")
    : "選択解除（0件）";
}
function bind(reason) {
  clearInterval(settingsTimer);
  el("extra").textContent = "";
  const token = ++epoch;
  clearInterval(timer);
  detach.splice(0).forEach((fn) => {
    try {
      fn();
    } catch {}
  });
  const wb = ws.workbook,
    s = wb?.activeSheet;
  ctx = { book: wb?.name || "", sheet: s?.name || "" };
  el("note").textContent = "";
  if (!active) return;
  record([reason, ctx.sheet || ctx.book || "ブックなし"]);
  settingsTimer = observeSettings(token);
  if (!s) return;
  const isDashboard = s.sheetType === "dashboard";
  const sheets = isDashboard ? [s] : s.getVisualSpecificationAsync ? [s] : [];
  const eventSheets = isDashboard ? s.worksheets || [] : sheets;
  if (!sheets.length) {
    el("note").textContent =
      "このビューの詳細状態をTableau APIから取得できません。";
    return;
  }
  let busy = false,
    pending = false,
    unsupported = false;
  const previous = new Map(),
    selection = new Map(),
    selectionBusy = new Set(),
    selectionPending = new Set();
  const sheetKey = (sheet) => sheet.name || String(sheet.id || "");
  function recordForSheet(sheet, entries) {
    const prefix = isDashboard && sheet !== s ? sheet.name + " / " : "";
    recordChanges(
      entries.map(([action, field, detail]) => [
        action,
        prefix + field,
        detail,
      ]),
    );
  }
  async function readSelection(sheet, event) {
    const id = sheetKey(sheet);
    if (!sheet.getSelectedMarksAsync) return;
    if (selectionBusy.has(id)) {
      selectionPending.add(id);
      return;
    }
    selectionBusy.add(id);
    try {
      const selected = event?.getMarksAsync
        ? await event.getMarksAsync()
        : await sheet.getSelectedMarksAsync();
      const detail = selectedMarksText(selected);
      if (token !== epoch) return;
      const before = selection.get(id);
      selection.set(id, detail);
      if (event && before !== detail)
        recordForSheet(sheet, [
          ["選択変更", "選択マーク", before === undefined ? detail : before + " → " + detail],
        ]);
    } catch {
      if (event && token === epoch)
        recordForSheet(sheet, [
          ["選択変更", "選択マーク", "選択値の取得にTableau APIが対応していません"],
        ]);
    } finally {
      selectionBusy.delete(id);
      if (selectionPending.delete(id) && token === epoch)
        setTimeout(() => readSelection(sheet), 0);
    }
  }
  async function read() {
    if (token !== epoch) return;
    if (busy) {
      pending = true;
      return;
    }
    busy = true;
    try {
      let dashboardFilters = [];
      if (isDashboard && s.getFiltersAsync) {
        try {
          dashboardFilters = await s.getFiltersAsync();
        } catch {
          unsupported = true;
        }
      }
      for (const sheet of sheets) {
        if (token !== epoch) return;
        let filters = isDashboard ? dashboardFilters : [],
          filterOK = true;
        if (!isDashboard) {
          try {
            filters = sheet.getFiltersAsync ? await sheet.getFiltersAsync() : [];
          } catch {
            filterOK = false;
            unsupported = true;
          }
        }
        if (token !== epoch) return;
        filters = uniqueFilters(filters);
        const spec = sheet.getVisualSpecificationAsync
          ? await sheet.getVisualSpecificationAsync()
          : { rowFields: [], columnFields: [], marksSpecifications: [] };
        if (token !== epoch) return;
        const next = snapshot(spec, filters, sheet),
          id = sheetKey(sheet),
          before = previous.get(id);
        if (!filterOK && before) {
          next.fields.push(
            ...before.fields.filter((field) => field.place === "フィルター"),
          );
          next.filters = before.filters;
        }
        const events = before
          ? changes(before, next)
          : next.fields.map((field) => [
              "初期配置",
              describe(field),
              locationOf(field),
            ]);
        if (before) recordForSheet(sheet, events);
        else if (!isDashboard) record(...events);
        previous.set(id, next);
        if (!isDashboard && !selection.has(id)) readSelection(sheet);
      }
      el("note").textContent = unsupported
        ? "一部の状態をTableau APIから取得できません。"
        : "";
    } catch (e) {
      if (token === epoch)
        el("note").textContent = "ビューの状態を再取得中です。" + e.message;
    } finally {
      busy = false;
      if (pending && token === epoch) {
        pending = false;
        setTimeout(read, 100);
      }
    }
  }
  async function start() {
    if (!isDashboard)
      for (const sheet of eventSheets) await readSelection(sheet);
    if (token !== epoch) return;
    for (const sheet of eventSheets) {
      for (const [name, onChange] of [
        ["SummaryDataChanged", read],
        ["FilterChanged", read],
        ["MarkSelectionChanged", (event) => readSelection(sheet, event)],
      ]) {
        try {
          detach.push(
            sheet.addEventListener(tableau.TableauEventType[name], (event) => {
              if (token === epoch) onChange(event);
            }),
          );
        } catch {
          unsupported = true;
        }
      }
    }
    read();
    timer = setInterval(read, 900);
  }
  start();
}
function beginRecording() {
  active = true;
  el("state").textContent = "● 記録中";
  el("state").classList.add("live");
  setRecordingButton(true);
  bind("開始");
}
function setRecordingButton(recording) {
  const button = el("toggle");
  const label = recording ? "記録を停止" : "記録を開始";
  button.dataset.recording = String(recording);
  button.querySelector(".header-action-label").textContent = label;
  button.setAttribute("aria-label", label);
  button.title = label;
}
el("cancelLaunch").onclick = closeStartPrompt;
el("copyStartFolder").onclick = copyStartFolder;
el("toggle").onclick = async () => {
  if (active) {
    record(["停止", "記録を停止"]);
    active = false;
    lastBookSettings = undefined;
    el("state").textContent = "停止中";
    el("state").classList.remove("live");
    setRecordingButton(false);
    bind("停止");
    return;
  }
  if (startPending) return;
  startPending = true;
  el("toggle").disabled = true;
  try {
    if (await helperAvailable()) {
      beginRecording();
      return;
    }
    el("promptMessage").textContent = window.recorderKey
      ? openStartFolder
      : `起動設定がありません。${installCommand}を実行してください。`;
    el("startFolderLabel").textContent = `${startCommand} があるフォルダ`;
    el("startFolderPath").textContent =
      window.recorderStartFolder || "場所が未設定です";
    el("copyStartFolder").disabled = !window.recorderStartFolder;
    el("promptStatus").textContent = !window.recorderKey
      ? ""
      : window.recorderStartFolder
        ? isWindows
          ? "フォルダを開いたら Start.cmd をダブルクリックしてください。"
          : "Finderで ⌘⇧G を押し、コピーしたフォルダのパスを貼り付けます。"
        : `場所が未設定です。${installCommand} を再実行してください。`;
    el("startPrompt").hidden = false;
    el("copyStartFolder").focus();
    watchForHelper();
  } finally {
    startPending = false;
    el("toggle").disabled = false;
  }
};
render();
renderStopwatch();
void restoreStopwatchFromHelper();
(async () => {
  try {
    await tableau.extensions.initializeAsync();
    const hasTitleBarTimer = await registerTitleBarItem(
      tableau,
      "ストップウォッチ",
      stopwatchIcon,
      toggleStopwatchVisibility,
    );
    el("timerToggle").hidden = hasTitleBarTimer;
    ws = tableau.extensions.workspaceContent;
    if (!ws) throw Error("workspaceContent がありません。");
    ws.addEventListener(tableau.TableauEventType.WorkbookChanged, () =>
      bind("ブック変更"),
    );
    ws.addEventListener(tableau.TableauEventType.ActiveSheetChanged, () =>
      bind("シート変更"),
    );
    bind();
    el("state").textContent = "停止中";
    el("toggle").disabled = false;
  } catch (e) {
    el("state").textContent = "未接続";
    el("note").textContent =
      "Tableau Desktop の操作レコーダーから開いてください。" + e.message;
  }
})();
