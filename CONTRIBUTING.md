# Contributing

Thank you for helping. Bug reports and ideas are most welcome as issues: please use the templates, and
say which version of Chalkmap and of macOS or Windows you have. For anything larger than a small fix, open an
issue first so we can agree on the approach before you write code.

## Running the tests

```sh
python3 -m unittest discover -s tests -t .     # Python 3.9 or later, standard library only
node --test tests/js/*.test.mjs                 # the page's modules, with Node's own test runner
python3 tests/page/run.py                       # the page's flows in the real web view
```

The JavaScript tests need nothing else. The Python tests read the prepared data: run
`python3 packaging/fetch.py inputs` once first. Two of them (the server's guards and packs) start the server and
need the Mac engine, `python3 packaging/fetch.py engine`; without it (on Windows or Linux) those two are skipped. The page tests need macOS, the Swift compiler from
Apple's Command Line Tools and the development workspace (the engine, fonts and prepared data; see
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)). Run the tests that touch your change; drawing is checked
by looking at the output, so say in the pull request what you looked at.

## Code

- The program uses the Python standard library only, and the page plain ES modules. Please do not add
  dependencies.
- Keep to the structure in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md): a recipe describes the map and
  never holds engine commands; only the translation modules know the engine; the page's modules call
  downwards only (`tests/js/layers.test.mjs` checks it).
- Text a user reads is in Traditional Chinese as used in Taiwan.

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org/): `feat: …`, `fix: …`, `docs: …`,
`refactor: …`, `test: …`, `chore: …`, `perf: …`, `ci: …`, in English.

## Data and binaries

- **No data and no binaries in the repository**: no map data, fonts, engine builds, app bundles or
  zips. They come from their own sources when the app is built.
- A new data set can be bundled only if its licence allows redistribution (for example Taiwan's Open
  Government Data License 1.0). Add it to [DATA-SOURCES.md](DATA-SOURCES.md) with the agency, its
  official name and data.gov.tw number, the edition, the licence, the checksum of the download and
  what was done to it, and give it a source line printed on the map.
- Data that may not be redistributed can only be something the user adds (as the elevation model
  is), and only when the agency offers it for download. User-facing text names the agency, the data set and its number; it does not
  link to downloads.

## 參與（中文）

歡迎用 issue 回報問題或提建議（請用範本，寫上 Chalkmap 與 macOS 或 Windows 的版本）；較大的改動請先開 issue 討論。

- 測試：`python3 -m unittest discover -s tests -t .`（第一次先跑 `python3 packaging/fetch.py inputs` 取得圖資；伺服器的兩組測試需要 Mac 版引擎，沒有時會自動略過）、`node --test tests/js/*.test.mjs`；頁面測試 `python3 tests/page/run.py` 需要 macOS、Swift 編譯器與開發用的工作區。
- 程式只用 Python 標準函式庫與原生 ES modules，請不要加相依套件。使用者會看到的文字用臺灣慣用的繁體中文。
- commit 訊息用 Conventional Commits（`feat:`、`fix:`、`docs:`⋯），英文撰寫。
- repo 裡**不放圖資與二進位檔**（圖資、字型、引擎、app、zip）。要內附的新圖資，授權必須允許再散布，並把機關、正式名稱、資料集編號、版本、授權、檢查碼與加工方式寫進 DATA-SOURCES.md。不能再散布的圖資只能做成「使用者自己安裝」，說明裡只寫機關、資料集名稱與編號，不放下載連結。
