// The sheet of keys, brought up with "?" (and from the settings): what the menus and the map answer to.
// The menu keys are the Mac shell's (shell/mac/AppMenu.swift); a browser has Undo and Redo of its own.
import { el } from "./elements.js";
import { $, s, typingAnywhere } from "./state.js";
import { wireDialog, openDialog } from "./dialogs.js";
import { keyLabel } from "./keys.js";

const GROUPS = [
  ["檔案", [["⌘N", "新增"], ["⌘O", "打開"], ["⌘S", "儲存"], ["⇧⌘S", "另存新檔"], ["⌘E", "匯出 PNG"], ["⇧⌘E", "匯出 PDF"],
    ["⇧⌘C", "複製圖片（貼進簡報）"], ["⌘P", "列印"]]],
  ["編輯", [["⌘Z", "還原"], ["⇧⌘Z", "重做"], ["⌘,", "設定"]]],
  ["看地圖", [["⌘+ ／ ⌘−", "放大／縮小"], ["⌘0", "完整範圍"], ["⌘R", "更新預覽"], ["⌥⌘I", "顯示或隱藏設定面板"], ["⇧⌘F", "專注模式"]]],
  ["在地圖上（先點一下地圖）", [["← → ↑ ↓", "平移"], ["+ ／ −", "放大／縮小"], ["拖曳", "平移"], ["滾輪、兩指", "縮放"]]],
  ["量距離、量面積時", [["Enter", "量完"], ["delete", "退回上一點"], ["Esc", "清掉量測"]]],
  ["其他", [["Esc", "離開專注模式、關掉選單或視窗"], ["?", "這張快速鍵表"]]],
];

export function openShortcuts() {
  const sheet = $("shortcuts");
  $("shortcuts-list").replaceChildren(...GROUPS.map(([title, keys]) => el("section", { class: "shortcut-group" }, [
    el("h3", { class: "shortcut-title", text: title }),
    el("dl", { class: "shortcut-keys" }, keys.flatMap(([key, what]) => [el("dt", {}, [el("kbd", { text: key.split(" ／ ").map(keyLabel).join(" ／ ") })]), el("dd", { text: what })])),
  ])));
  $("shortcuts-note").hidden = Boolean(s.options.hosted);      // in a browser the ⌘ keys are the browser's own
  openDialog(sheet);
}

export function bindShortcuts() {
  wireDialog($("shortcuts"), { closers: [$("shortcuts-close")], outside: true });
  window.addEventListener("keydown", (event) => {
    if (event.key !== "?" || event.metaKey || event.ctrlKey || event.altKey || typingAnywhere() || document.querySelector("dialog[open]")) return;
    if (!$("tour").hidden) return;
    event.preventDefault();
    openShortcuts();
  });
}
