// The editor: holds the recipe, asks the server to draw it, and lets the user change it. This module
// starts the page and ties its controls, and an application shell's commands, to what the others do.
import { getJson } from "./api.js";
import { baseChanges } from "./controls.js";
import { visitOf } from "./prefs.js";
import { stepBack, stepForward } from "./history.js";
import { forgetOthers } from "./thumbs.js";
import { $, dom, storage, s, edited, typing, typingAnywhere } from "./state.js";
import { mayLeave, tellHost, handFiles } from "./shell.js";
import { showStatus, showScale } from "./status.js";
import { exportBlocked, syncActions, allowed } from "./actions.js";
import { travel, schedule } from "./draw.js";
import { set } from "./store.js";
import { showStart, choose, begin, browse, backToMap } from "./stage.js";
import { nudge, bindView } from "./view.js";
import { focus, bindFocus } from "./focus.js";
import { prefer, applyPrefs, openSettings, bindLooks } from "./looks.js";
import { saveRecipe, recipeSaved, exportAs, copyPicture, printMap, openRecipe, rememberPicture, fillResolution } from "./files.js";
import { bindImporter, openImporter } from "./import.js";
import { bindLibrary } from "./library.js";
import { bindMode } from "./mode.js";
import { bindStops } from "./stops.js";
import { bindShortcuts, openShortcuts } from "./shortcuts.js";
import { bindTour, startTour } from "./tour.js";
import { bindWelcome, askForTerms, whenAgreed } from "./welcome.js";
import { bindPacks, openPacks, addData } from "./packs.js";
import { keyLabel, onWindows } from "./keys.js";

const menus = [dom.exportMenu, dom.displayMenu];       // the toolbar's drop-down menus

// The toolbar, the first screen's buttons, the menus, and the keys that are the page's own. In this order:
// Escape closes an open menu before it does anything else, and the first listener leaves it to the menus.
function bindControls() {
  bindScreens();
  bindMenus();
  bindEditing();
}

// Moving between the first screen and the map, and the resolutions.
function bindScreens() {
  fillResolution(dom.previewDpi, s.options.previewDpi, "previewDpi");
  fillResolution(dom.exportDpi, s.options.exportDpi, "exportDpi");
  dom.previewDpi.addEventListener("change", () => { if (s.started) schedule(0); });
  dom.fresh.addEventListener("click", () => { if (allowed().fresh) browse(); });      // the map stays behind it: nothing to ask
  dom.backToMap.addEventListener("click", backToMap);
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || document.querySelector("dialog[open]") || !dom.tour.hidden || menus.some((menu) => menu.open)) return;
    if (s.browsing && s.started) backToMap();
    else if (s.focused) focus(false);
  });
  for (const button of [dom.openFromGallery, dom.openFromWork]) button.addEventListener("click", () => dom.open.click());
  $("start-template").addEventListener("click", begin);
  $("back-to-templates").addEventListener("click", () => choose(s.chosen ?? s.options.templates[0]?.id));
  $("show-templates").addEventListener("click", () => choose(s.chosen ?? s.options.templates[0]?.id));
}

// The toolbar's drop-down menus, and Open, which asks first about changes not saved.
function bindMenus() {
  // A menu closes on a click elsewhere and on Escape; the export menu also once something in it is chosen.
  dom.exportMenu.addEventListener("click", (event) => { if (event.target.closest("button")) dom.exportMenu.open = false; });
  document.addEventListener("click", (event) => { for (const menu of menus) if (!menu.contains(event.target)) menu.open = false; });
  document.addEventListener("keydown", (event) => {
    const open = menus.find((menu) => menu.open);
    if (event.key !== "Escape" || !open) return;
    open.open = false;
    open.querySelector("summary").focus();
  });
  // Asked before the file chooser comes up, so nothing is chosen only to be refused. Once a shell has
  // asked, the chooser is brought up again with the question already settled.
  let answered = false;
  dom.open.addEventListener("click", (event) => {
    if (answered) { answered = false; return; }
    if (!mayLeave(() => { answered = true; dom.open.click(); })) event.preventDefault();
  });
  // A browser tab can be closed or reloaded with changes in it; a shell asks at its own window instead.
  if (!s.options.hosted) window.addEventListener("beforeunload", (event) => { if (edited()) event.preventDefault(); });
  dom.open.addEventListener("change", (event) => {
    const [file] = event.target.files;
    if (file) {
      handFiles("chosen", [file]);         // the Windows shell keeps where it came from, to save over it
      openRecipe(file.name, file.text());
    }
    event.target.value = "";
  });
  // Files dropped on the window: the Windows shell opens maps and adds data from them, as the macOS shell does with its own drops.
  window.addEventListener("dragover", (event) => { if (event.dataTransfer?.types.includes("Files") && window.chrome?.webview) event.preventDefault(); });
  window.addEventListener("drop", (event) => {
    if (!window.chrome?.webview) return;
    event.preventDefault();                    // as dragover was: never a navigation to the file, which would drop the map
    const files = [...(event.dataTransfer?.files ?? [])];
    if (files.length && !handFiles("dropped", files)) showStatus("這個視窗收不到拖進來的檔案，請用「檔案 → 打開」或「安裝圖資⋯」");
  });
}

// Drawing, saving, undoing, printing and exporting.
function bindEditing() {
  dom.refresh.addEventListener("click", () => schedule(0));
  dom.auto.addEventListener("change", () => { if (dom.auto.checked) schedule(0); });
  dom.save.addEventListener("click", () => saveRecipe());
  dom.undo.addEventListener("click", () => travel(stepBack));
  dom.redo.addEventListener("click", () => travel(stepForward));
  dom.print.addEventListener("click", printMap);
  // Undo is offered while a text box is in use (it undoes the typing), so the buttons follow where the cursor is.
  dom.form.addEventListener("focusin", syncActions);
  dom.form.addEventListener("focusout", () => setTimeout(syncActions));
  $("importer").addEventListener("focusin", syncActions);
  $("importer").addEventListener("focusout", () => setTimeout(syncActions));
  // A shell's Edit menu has these keys; in a browser the page listens for them itself.
  if (!s.options.hosted) window.addEventListener("keydown", (event) => {
    if (!(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== "z" || typingAnywhere()) return;      // the browser undoes typing itself
    event.preventDefault();
    travel(event.shiftKey ? stepForward : stepBack);
  });
  $("settings-tour").addEventListener("click", () => { dom.settings.close(); if (allowed().tour) startTour(); });
  $("settings-shortcuts").addEventListener("click", () => { dom.settings.close(); openShortcuts(); });
  // The help is a document the shell shows in a window of its own (the Help menu does the same): only in the application.
  $("settings-help").hidden = !s.options.hosted;
  $("settings-help").addEventListener("click", () => { dom.settings.close(); tellHost("help", {}, true); });
  dom.exportPng.addEventListener("click", () => exportAs("png"));
  dom.exportCopy.addEventListener("click", () => { dom.exportMenu.open = false; copyPicture(); });
  dom.exportPdf.addEventListener("click", () => exportAs("pdf"));
}

// A shell's menu command does what the control on the page does, when that is allowed now: [what, the permission it needs].
function hostCommands() {
  const press = (control) => () => control.click();
  return { new: [press(dom.fresh), "fresh"], open: [press(dom.open), "open"],
    save: [() => saveRecipe(), "save"], saveAs: [() => saveRecipe(true), "save"],
    exportPng: [press(dom.exportPng), "export"], exportPdf: [press(dom.exportPdf), "export"], copyPicture: [press(dom.exportCopy), "export"], print: [printMap, "export"],
    refresh: [press(dom.refresh), "refresh"], zoomIn: [press($("zoom-in")), "view"], zoomOut: [press($("zoom-out")), "view"],
    zoomFit: [press($("zoom-fit")), "view"], settings: [openSettings, "settings"],
    togglePanel: [() => prefer("panelOpen", !s.prefs.panelOpen), "panel"], focus: [() => focus(!s.focused), "focus"], tour: [startTour, "tour"],
    packs: [() => openPacks(), "packs"], undo: [() => travel(stepBack), "undo"], redo: [() => travel(stepForward), "redo"] };
}

// The Windows shell's menu keys (shell/windows/AppMenu.cs shows them): in WebView2 a key reaches the page before the
// window's menu, so the page takes them itself, as the macOS shell's menu takes its own. Undo and Redo in a text box
// are the box's. Keys of letters are read in their case: with Shift, the capital.
const WINDOWS_KEYS = { n: "new", o: "open", s: "save", S: "saveAs", e: "exportPng", E: "exportPdf", C: "copyPicture", p: "print",
  z: "undo", Z: "redo", y: "redo", "=": "zoomIn", "+": "zoomIn", "-": "zoomOut", 0: "zoomFit", ",": "settings", F: "focus", "\\": "togglePanel" };
function bindWindowsKeys() {
  if (!s.options.hosted || !window.chrome?.webview) return;
  window.addEventListener("keydown", (event) => {
    if ((event.key === "F5" || event.key === "F1" || event.key === "F11") && !event.ctrlKey && !event.altKey && !event.metaKey) {
      event.preventDefault();
      if (event.repeat) return;                // held down: once
      if (event.key === "F5") return window.chalkmapEditor.run("refresh");
      return tellHost(event.key === "F1" ? "help" : "fullScreen", {}, true);    // the window's full screen, not the page's
    }
    if (!event.ctrlKey || event.altKey || event.metaKey) return;
    const command = WINDOWS_KEYS[event.shiftKey ? event.key.toUpperCase() : event.key.toLowerCase()];
    if (!command || ((command === "undo" || command === "redo") && typingAnywhere())) return;
    event.preventDefault();
    window.chalkmapEditor.run(command);
  });
}

// What an application shell around this page may ask of it. A browser never calls these.
function bindHost() {
  if (s.options.hosted) document.documentElement.dataset.hosted = "true";    // style.css: behave like a program, not a web page
  const commands = hostCommands();
  window.chalkmapEditor = Object.freeze({
    zoomBy: (factor) => { if (allowed().view && Number.isFinite(factor) && factor > 0) nudge({ zoom: factor }); },
    say: (text) => showStatus(String(text)),
    run: (command) => {
      if (!Object.hasOwn(commands, command)) return;
      // A text box hands over what was typed only when it is left; a menu key does not leave it. Undo and
      // Redo stay in the box: there they are about the typing.
      if (typing() && command !== "undo" && command !== "redo") document.activeElement.blur();
      const [act, need] = commands[command];
      if (allowed()[need]) act();
      else if (need === "export") showStatus(exportBlocked());
    },
    // A file opened before the terms are agreed to (from the Finder, at launch) is opened once they are.
    openRecipe: (name, text, offer) => whenAgreed(() => {
      if (!allowed().open) return showStatus(`正在忙，沒有打開 ${name}。等這一步完成後再開一次。`);
      const open = () => openRecipe(String(name), String(text), Number.isInteger(offer) ? offer : null);
      if (mayLeave(open)) open();
    }),
    // Files and folders to add data from: dropped on the window or the icon, or chosen in the shell's panel.
    // Before the terms are agreed to, they wait for it.
    addData: (paths) => whenAgreed(() => {
      if (!Array.isArray(paths)) return;
      const given = paths.filter((path) => typeof path === "string");
      if (allowed().packs) addData(given);
      else showStatus("正在忙，沒有安裝圖資。等這一步完成後再拖一次。");
    }),
    // The shell's answer to "unsaved": the changes are saved or given up, so do what was waiting; or it was cancelled.
    proceed: () => { const action = s.afterLeaving; s.afterLeaving = null; if (action) action(); },
    stay: () => { s.afterLeaving = null; },
    // The window is about to close: take in what is being typed, then say whether there are changes to lose.
    leaving: () => { if (typing()) document.activeElement.blur(); return edited(); },
    saved: (name) => { recipeSaved(String(name)); showStatus(`已儲存 ${name}`); },
    // The file this map was just opened from or saved to, by the key the list of recent files knows it by.
    pictured: (key) => rememberPicture(String(key)),
    // A picture or PDF is written: say so, with a way to find it.
    exported: (name) => showStatus(`已存成 ${name}`, false, () => tellHost("reveal", { ask: ++s.asks }, true)),
    // The files opened or saved lately, newest first, for the start card.
    // `keys` name each file by where it is, so two of the same name keep their own pictures.
    recent: (names, keys) => {
      s.recent = Array.isArray(names) ? names.map((name, index) => ({ name: String(name), key: String(keys?.[index] ?? "") })) : [];
      forgetOthers(storage, s.recent.map((file) => file.key));
      if (s.browsing) showStart();
    },
  });
}

async function start() {
  try {
    s.options = await getJson("/api/options");
  } catch (error) {
    showStatus(`連不上出圖伺服器，無法啟動：${error.message}`);
    return;
  }
  $("version").textContent = `Version ${s.options.version}`;
  bindHost();
  bindView();
  bindFocus();
  bindLooks();
  bindImporter();
  bindLibrary(openImporter);
  bindMode();
  bindStops();
  bindShortcuts();
  bindTour();
  bindWelcome();
  bindPacks();
  bindWindowsKeys();
  if (onWindows()) dom.statusAction.textContent = "在檔案總管顯示";
  for (const key of document.querySelectorAll("[data-key]")) key.textContent = keyLabel(key.dataset.key);   // keys written in the page
  // The ✕ in a dialog's corner does what its close button at the foot does, whatever that dialog does on closing.
  for (const x of document.querySelectorAll(".dialog-x")) x.addEventListener("click", () => $(x.dataset.closes).click());
  bindControls();
  browse();
  showScale();
  applyPrefs();
  // A link can skip the first screen: #taiwan or #world opens straight into that map. For looking at a
  // build, preferences can follow for that visit only, unsaved: #taiwan&theme=dark&panelSide=left.
  const visit = visitOf(location.hash);
  if (Object.keys(visit.prefs).length) { s.prefs = { ...s.prefs, ...visit.prefs }; s.visiting = true; applyPrefs(); }
  // The terms are asked for whatever opening the map does: an address must never be a way round them.
  try {
    if (visit.place === "taiwan" || (visit.place === "world" && s.options.worldAvailable)) {
      if (visit.place === "world") set(baseChanges("world", s.options));
      begin();
    }
  } finally {
    await askForTerms();
  }
}

start();
