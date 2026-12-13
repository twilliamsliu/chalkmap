# Chalkmap 地理出圖

[![build](https://github.com/twilliamsliu/chalkmap/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/twilliamsliu/chalkmap/actions/workflows/build.yml)

[English](README.md) · **繁體中文**

Chalkmap 地理出圖是給想自己畫地圖、但還不熟悉 GIS 軟體的人用的離線出圖工具。從現成的範本或一張空白地圖開始，
選範圍、選資料、加圖層，用繁體中文寫上標題和標註，就能印出或匯出一張乾淨的地圖，放進報告、講義或簡報。
專注模式能在畫面上指示、圈畫、量距離，展示、引導或上課都用得上。

它以開源的 [RustGIS](https://github.com/opengeos/RustGIS) 當出圖引擎，在 AI 協助下，把一些想法組成一個好上手的應用程式。
整個程式在你自己的 Mac 或 Windows 電腦上執行，用的是臺灣政府開放資料，每張圖都會印出資料來源。免費，而且開放原始碼。

![Chalkmap 的排版出圖畫面：臺灣各鄉鎮市區人口密度，旁邊是圖層設定](docs/images/screenshot-layout.png)

<table>
  <tr>
    <td width="33%"><img src="docs/images/screenshot-templates.png" alt="打開程式時的範本牆"></td>
    <td width="33%"><img src="docs/images/screenshot-focus.png" alt="專注模式：游標下的行政區亮起並顯示名稱"></td>
    <td width="33%"><img src="docs/images/example-new-taipei-aging-index.png" alt="匯出的地圖：新北市各區老化指數"></td>
  </tr>
  <tr>
    <td>從範本開始</td>
    <td>展示與教學用的專注模式</td>
    <td>匯出的成品（新北市各區老化指數）</td>
  </tr>
</table>

## 功能

- **從範本開始**：人口密度、空白地圖、等高線、河川、交通路網、國家公園與保護區、年雨量、測站氣候圖、工廠分布、世界各國；也可以從頭自己設定。
- **縣市或 368 個鄉鎮市區**，用程式內附的數字上色（人口密度、老化指數、扶養比、各產業工廠家數），或用你自己的數字：CSV 檔，或直接從試算表複製貼上。分級可以自訂分界，或用自然斷點、分位數、等距。
- **圖層**：國道、省道、鐵路、高鐵、捷運與車站；國家公園、保護區、重要濕地；土石流與大規模崩塌潛勢；地震震央；河川；氣候分布圖；安裝地形圖資之後還有等高線和地形暈渲。圖層可以拖曳排順序。
- **世界地圖**：可以選投影，國名是繁體中文，可以手動分組上色，也有現成的分組（東協、歐盟）；縣市也能分組（臺灣五大區）。
- **自己的檔案**：KML／KMZ（例如 Google 我的地圖匯出的）、GeoJSON、GPX、壓縮成 zip 的 SHP，或有經緯度（也認得 TWD97）的 CSV。檔案會存進你的地圖檔裡。
- **在圖上標註**：文字、箭頭、線、方框、圓圈，圓圈可以直接輸入地面上的半徑（公里）。
- **排版出圖**：A4、A5、B5 或 16:9 投影片，直式或橫式；圖例、指北針、比例尺、定位圖；黑白影印模式；每組色票都標出色盲分不分得出。
- **匯出與列印**：PNG（印刷用 300 dpi）、PDF、列印，或直接複製圖片貼進簡報。
- **展示與教學用的專注模式**：游標光圈、游標下的縣市亮起來、量距離與面積，還有「專注模式導覽」：事先存好幾個畫面，展示或上課時用簡報筆的 PageDown／PageUp 一站一站切換。
- 介面與地圖都是繁體中文；地圖存成 `.chalkmap` 檔（舊版的 `.geomap` 照樣能開）。

## 安裝

到 [Releases](../../releases) 頁面下載你的系統那一版：

| 系統 | 下載 | 需求 |
|---|---|---|
| Mac | `chalkmap-版本-mac-arm64.zip` | Apple 晶片（M1 之後）、macOS 13 以上。Intel 晶片的 Mac 目前不能用 |
| Windows | `chalkmap-版本-windows-x64.zip` | 64 位元的 Windows 11，或 Windows 10 1809 以上 |

每個系統另有 `…-full.zip`「全套下載」：程式加上能散布的圖資包（目前是河川），只想下載一次的人用。

### Mac

1. 下載 `chalkmap-版本-mac-arm64.zip`。
2. **核對下載的檔案**（建議）。發行說明裡有 zip 的 SHA-256 檢查碼。打開「終端機」，輸入：

   ```sh
   shasum -a 256 ~/Downloads/chalkmap-0.19.0-mac-arm64.zip
   ```

   印出來的那一長串要和發行說明裡的完全一樣。不一樣就不要打開，重新下載。
3. 點兩下 zip 解開，把 **Chalkmap** 拖到「應用程式」資料夾。不要直接在「下載項目」裡開。
4. **第一次打開**。這個程式只有本機（ad hoc）簽章，沒有送 Apple 公證（要付費的 Apple 開發者帳號），所以 macOS 會擋下第一次打開。這是正常的：
   - **macOS 13、14**：在「應用程式」裡按住 Control 點「Chalkmap」（或按右鍵），選「打開」，跳出的視窗再按一次「打開」。
   - **macOS 15 以後**：點兩下打開，跳出警告時按「完成」關掉。打開「系統設定 → 隱私權與安全性」，捲到「安全性」，在 Chalkmap 那一行按「仍要打開」，確認，需要的話輸入密碼。

   之後就跟其他程式一樣，點兩下就能打開。

完整的步驟（含更新與移除）在 [packaging/安裝說明-Mac.md](packaging/安裝說明-Mac.md)。

### Windows

1. 下載 `chalkmap-版本-windows-x64.zip`，在 PowerShell 用 `Get-FileHash` 核對 SHA-256（建議）。
2. 在 zip 上按右鍵 →「內容」→ 勾「解除封鎖」，再「全部解壓縮」。一定要整個解開，不能在 zip 裡直接執行。
3. 打開解出來的「Chalkmap」資料夾，點兩下 `Chalkmap.exe`。
4. **第一次打開**。程式沒有購買程式碼簽章，Windows 會跳出「Windows 已保護您的電腦」。按「其他資訊」→「仍要執行」，之後就不會再問。

完整的步驟（含更新與移除）在 [packaging/安裝說明-Windows.md](packaging/安裝說明-Windows.md)。

**從 0.18.0 更新的人請注意**：0.18.0 的河川是跟著程式一起裝的，0.19.0 起改成自己安裝。更新後在「圖資管理」裝一次河川圖資包就好。

## 安裝圖資

河川和地形的圖資不在程式裡，由你自己安裝、更新或移除；程式不會幫你下載。打開程式裡的「圖資管理」（範本牆左邊，或選單「檔案 → 安裝圖資⋯」），每一份都有下載網址可以複製，下載後拖進來：
把下載的檔案拖進視窗就好，zip 不用解壓縮。程式會在你的電腦上檢查、轉換，存在你自己的資料夾（Mac：`~/Library/Application Support/Chalkmap/packs`；Windows：`%LOCALAPPDATA%\Chalkmap\packs`），更新程式也會保留。

| 用途 | 提供機關 | 要找的資料 |
|---|---|---|
| 河川、河名 | 經濟部水利署 | 本專案發行頁的「河川圖資包」（約 43 MB，機關檔案原樣封裝）；或政府資料開放平臺資料集 **25781**、**25780** |
| 等高線、地形暈渲 | 內政部地政司 | 「全臺灣20公尺網格數值地形模型DTM資料」，政府資料開放平臺（data.gov.tw）資料集 **178729**，「不分幅」全臺的 zip，約 250 MB |

只想下載一次的話，發行頁另有「全套下載」：程式加上能散布的圖資包，解壓後把圖資包拖進「圖資管理」。程式不認得的版本，只要通過檢查，提醒過你之後也可以用，地圖的資料來源會寫實際安裝的版本。

**活動斷層這個版本暫不提供。** 經濟部地質調查及礦業管理中心的活動斷層線資料目前只能在機關網站上瀏覽，沒有提供下載，授權也沒有明確涵蓋再散布。
含有活動斷層的地圖檔仍然打得開，只是斷層不會畫出來。手上有自己取得的斷層線檔，可以當成「自己的檔案」加進地圖。

## 程式做什麼、不做什麼

- **完全在你的電腦上執行。** 視窗和一個本機的小服務溝通，這個服務只聽 127.0.0.1，而且每次啟動都換一組新的通行碼，沒有通行碼的要求一律拒絕。別台電腦、其他程式和其他網頁都用不了它。
- **不收集使用資料、不用帳號、不上傳任何東西。** 你的地圖、數字和檔案都留在你存的地方。
- **不連網。** 只有你按下外部連結時，才會用你的瀏覽器打開那個網站。
- 程式只寫到你自己選的存檔位置，以及它自己的資料夾（Mac：`~/Library/Application Support/Chalkmap`；Windows：`%LOCALAPPDATA%\Chalkmap`），裡面是同意條款的紀錄、暫存、安裝的圖資，和只留在這台電腦的執行紀錄 `editor.log`。
- 地圖僅供參考，不能當作行政界線、地籍、河川區域等法定範圍的依據。

## 從原始碼建置

需要（Mac app 在 Apple 晶片的 Mac 上建置；Windows 版在 Windows、macOS 或 Linux 上都能建置）：

- **Python 3.9 以上**。程式只用標準函式庫，不需要用 pip 裝任何東西。
- **出圖引擎** [RustGIS](https://github.com/opengeos/RustGIS) `rustgis-cli` **0.6.0**（未修改），版本與 SHA-256 鎖定在 [`packaging/pins.json`](packaging/pins.json)。
- **打包成 Mac app 時**：Apple Command Line Tools 的 Swift 編譯器，以及 [python-build-standalone](https://github.com/astral-sh/python-build-standalone) 的可攜式 CPython（也鎖定在 `packaging/pins.json`）。
- **打包成 Windows 版時**：.NET SDK 10（外殼在 `shell/windows/`，C# 加 WebView2），以及 Windows 版的 CPython 和 RustGIS（也鎖定在 `packaging/pins.json`）。
- **字型**（Noto Sans TC、Noto Serif TC、霞鶩文楷 TC、jf open 粉圓、芫荽），從各自的發行頁取得。
- **圖資**。repo 裡沒有任何圖資。程式讀的檔案由 `prep/` 裡的腳本，從 [DATA-SOURCES.md](DATA-SOURCES.md) 列出的機關原始檔做出來。
  做好的檔案、河川原始檔和字型合成一個附每個檔案 SHA-256 的封存檔，發布在 release `build-inputs-2026.12`；
  `python3 packaging/fetch.py` 會下載它、引擎和 Python，逐一對照 `packaging/pins.json` 核對，並擺好工作區。

repo 預期放在一個工作區裡，旁邊有 `tools/`、`fonts/`、`data/`，結構見 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)（英文）。開發時執行編輯器：

```sh
python3 editor/server.py          # 打開它印出來的網址（網址裡帶有這次啟動的通行碼）
```

它只聽 127.0.0.1，預設連接埠（port）8765，被占用就往後找。開發用的圖資安裝（`prep/packs.py`）、打包 Mac app（`packaging/build_mac.py`）、
Windows 版（`packaging/build_windows.py`）、河川圖資包（`packaging/build_packs.py`）、
頁面測試、換新版引擎前的比對、每個模組的用途與出圖配方的格式，都在 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) 和英文版 README。
發行的檢查清單在 [docs/RELEASING.md](docs/RELEASING.md)。

每次推送，GitHub Actions 都會只用 repo 和鎖定版本的下載，在 macOS 與 Windows 上建置（`.github/workflows/build.yml`）：在 macOS 上跑 Python 與 JavaScript 測試，並把兩個平台建好的程式各打開一次畫出一張圖。頁面測試則在每次發行前於 Mac 上跑（docs/RELEASING.md）；
打上 `v*` 標籤時，會把兩個平台的程式、全套下載、SHA-256 和來源證明附到那個 release。

## 測試

```sh
python3 -m unittest discover -s tests -t .
node --test tests/js/*.test.mjs
python3 tests/page/run.py         # 在真正的 web view 裡跑頁面流程：需要 macOS、Swift 編譯器與工作區
```

JavaScript 測試不需要其他東西。Python 測試會讀整理好的圖資，第一次請先跑 `python3 packaging/fetch.py inputs`（在 repo 旁邊放好 `data/` 與 `fonts/`，約 90 MB）；其中伺服器守門與圖資包兩組測試會啟動伺服器，需要 Mac 版引擎（`python3 packaging/fetch.py engine`），所以在 Windows 或 Linux 上這兩組會出錯。頁面測試會在 Mac 外殼的 web view 裡逐一跑每個流程。

## 圖資與授權

- 程式碼依 [Apache License 2.0](LICENSE) 授權，另見 [NOTICE](NOTICE)。
- 圖資各有自己的授權。幾乎都是依「政府資料開放授權條款－第 1 版」釋出的臺灣政府開放資料，必須標示來源；世界各國的國界來自 Natural Earth（公有領域）。
  每一份的機關、正式名稱、data.gov.tw 編號、版本、授權、檢查碼與加工方式，都在 [DATA-SOURCES.md](DATA-SOURCES.md)。
- **每張地圖都會印出資料來源**，這一行不能關掉；把圖用在別處時請保留。
- 內附字型依 SIL Open Font License 1.1，引擎依 Apache-2.0，Python 依 PSF 授權。所有授權全文都在 app 的 `licenses/` 資料夾（選單「輔助說明 → 資料來源與授權」）。
- 各機關沒有認可或背書本程式與它畫出的地圖。

## 資安

發現漏洞請私下回報，見 [SECURITY.md](SECURITY.md)。

## 參與

歡迎在 Issues 回報問題或提出建議。怎麼跑測試、commit 訊息的格式、圖資的規定，見 [CONTRIBUTING.md](CONTRIBUTING.md)。
