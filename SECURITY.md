# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for a security problem. Report it privately through GitHub:
open this repository's **Security** tab and choose **Report a vulnerability** (GitHub's private
vulnerability reporting). Say what you found, the version of Chalkmap and of macOS or Windows, and how to
reproduce it; a small file that shows the problem helps. Leave out personal data you do not need to share.

This is a one-person project maintained in spare time. You can expect an acknowledgement within about two weeks, and a fix in
the next release when the problem is confirmed. You will be credited in the release notes unless you
would rather not be.

## Supported versions

Only the **latest release** is supported. Fixes are not back-ported to older versions; please update.

## Threat model, in brief

Chalkmap is a desktop program for one user on their own Mac or Windows computer. What it is built to withstand:

- **A local server that only its own window can use.** The editor is a web page served by a small
  Python server. It listens on 127.0.0.1 only, so it cannot be reached from the network. Each launch
  makes a new random token that only the app's own page is given; every API request must carry it,
  and requests that change anything must also come from the server's own page (Host and Origin are
  checked). Another program on the same computer, or a web page in the browser, cannot drive it.
- **Files you open are untrusted.** `.chalkmap` (and older `.geomap`) files from other people, and the user's own KML/KMZ,
  GeoJSON, GPX, zipped shapefiles and CSV, are checked before use: sizes are limited, the recipe is
  validated field by field, and XML with a document type declaration (DTD) or entity declarations is
  refused. Data packs (zips, GeoTIFFs) are checked for layout, coordinate system,
  coverage and size, links inside archives are not followed, and adding is all or nothing.
- **No network.** The program sends nothing anywhere: no telemetry, no update check, no account. The
  only thing that reaches the network is an external link the user clicks, which opens in the system
  browser.
- **Bundled programs are pinned.** The engine and the Python runtime are fixed versions whose SHA-256
  is recorded in `packaging/pins.json`. The release zip's SHA-256 is published in the release notes.

Out of scope:

- The bundled engine's own parsing. RustGIS `rustgis-cli` reads the prepared files and draws them; a
  flaw in how it parses data belongs to [RustGIS](https://github.com/opengeos/RustGIS) and should be
  reported there (tell us too, so we can update the pinned version).
- Flaws in CPython, .NET, WebView2, macOS or Windows themselves.
- Someone who already controls your user account, or who changes the files inside the app.
- The app is signed ad hoc and not notarized by Apple; that it shows a warning on first launch is
  expected, not a vulnerability.

---

## 資安政策（中文）

### 回報漏洞

發現資安問題，**請不要開公開的 issue**。請到本 repo 的 **Security** 分頁，選 **Report a vulnerability**（GitHub 的私下回報功能），
寫下你發現了什麼、Chalkmap 與 macOS 或 Windows 的版本、怎麼重現；能附上一個重現問題的小檔案更好。不需要的個人資料請不要附。

這是個人利用工作之餘維護的專案，大約兩週內會回覆；確認之後會在下一版修正。除非你不希望，發行說明會註明感謝。

### 支援的版本

只支援**最新的發行版**，修正不會補到舊版，請更新到最新版。

### 威脅模型（簡述）

- **本機服務只有自己的視窗用得了**：只聽 127.0.0.1，網路上連不到；每次啟動產生新的隨機通行碼，只交給 app 自己的頁面，每個 API 要求都要帶；會改東西的要求還要檢查來自自己的頁面（Host 與 Origin）。同一台電腦上的其他程式或瀏覽器裡的網頁都無法操作它。
- **打開的檔案一律視為不可信**：別人給的 `.chalkmap`（或舊版 `.geomap`）、自己的 KML／KMZ、GeoJSON、GPX、SHP、CSV 都先檢查：限制大小、逐欄檢查出圖配方、拒絕含文件型別宣告（DTD）或實體宣告的 XML。安裝的圖資會檢查格式、座標系統、涵蓋範圍與大小，不跟隨壓縮檔裡的連結，安裝失敗不會留下半套。
- **不連網**：不送出任何資料，沒有使用統計、沒有自動更新檢查、沒有帳號。只有使用者按下外部連結時，才會用系統瀏覽器打開。
- **內附程式鎖定版本**：引擎與 Python 的版本和 SHA-256 記在 `packaging/pins.json`；發行 zip 的 SHA-256 公布在發行說明。

不在範圍內：內附引擎（RustGIS `rustgis-cli`）本身的解析問題（請回報給 RustGIS，也歡迎告訴我們以便更新版本）、CPython、.NET、WebView2、macOS 或 Windows 本身的漏洞、已經掌控你使用者帳號或改動程式內部檔案的人，以及沒有 Apple 公證、沒有 Windows 程式碼簽章所以第一次打開會跳出警告（這是預期中的行為）。
