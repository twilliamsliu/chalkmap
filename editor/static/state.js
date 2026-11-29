// What the page knows and holds: its elements, everything that changes while it is up, and what can be
// read off that alone. Every other module of the editor works on this.
import { readPrefs, readLook } from "./prefs.js";
import { emptyHistory } from "./history.js";

export const $ = (id) => document.getElementById(id);

export const dom = { form: $("controls"), page: $("page"), preview: $("preview"), frame: $("frame"), desk: $("desk"),
  status: $("status"), message: $("message"), start: $("start"), spots: $("spots"), gallery: $("gallery"), work: $("work"),
  grid: $("template-grid"), paperSize: $("paper-size"), paperTurn: $("paper-turn"), templatesView: $("templates-view"),
  customView: $("custom-view"), galleryStatus: $("gallery-status"), recentHolder: $("recent"), recentList: $("recent-list"),
  openFromGallery: $("open-from-gallery"), openFromWork: $("open-from-work"), scale: $("scale"), exportMenu: $("export-menu"),
  exportNote: $("export-note"), displayMenu: $("display-menu"), display: $("display-list"), rail: $("rail"),
  settings: $("settings"), prefTheme: $("pref-theme"), prefSide: $("pref-side"), togglePanel: $("toggle-panel"),
  togglePanelLabel: $("toggle-panel-label"), prefText: $("pref-text"), prefPointer: $("pref-pointer"), focusBar: $("focus-bar"), focusDock: $("focus-dock"), focusHandle: $("focus-handle"), focusPointer: $("focus-pointer"), focusMeasure: $("focus-measure"), focusMeasureClear: $("focus-measure-clear"), focusMeasureKeep: $("focus-measure-keep"), focusColour: $("focus-colour"),
  focusSize: $("focus-size"), focusStrength: $("focus-strength"), focusReset: $("focus-reset"), focusMode: $("focus-mode"), leaveFocus: $("leave-focus"), pointer: $("pointer"),
  auto: $("auto-update"), refresh: $("refresh"), hint: $("hint"), noteAlert: $("note-alert"), previewDpi: $("preview-dpi"), exportDpi: $("export-dpi"),
  exportPng: $("export-png"), exportPdf: $("export-pdf"), exportCopy: $("export-copy"), save: $("save-recipe"), fresh: $("new-recipe"), open: $("open-recipe"),
  undo: $("undo"), redo: $("redo"), print: $("print-map"), statusAction: $("status-action"), backToMap: $("back-to-map"),
  welcome: $("welcome"), tour: $("tour"), packs: $("packs"), packsList: $("packs-list"), packsResult: $("packs-result"),
  packsChoose: $("packs-choose"), packAlert: $("pack-alert"), startTemplate: $("start-template") };

// The browser's storage, or a stand-in that keeps nothing when storage is turned off.
export const storage = (() => { try { return window.localStorage; } catch { return { getItem: () => null, setItem: () => {} }; } })();
// Everything that changes while the page is up, in one place.
export const s = {
  mode: "map",          // the screen the map is worked on: "map" (the canvas, the map alone) or "sheet" (the paper): mode.js
  measure: { tool: "none", points: [], open: true },   // measuring in focus mode (measure.js): the tool, the points in TM2 metres, whether more may be added
  outlinesAsked: 0,   // counts the requests for county outlines, so only the answer to the latest is used
  options: null,
  recipe: null,
  meta: {},
  timer: null,
  running: false,
  queued: false,
  gesture: null,   // {dx, dy, zoom} in screen pixels and a zoom factor, while the view is being moved
  lastGood: null,   // the last recipe the server drew
  started: false,   // a map is held: drawn, or on its way to being drawn
  browsing: true,   // the first screen is up, over the map if one is held
  draft: null,   // on the first screen: the recipe being picked there, not yet a map
  mapNumber: 0,   // goes up when the map held is replaced, so a drawing of the old one is dropped when it arrives
  shownView: null,   // the view of the drawing on screen
  drawing: null,   // the name of the preview being drawn, to call it off by
  exporting: false,   // a file is being made for export
  opening: false,   // a recipe file is being read and drawn
  stale: false,   // settings changed with automatic updating off: the preview is not this recipe
  failed: false,   // the last drawing did not succeed
  baseline: null,   // the recipe, as text, when it was last opened, saved or first drawn; null before that
  documentName: null,   // the file this map was opened from or saved to, if any
  pendingSave: null,   // the recipe text handed to a shell to save, until it says the file is written
  history: emptyHistory(),   // the recipes before each change made since this map was started or opened
  recent: [],   // in a shell: the files opened or saved lately, newest first, each {name, key}
  focused: false,   // focus mode: only the sheet shows
  stopAt: -1,   // in focus mode, the lesson's stop the map was last taken to (stops.js); -1 before the first
  chosen: null,   // on the first screen: the template picked, by its id
  customising: false,   // on the first screen: setting a map up from scratch, not picking a template
  paper: {},   // on the first screen: the paper size and turn the user picked, kept from one template to the next
  prefs: readPrefs(storage),   // the look and layout this user likes: prefs.js
  look: readLook(storage),   // how the pointer of focus mode looks: prefs.js
  visiting: false,   // preferences came with the link, for this visit only (see start)
  afterLeaving: null,   // in a shell: what to do once it has asked about the unsaved changes and they are saved or given up
  asks: 0,   // counts the requests made of a shell, so each is told apart from the one before
  settle: null,   // the timer that turns a finished gesture into a new view
  adding: false,   // data sets are being added (packs.js): one at a time
};

// Whether closing this map now would lose work: it differs from what was opened, saved or first drawn.
export const edited = () => s.started && s.baseline !== null && JSON.stringify(s.recipe) !== s.baseline;

// True while the user is in a text box of the rail: rebuilding it then would throw away what they typed.
export const typing = () => (dom.form.contains(document.activeElement) || document.activeElement?.classList.contains("inline-edit"))
  && document.activeElement.matches("input[type=text], input[type=number], textarea");

// Typing in any box the Edit menu's Undo is about: the inspector's, a note's, or one in the import dialog.
// (typing() alone decides whether the inspector may be rebuilt: the import dialog's boxes are not in it.)
export const typingAnywhere = () => typing()
  || Boolean(document.activeElement?.closest("dialog.importer[open]") && document.activeElement.matches("input[type=text], input[type=number], textarea"));

export const clone = (value) => JSON.parse(JSON.stringify(value));

// Whether the picture on screen is standing still: nothing on its way to replace it, and it is not being moved.
export const settled = () => !s.running && !s.queued && s.timer === null && !s.gesture;
