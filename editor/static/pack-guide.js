// How to find a data set's file on the agency's site, step by step with pictures, for when the address the program
// knows (packs.py `direct`) has moved. Over the 圖資管理 dialog; closed, that one is back. Nothing here is a link:
// what to paste is copied (copy.js), and the user goes to the site themselves.
import { $ } from "./state.js";
import { copyButton } from "./copy.js";
import { openDialog, wireDialog } from "./dialogs.js";

const PLATFORM_DATASET = "https://data.gov.tw/dataset/";     // a data set's page on data.gov.tw, by its number

let wired = false;

/** Opens the guide for a part of geomaps/packs.py, as packs.js has it from the server.
 * @param {{dataset: string, number: string}} part */
export function openGuide(part) {
  const dialog = $("pack-guide");
  if (!wired) {
    wireDialog(dialog, { closers: [$("pack-guide-done")] });
    wired = true;
  }
  const search = part.number
    ? [copyButton(PLATFORM_DATASET + part.number, "資料集頁面的網址"), copyButton(part.dataset, "資料集名稱"), copyButton(part.number, "資料集編號")]
    : [copyButton(part.dataset, "資料集名稱")];
  $("pack-guide-search").replaceChildren(...search);
  openDialog(dialog);
  $("pack-guide-done").focus();
}
