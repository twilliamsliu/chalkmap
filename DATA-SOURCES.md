# Data sources

## In short

Chalkmap 地理出圖 draws its maps from open data published by Taiwan's government agencies, plus Natural
Earth for the world map. The code in this repository is under the Apache License 2.0; the data is not
part of the repository and keeps its own licences, listed below.

- **Bundled with the application** (taken from the workspace's `data/work/` when the application is
  built): county and township boundaries with their population figures; roads, railways, metro and
  stations; national parks, wetlands and protected areas; debris-flow and landslide zones; earthquake
  epicentres; the climate normals of the staffed weather stations; gridded climate normals; factory
  counts by township and industry; and the world's countries with Traditional Chinese names. Every government data set here is released under Taiwan's **Open Government Data License,
  version 1.0**（政府資料開放授權條款－第 1 版）, which is compatible with CC BY 4.0 and requires
  attribution, also on anything made from the data. Natural Earth is in the public domain.
- **Added by the user**, not bundled: the 20 m elevation model (contours and shaded relief). The user
  downloads it from the agency and adds it in the program (圖資管理), which checks and converts it on
  the user's own computer. The program never downloads anything.
- **Not offered in this version**: the active faults (see "Why the faults are withheld" below).
- **The user's own files** (KML/KMZ, GeoJSON, GPX, zipped shapefiles, CSV) are the user's
  responsibility; see the last section.
- **Every map prints its sources.** The source line under a map cannot be switched off.

Licence text: <https://data.gov.tw/license>. A data set is found on data.gov.tw by searching for its
number. The licence readings here are the author's, made from the data set pages and the licence
text. They are not legal advice.

## 摘要（中文）

程式內附的圖資都是政府開放資料（依「政府資料開放授權條款－第 1 版」，須標示來源）與 Natural Earth 的公有領域資料：
縣市與鄉鎮市區界線及人口、交通路網、國家公園與保護區、重要濕地、土石流與大規模崩塌潛勢、地震震央、氣象測站的氣候平均、
網格氣候資料、各地工廠家數與世界各國。**河川**與**地形**（20 公尺數值地形模型）不在程式裡，由使用者在「圖資管理」自己安裝、更新或移除：
河川可以安裝本專案另外發布的「河川圖資包」（水利署檔案原樣封裝），也可以自己向機關下載；地形向機關下載。
**活動斷層**這個版本暫不提供：機關的斷層線資料只能在網站上瀏覽、沒有提供下載，授權也沒有明確涵蓋再散布。
每張地圖下方都會印出資料來源，不能關掉。repo 本身不含任何圖資。

## What the application bundles

| Bundled file | Agency | Data set (data.gov.tw number) | Edition | Licence |
|---|---|---|---|---|
| `territory/county_regions.geojson` | 內政部國土測繪中心 | 直轄市、縣市界線(TWD97經緯度) (7442) | 1140318 (18 March 2025) | OGDL 1.0 |
| the same file, population fields | 國家發展委員會, from 內政部 statistics | 1-1 土地面積、戶數、人口數、人口密度、年齡結構及扶養比例 (6326) | figures for the end of 2024 | OGDL 1.0 |
| `territory/town_regions.geojson` | 內政部國土測繪中心 | 鄉鎮市區界線(TWD97經緯度) (7441) | 1140318 (18 March 2025) | OGDL 1.0 |
| the same file, population, aging index, dependency ratio | 內政部戶政司 | 村里戶數、單一年齡人口（新增區域代碼） (77132) | December 2024 (113 年 12 月) | OGDL 1.0 |
| the same file, land area and density | 內政部戶政司 | 各鄉鎮市區人口密度 (8410) | 2024 (113 年) | OGDL 1.0 |
| `overlays/transport_lines.geojson` | 內政部國土測繪中心 | 國道及省道(含快速公路以上等級)道路中線 (73232), 1151110; 臺灣鐵路 (73220), 1150409; 高速鐵路 (73221), 1130417; 捷運 (73222), 1151110; 輕軌捷運 (73229), 1150409 | as given | OGDL 1.0 |
| `overlays/transport_stations.geojson` | 內政部國土測繪中心 | 臺鐵車站 (73226), 1151110; 高鐵車站 (73225), 1101208; 捷運車站 (73233), 1151110; 輕軌捷運車站 (73230) | as given | OGDL 1.0 |
| `overlays/nature_areas.geojson` | 內政部國家公園署 | 國家公園地理資訊圖層彙整 (174421): each park's latest plan (陽明山、玉山 4th review 2022; 太魯閣 3rd 2015; 雪霸 3rd 2020; 墾丁 4th 2018; 金門 3rd 2025; 東沙 2nd 2023; 澎湖南方四島 2014; 台江 2009; 壽山 1st 2021); 國家重要濕地 (25659), its file 重要濕地地理圖資資料(含範圍圖、計畫圖及功能分區圖), the boundaries (範圍圖) of 1150109 | as given | OGDL 1.0 |
| the same file, protected areas | 農業部林業及自然保育署 | 自然保留區 (9933), file 1152; 自然保護區 (24914), file 1151; 野生動物保護區 (25540), file 1141; 野生動物重要棲息環境 (9932), file 陸域野生動物重要棲息環境1151 | as given | OGDL 1.0 |
| `overlays/hazard_areas.geojson`, `hazard_lines.geojson` | 農業部農村發展及水土保持署 | 115年度1753條土石流潛勢溪流圖 (176524), 影響範圍圖 (176526); 115年度94處大規模崩塌潛勢區 (176527) | 2026 (115 年度) | OGDL 1.0 |
| `stations/station_normals.json` | 交通部中央氣象署 | 月平均-地面測站資料 (9208), file C-B0027-001; 氣象測站基本資料 (106682), file C-B0074-001 (有人氣象測站基本資料: the stations' places and heights) | the 27 staffed stations' 1991–2020 normals (some stations from 1992, 1996 or 2002), downloaded 28 November 2026 | OGDL 1.0 |
| `overlays/earthquakes.geojson` | 交通部中央氣象署 | 地震目錄 (97095): its historical catalogue (歷史地震目錄, file E-A0073-002). The data set's resource list now gives only E-A0073-001 (this year's catalogue) and E-A0073-003; the historical catalogue appears only in its remarks (備註: 「歷史地震目錄提供1900年起至前1年度之歷史地震目錄，每年1個xml，以ZIP格式壓縮提供」) | 1990–2025 (the remarks say 1900; the files begin in 1990) | OGDL 1.0 (氣象資料開放平臺使用規範) |
| `climate/climate_normals.json` | 國家科學及技術委員會 (TCCIP), served by 國家災害防救科技中心's open data API | 網格化觀測溫度月資料 (130307), 網格化觀測雨量月資料 (130309) | months of 1991–2020, downloaded 28 November 2026 | OGDL 1.0 |
| `territory/factories.json` | 經濟部產業發展署 | 登記工廠名錄 (6569), 生產中工廠清冊 | 115 年 10 月 (October 2026) | OGDL 1.0 |
| `world/countries.geojson` | Natural Earth | 1:50m Admin 0 – Countries | 5.1.2 | public domain |
| the same file, Chinese names | 外交部 | 外交部全球資訊網地區與國家中英文名稱對照表 (106680) | downloaded 14 November 2026 | OGDL 1.0 |

## What a user adds

The user installs, updates and removes these in 圖資管理. The program names the agency, the data set and
its number, and gives addresses to copy (never links it opens): the agency's own file for the elevation
model, with a guide to finding it on the agency's site when it moves, and this project's river data pack.
It takes the zip as downloaded, the unpacked folder or the .tif; it recognises the files by what they are,
checks them (layout, coordinate system, coverage, text encoding, sizes) and keeps them in the user's own
folder (Mac: `~/Library/Application Support/Chalkmap/packs/`; Windows: `%LOCALAPPDATA%\Chalkmap\packs\`). The editions below are the ones it knows by checksum; another edition that passes the checks may be used after the user is told it is not
verified, and the map's source line then gives that file's date.

| Added as | Agency | Data set (data.gov.tw number) | Known edition | Licence |
|---|---|---|---|---|
| 河川 (`river-channels/riverpoly.*`) | 經濟部水利署 | 河川河道 (25781); or the Chalkmap river pack, the agency's files unchanged | files dated October 2020 | OGDL 1.0, see the note below |
| 河川 (`river-tributaries/riverlin.*`) | 經濟部水利署 | 河川支流 (25780); or the Chalkmap river pack | files dated October 2020 | OGDL 1.0, see the note below |
| 地形 (`elevation/dem_20m.tif`, `.tfw`) | 內政部地政司 | 2026年版全臺灣20公尺網格數值地形模型DTM資料 (178729), the file 不分幅_全台20MDEM(2026) | 2026 | OGDL 1.0 |
| 活動斷層 (`faults/fault_lines.geojson`) | 經濟部地質調查及礦業管理中心 | the layer file `fault_4326_v2.json` of the agency's 「臺灣活動斷層 GIS 查詢系統」: the active fault map (活動斷層分布圖), 2021 edition, 36 faults. It has no data.gov.tw number of its own; see below | 2021 (the 2025 revision dropped the classes and moved no fault) | withheld in this version, see below |

**Why the faults are withheld.** The same fault map is published on data.gov.tw as data set 5976,
臺灣活動斷層分布圖(五十萬分之一比例尺數值檔), under OGDL 1.0, but only as a map service (WMS) that serves
pictures. The line file the program reads is the one the GIS system's own web map loads: the system
offers no download of it, and no licence clearly covers passing it on. The agency's 地質資料整合查詢
site asks to be told before its pages are quoted, and its WMTS service (described in its QGIS manual)
serves map tiles, not lines. So this version neither carries the faults nor asks a user to add them:
their file is refused, the library does not list them, and a map that asks for them (made with an
earlier build) opens and is drawn without them, saying so. The code that reads the file stays
(`geomaps/faults.py`), for the day the agency publishes the lines.

**What each edition means.** The county boundaries' 1140318 and the elevation model's 2026 are the
agencies' own edition marks. The population figures are for the end of 2024. The elevation model's
sheets were surveyed in different years, which the agency does not give sheet by sheet, so the heights
are not the terrain as it stood in 2026. The river files carry no edition and no year of survey: October
2020 is the date on the files served. The country names table is updated daily; the date is the download's.

**The elevation model has a hole.** About 12 by 13 km of the 2026 model, around 121.01–121.13°E and
24.45–24.57°N in the mountains where 新竹縣 meets 苗栗縣, has no heights: contours and shaded relief are blank
there. It is so in the agency's file, not made by the program.

**Shaded relief** is drawn from a window of the model the program cuts for each map's area (`geomaps/relief.py`):
the same thinning as the contours, blank outside the area, written as a small GeoTIFF the engine shades. Nothing
of it is kept beyond the cache.

**The elevation model is a DTM.** The data set's title, description, keywords and file index (which
calls the files 數值高程模型資料) all say bare-ground heights; one download link on the page is
labelled "DSM", a surface model with buildings and trees. The heights themselves settle it: around
Taipei 101 (508 m tall) every cell within 300 m reads 5 to 11 m, around Kaohsiung's 85 Sky Tower 0 to
4 m, and Yushan's summit reads 3,947 m. There are no buildings in it.

**Every map says where its data came from.** The line of sources under a map cannot be switched off,
and it ends the government sources with the licence's name. The licence asks this of anything made
from the data, and treats a use without it as never licensed.

**Rivers.** Both river data sets are listed under the open licence, but their descriptions also said
the data is "for government agencies and for private bodies, groups and academic units commissioned
by them". The author wrote to the Water Resources Agency on 16 November 2026 to ask which held. It
answered on 27 November 2026 (case 11511017): both data sets are released under OGDL 1.0, for any
purpose, time and place, non-exclusive, irrevocable and free of charge; the descriptions are to be
corrected. The application carried them from version 0.13.0 to 0.18.0; from 0.19.0 they are passed on as a
Chalkmap data pack (`chalkmap-pack-rivers-2020.10.zip`, the agency's files unchanged with a note of their
source and terms), which the user installs. The answer is kept by the author.

## Downloads and checksums

| Download | From | SHA-256 |
|---|---|---|
| `county_moi_1140318.zip` | data set 7442 | `9ff4d337e03a711d7e17caaf4d0c46a0fe2c6bd3660b321a2e35123030d8491c` |
| `ndc_1-1.csv` | data set 6326 | `4363864d57e19be583bc29d1784d0908848d388929075a457ad5739d9d4adbcf` |
| `鄉(鎮、市、區)界線1140318.zip` | data set 7441 | `c5dc6c0f9a8cc1aad6758a0a6fb81b203718b37f42c5aa8e684262ca24a7d9dd` |
| `11312-村里戶數、單一年齡人口` (CSV) | data set 77132 | `0435583af1b2b2c2d43af8604a1932998eb4c1d40d23d15e9e4fadcbc11acb7a` |
| `113年各鄉鎮市區人口密度` (CSV, the one of 371 lines) | data set 8410 | `151605bd92173bc09c4d9071850f8dc01d23a8ce65817065cf5c90cfecc1af79` |
| `taiwan_20m_2026.zip` (不分幅_全台20MDEM(2026)) | data set 178729 | `16c2836f600eed2d017c39b75bd4a0e65635e753d821b179074d3c08ffb97935` |
| `riverpoly.zip` | data set 25781 | `ce5edd43f48e90fdab2f39abc5a192fb62bb19f242f6c4a541ac1b3c236e2aa2` |
| `rivertrib.zip` | data set 25780 | `473f7ec6414c9a7c856433b98b89f8a058daafe9926da195039b1315da650675` |
| `roads_73232.zip` (ROAD_國省道(含快速公路)_1151110) | data set 73232 | `3ef1ce96d3fe1bfa75d343c4b5bc0ae3a47ccc14b7a969f8555be192436f29b9` |
| `rail_73220.zip` (RAIL_1150409) | 內政部國土測繪中心's own open data file list: data set 73220's link serves the metro file | `924f0b41f28205f4d77d3f6e27e753ecc29060e131f000457ea030ef76bf653b` |
| `rail_stations_73226.zip` | data set 73226 | `a41dc62827adea8275dd0ce3718de93a42678134a033784be9dddc5a71429ccf` |
| `hsr_73221.zip` (HSRAIL_1130417) | data set 73221 | `2dc18b4abc90da3c3005705fc3844a7a50c6f18fb737c479c0c557d87becb5c4` |
| `hsr_stations_73225.zip` | data set 73225 | `59ad37724722a9782dbda6b5e103644e0e0ef3e89bc1299efcd0316ce56c19c4` |
| `mrt_73222.zip` (MRT_1151110) | data set 73222 | `d73849c259b6aa63edfba40ae92f935c26753497354934e707dbbf5796a3980c` |
| `mrt_stations_73233.zip` | data set 73233 | `2c899d452fe145bbe5dc3578c7b497b815c74211b4af0669e1f865b2365b6e68` |
| `lrt_73229.zip` (LRT_1150409) | data set 73229 | `e41b2075575ee1b55548297b254226b4db580e1ce7ad631d732e352b926ef049` |
| `lrt_stations_73230.zip` | data set 73230 | `af8df31a529ddbbaf82da60fcf161ff46101331f5238226611e27b25b319377f` |
| the nature and hazard downloads (`data/raw/nature/`) | data sets 9933, 24914, 25540, 9932, 176524, 176526, 176527, 25659 and 174421, as those data sets' index files list them | kept beside the files; kept with the workspace's raw files, not listed here |
| `fault_4326_v2.json` (withheld, not bundled) | the layer file of 經濟部地質調查及礦業管理中心's 臺灣活動斷層 GIS 查詢系統, downloaded 28 November 2026; the edition the program knows | `96cb0c03186b6cd7c6d874181f6436671e2c5b52d9ed12490a9ff0b9cbb4a86a` |
| `C-B0027-001.json`, `C-B0074-001.json` | 中央氣象署's open data platform with its public key, as data sets 9208 and 106682 link them, downloaded 28 November 2026 | `ff8a8e9c4d0ddcbd99c677838671cf957ba6a7b68d7d4ca6f55c302d1d2212d0`, `5dc50ab8aa5392d7b3018ff397eb56f5a6683a263c10a697fda36403240c58f7` |
| `E-A0073-002.zip` | 中央氣象署's open data platform with its public key (the file is kept in the agency's own cloud storage), downloaded 28 November 2026 | `58a7f2e80aa2438c86f3f4ec5a9682de2ae5068217f14d1c685e265da78b78fe` |
| `生產中工廠清冊.zip` (11510.csv) | the file data set 6569's index points to, served by 經濟部商工行政資料開放平臺, downloaded 28 November 2026; kept in the workspace only, never in the repository or the application (it names each factory's person in charge) | `9dac3034b10334ffeefe1034c0118eaa374068130309f869940c515184a9ef6e` |
| `ne_50m_admin_0_countries.geojson` | nvkelso/natural-earth-vector v5.1.2 | `3e458fc036ad0a66411f2c1e6cac49c5d7bfb81cb1123bc513b22511a2b7fdeb` |
| `mofa_country_names.csv` | data set 106680 | `d8f51cc0d718b6350eb937cc4c709b2d82aa8e30ea1f3c1fe439ed1c4795b8d5` |

## What was done to each

| File | Made by | Change | SHA-256 of the result |
|---|---|---|---|
| `county_regions.geojson` | `prep/territory.py` | Counties split by region (main island, Penghu, Kinmen, Matsu and the outlying islands); population, density, aging index (65 and over ÷ under 15 × 100) and dependency ratio joined on by county name | `d1a0779b5b18c820bac16d84673d86f08c9c86f3a345bef43f85f114bb16f1a0` |
| `town_regions.geojson` | the engine (shapefile to GeoJSON), then `prep/townships.py` | The 368 townships of `TOWN_MOI_1140318.shp` split by region as the counties are; thinned to about 5 m with shared borders kept identical on both sides (`geomaps/topology.py`; 1.15 million points to 209 thousand); the villages' population by single year of age summed by the first eight digits of their area code (the TOWNCODE), giving the population, aging index and dependency ratio; land area and density from the density table, joined by name, after checking that both tables give the same population. The zip's second shapefile, `Town_Majia_Sanhe`, is 瑪家鄉 drawn otherwise; the main file's 瑪家鄉 is used. 東沙群島 and 南沙群島 carry 旗津區's figures, as on the county map they carry 高雄市's | `8b26b2e66e99d6aeb829c0cae9ea27a2d7e1544d5092cdb66ae4145ba45f0f1f` |
| `transport_lines.geojson`, `transport_stations.geojson` | the engine (shapefiles in TM2 to GeoJSON in longitude and latitude), then `prep/transport.py` | Roads: the 國道's main lines (HW), the 快速公路 (1E) and the 省道 (1W, 1U); the 國道's ramps and service areas (HU) left out. Railways, metro and light rail in service only (STATUS 0): 阿里山 forest railway's 眠月線 and the old mountain line are closed, 桃園捷運綠線 not yet open, and the 貓空 gondola is no metro. High-speed rail without its depots. Pieces merged by kind and route, lines thinned to about 3 m. Stations without the metro's entrances, named without the operator (臺鐵新竹車站 → 新竹) | `8b2176e7ede05b0f02e03b249ee9420084cbbc24bf22eb2f54224c8b972f23a4`, `51258d8e9d3acb9a62036fb3a1d527ef24084f50c78b011ff471a0dc374c77d8` |
| `nature_areas.geojson`, `hazard_areas.geojson`, `hazard_lines.geojson` | the engine (shapefiles to GeoJSON in longitude and latitude; each national park's zones dissolved into one outline), then `prep/nature.py` | Five park files carry no `.prj`: 陽明山's metadata says EPSG:3826; 墾丁 and 太魯閣 were taken as TWD97 TM2 because they meet the county coastline about 150 and 60 m off as TWD97, and 480 and 420 m off as TWD67; 雪霸's is in longitude and latitude. 台江's land and sea parts are one park. Thinned to about 3 m | `e876d2d35b9d0003057d105156cd2c7c6529894577310befd5541e3d5983299a`, `8ed67e45f87d708b7e1b00d74f00ff815b27e6d9d9bea608d84cfa7cfcaa8cb2`, `39c048b7c4edb26acf3fb4068ba4d435d2ca764418145e6cde63a3178e2147d8` |
| `earthquakes.geojson` | `prep/earthquakes.py` | The epicentres of local magnitude 5 and over (1,475), by band: 5–5.9, 6–6.9, 7 and over, with magnitude, depth and date; drawn whole, not cut to the map's area, since most lie at sea | `b5386c2ea6903786552756fc88cf1c66d4284b7f1bb69320939b760cb47d4ffb` |
| `factories.json` | `prep/factories.py` | Only two columns of the list are read: the factory's county, township and village, and its industries. Each factory is matched to a township by the longest full name its place begins with (old county names of before 2010 and 2014, and three renamed townships, translated first) and counted once in the total and once in each two-digit industry it lists. The counts by township, summed by county, are all that is kept: no name, address, registration number or person in charge. 101,523 factories matched; 4 that give only a county are reported, not counted | `14c4860e1992df1512c92edeaa8c112a2dac72d014c8337a64846f9352dca38c` |
| `station_normals.json` | `prep/stations.py` | Each station's monthly mean temperature and rainfall, with its place and height from the station list; drawn as charts beside the stations (`geomaps/climographs.py`) | `f04db6d63e876aa2e81831106757fc8df6f88bc0853d54f60fa2f617245840cb` |
| `climate_normals.json` | `prep/climate.py` | The data sets' files list one file per county; each county's CSV was downloaded (20 for temperature, 20 for rainfall). For every 0.05° grid point: the mean of the 360 monthly temperatures of 1991–2020, and the mean over those 30 years of the yearly rainfall; a point is kept only with all 360 months. 1,404 points; no temperature for 金門 and 連江. Maps interpolate between points and colour by class (`geomaps/climate.py`) | `a7ccf1e9b966e85112d7f728d764f60f78ab07ac5e344462848a5430eb5ffcde` |
| faults (made when added; withheld in this version) | `geomaps/faults.py`, when the file is added (`prep/faults.py` from the command line) | Traces kept as seen (觀察, solid) or inferred and concealed (推測或隱伏, dashed); the first and second classes left out, as the 2025 revision has them; one feature per fault and kind. Made on the user's computer, never shipped | — |
| `dem_20m.tif` (made when added) | `geomaps/elevation.py` | Heights rounded to whole metres and stored as 16-bit integers; grid and extent unchanged | `3e15eda00d3fdf45b0604d39a261520754119bd5cedd1b57eca5387018948ae2` |
| `riverpoly.shp`, `riverlin.shp` | unpacked only | None. Rivers are cut to the map's area, and channels of the same name merged, when a map is drawn | `15b0393ec4d565b53de68538ec2a7842cb187bab856129f015902c3120e9497d`, `67f1f329a330516ad5cda4d1d895516927dbcf5c3b41efec8a1d30e0032fb743` |
| `countries.geojson` | `prep/world.py` | Traditional Chinese names and a continent added. Names come from the ministry's table, from Natural Earth where the table has none, and a few are set by hand to what a Taiwan classroom uses | `231838a441d1b1e98fb77a3b9cd62e2351ddddfb7ad2283af9198fab84ddc819` |

## Attribution

A map carries a source line for each data set drawn on it (`SOURCE_*` in `geomaps/catalog.py`; for
the data a user adds, `geomaps/packs.py` gives the edition that was added). The
application's `licenses/NOTICE.md` carries the full attribution in the form the licence asks for:

```
提供機關 [年份] [資料名稱與版本]
此開放資料依政府資料開放授權條款 (Open Government Data License) 進行公眾釋出，使用者於遵守本條款各項規定之前提下，得利用之。
政府資料開放授權條款：https://data.gov.tw/license
```

The agencies and Natural Earth do not endorse this program or the maps it draws. Where a bundled file
differs from an agency's original, the original is the authority. The maps are for teaching: they are
not a legal record of boundaries, land or river areas.

## Fonts and programs

- **Fonts.** Five typefaces, all under the SIL Open Font License 1.1 and unmodified: Noto Sans TC,
  Noto Serif TC, LXGW WenKai TC, jf open 粉圓 and Iansui. The Han characters of jf open 粉圓 derive
  from Kosugi Maru, which is under the Apache License 2.0; the application's `licenses/LICENSE` is
  that licence's full text.
- **The engine.** RustGIS `rustgis-cli` 0.6.0 (opengeos/RustGIS), Apache-2.0, unmodified, with its own
  list of third-party licences.
- **Python.** A CPython runtime from astral-sh/python-build-standalone (PSF-2.0), with the licences of
  the libraries compiled into it in `packaging/licenses/python/`.
- **Windows only.** The .NET runtime and Windows Forms (Microsoft, MIT), and the WebView2 SDK (Microsoft,
  BSD-style), with their notices. The WebView2 runtime that shows the window is Windows' own, not carried.
- The versions and SHA-256 of the engine and the Python runtimes a release is built with are pinned in
  `packaging/pins.json`.

All their licence texts go into the application's `licenses/` folder, with `licenses/NOTICE.md`.

## The user's own files

A user can put their own files on a map (圖層庫 → 我的資料: KML/KMZ, GeoJSON, GPX, a zipped shapefile,
or a CSV with coordinates) and colour the counties or townships with their own figures. These files are
read on the user's computer, kept inside the user's `.chalkmap` file, and never sent anywhere. Whether
they may be used, and on what terms, is up to whoever made them: the user should be sure they have
the right. Figures of their own carry a 資料來源 field, printed after the map's other sources; a file of
their own that needs a credit can be credited in a note on the map.

A KML exported from Google My Maps (Google 我的地圖) should hold only what the user drew or typed in
themselves. Places added from Google's place search carry Google's content (names, addresses,
positions), and Google's terms restrict copying that content out of Google Maps into other maps.
