# Eco-Sensing App 差旅（travel-records）上傳機制 — 開發參考

> 目的：彙整 **App 端（Flutter 員工端）** 開發「差旅碳核算上傳」所需的 API 形狀，供實作對齊。
> 權威出處：`Eco-Sensing_專案context文件_v28.md` §4.1（規格、[D2] 稽核流程與 preview 端點決議）、§5.1（`travel-records` 端點清單）、§8.1（App 掃描頁規格）；App 端收據確認對話框欄位：`docs/eco_sensing_app/travel_records/receipt_confirmation_fields_0915.md`；程式碼出處：`modules/travel_records/router.py`（路由）、`modules/travel_records/schema.py`（Pydantic model）、`db/schema.sql`。
> **2026-09-16 更正**：差旅端點已從原本集中式的 `routers/eco_records.py`（已刪除，該檔已改為 `modules\eco_sensing_app\digital_usage_manual\router.py`，僅剩手動上傳用紙量端點）拆分為專屬的 `modules/travel_records/router.py`；本文件下方所有指向 `routers/eco_records.py` 的程式碼出處請一律改讀 `modules/travel_records/router.py`。未來 OCR／NER／preview 等差旅計算邏輯也會建在這個專屬 router（與對應的 `modules/travel_records/travel_estimate.py` 等）之下，不會再回到 eco_records。
> **2026-09-16 二次更正（整專案檔案結構重構）**：舊有的集中式 `routers/` 目錄已移除，全面改為 `modules/<模組>/{router.py, schema.py, service.py}` 三件式結構——**Pydantic model 不再放在 `router.py`，一律移到同模組的 `schema.py`**（`TravelRecordCreate` / `TravelRecordUpdate` 現位於 `modules/travel_records/schema.py`）；泛用 CRUD 層也從 `services/crud.py` 搬到 `shared/crud.py`。本文件下方所有「Pydantic model 見 `modules/travel_records/router.py`」「`services/crud.py`」的舊寫法請一併改讀 `modules/travel_records/schema.py`／`shared/crud.py`。
> 認證機制細節（登入、雙 token、401 攔截器）不重述，見 `Eco-Sensing_App_驗證機制_開發參考.md`；本文件假設 App 已持有有效 `access_token`。

---

## 0. 一句話定位（v28 更新）

**OCR／GPT-4o NER／TDX 里程查詢／Google Maps 換算全部跑在後端**，App 掃描頁只是「拍照／選圖上傳入口」。完整流程為：

> **App 拍照上傳 → 後端 OCR＋NER →（可選）`POST /api/travel-records/preview` 試算里程／碳排 → App 顯示稽核清單供員工人工確認／editable → 員工確認送出 → `POST /api/travel-records`（後端以最終值重算一次里程／碳排、不採信前端帶回值）→ 入庫**

**⚠️ 現況實作提醒**：`TravelRecordCreate` / `TravelRecordUpdate` 的**輸入欄位形狀**（見 §2）與 `POST /api/travel-records/preview` 路由（§5／§7.1）已落地，但**里程/碳排的實際計算邏輯（OCR／NER 管線、TDX／Maps 查詢）尚未串接**，preview 現況恆回 `degraded: true` ＋ 空值；`entry_source` 三態標記寫入亦未實作。目前建立紀錄後 `co2e_kg` 恆為 `null`（顯示「尚未計算」），`distance_km` 需由 App 端在確認畫面帶入（無論正常或 degraded），因後端尚未有自動覆寫邏輯。App 端開發可先依本文件欄位形狀對接，實際計算生效時機另行公告。

---

## 1. 欄位可編輯性（與 App 收據確認對話框一致）

依 §4.1 [D2](6) 與 `receipt_confirmation_fields_0915.md` 定案：

| 欄位 | 對應 API 欄位 | 可編輯性 | 說明 |
| ------ | ------ | ------ | ------ |
| 票據類型 | `transport_mode` | **可編輯**（下拉選單） | 選項：`高鐵電子票`／`App乘車截圖`／`計程車紙本收據`／`其他`。**此欄位語意已從「交通工具代碼」改為「票據類型」**，取代舊版 `track_type` |
| 票據日期 | `travel_date` | **可編輯**（日期選擇器，僅年月日） | App 顯示格式 `yyyy/MM/dd hh:mm a`，落 API 僅取日期部分（`YYYY-MM-DD`） |
| 起站 | `origin` | **可編輯**（文字輸入框） | |
| 訖站 | `destination` | **可編輯**（文字輸入框） | |
| 金額 | `amount` | **可編輯**（數字輸入框，NT$） | 現為**必填**（非 nullable），對應 App `_totalFeeController` 型別 `double` |
| 里程 | `distance_km` | **條件式可編輯**：正常情形唯讀（顯示 TDX／Maps 換算結果）；**唯 degraded（換算失敗）時開放手填** | 現況實作尚未有後端計算，App 端暫時一律自行帶值，見 §0 提醒 |
| 碳足跡（預估） | `co2e_kg` | **一律唯讀，全由後端計算** | `POST`/`PATCH` **不接受 client 指定**，帶了也會被忽略；`null` 時 App 顯「尚未計算」 |
| 預估獎勵（經驗值／碳幣） | — | 唯讀 | 非本端點欄位，屬遊戲化模組（§8.1 App1.7），不在 `travel_record` 表內 |

**不得帶欄位**（一律由後端處理，client 傳入無效或會被忽略）：

- `employee_id`：由 `Authorization: Bearer` 解出（[A3] 全系統鐵律）
- `co2e_kg`：衍生值，一律後端計算，開放手填等同開作弊後門（[D2](6)）
- `factor_id`：排放係數列由後端依 `transport_mode`／`travel_date` 內部查找，App 不需知道也不應指定
- `id` / `created_at` / `updated_at`：資料庫自動產生
- `entry_source`：三態來源標記（`ai`／`ai_edited`／`manual`），由後端依「AI 預填是否被員工修改」自動判定寫入，**App 不傳此欄位**（現況實作尚未落地此邏輯，見 §0）

---

## 2. 端點總覽

| Method | 路徑 | 認證 | 用途 |
| ------ | ---- | ---- | ---- |
| `GET` | `/api/travel-records` | 不需 Bearer（現況程式碼未掛，見 §6 提醒） | 列表（分頁） |
| `POST` | `/api/travel-records/preview` | 需 `Bearer` | **試算里程/碳排、不落庫**（§4.1 [D2](5)）——路由已落地，計算為 stub（恆 `degraded: true`），見 §5 |
| `POST` | `/api/travel-records` | **需 `Bearer`** | 建立一筆差旅紀錄，`employee_id` 由 token 解出並自動寫入 |
| `GET` | `/api/travel-records/{record_id}` | 不需 Bearer | 取單筆 |
| `PATCH` | `/api/travel-records/{record_id}` | **需 `Bearer`** | 修正既有紀錄（不改 `employee_id`） |
| `DELETE` | `/api/travel-records/{record_id}` | 不需 Bearer | 刪除（現況無擁有者檢查，見 §6） |

---

## 3. `POST /api/travel-records`

### Request Header

```
Authorization: Bearer <access_token>
Content-Type: application/json
```

### Request Body（對應 `TravelRecordCreate`，`modules/travel_records/schema.py`）

| 欄位 | 型別 | 必填 | 說明 |
| ------ | ------ | ------ | ------ |
| `transport_mode` | string | **必填** | 票據類型：`高鐵電子票`／`App乘車截圖`／`計程車紙本收據`／`其他` |
| `travel_date` | date（`YYYY-MM-DD`） | **必填** | 票據日期 |
| `origin` | string \| null | 選填 | 起站 |
| `destination` | string \| null | 選填 | 訖站 |
| `amount` | number | **必填** | 金額（NT$） |
| `distance_km` | number \| null | 選填 | 里程（km）；正常情形應由後端計算覆寫，僅 degraded fallback 時採用此值（現況見 §0 提醒） |
| `receipt_id` | string \| null | 選填 | 綁定的報銷單據 ID |
| `status` | string | 選填，預設 `"pending"` | 紀錄狀態；**無 enum 限制與狀態機邏輯** |

> **不得帶欄位**：`employee_id`、`co2e_kg`、`factor_id`、`entry_source`（見 §1）。

### Request 範例

```json
// 軌 A：高鐵電子票
{
  "transport_mode": "高鐵電子票",
  "travel_date": "2026-09-14",
  "origin": "台北",
  "destination": "台中",
  "amount": 700,
  "distance_km": 165.4,
  "receipt_id": "EXP-2026-0914-01"
}
```

```json
// 軌 B：計程車紙本收據（員工手填起訖）
{
  "transport_mode": "計程車紙本收據",
  "travel_date": "2026-09-14",
  "origin": "台北車站",
  "destination": "南港軟體園區",
  "amount": 320,
  "distance_km": 8.2,
  "receipt_id": "EXP-2026-0914-02"
}
```

```json
// 軌 C：App 乘車截圖
{
  "transport_mode": "App乘車截圖",
  "travel_date": "2026-09-14",
  "origin": "信義區",
  "destination": "內湖科技園區",
  "amount": 280,
  "distance_km": 6.5,
  "receipt_id": "EXP-2026-0914-03"
}
```

### Response 201（`return=representation`，PostgREST 回寫入後全列）

```json
{
  "id": "b3e2c1a0-....-....-....-............",
  "employee_id": "3f1a9c22-....-....-....-............",
  "factor_id": null,
  "transport_mode": "高鐵電子票",
  "origin": "台北",
  "destination": "台中",
  "travel_date": "2026-09-14",
  "amount": 700,
  "distance_km": 165.4,
  "co2e_kg": null,
  "receipt_id": "EXP-2026-0914-01",
  "status": "pending",
  "created_at": "2026-09-14T09:12:33.201+00:00",
  "updated_at": "2026-09-14T09:12:33.201+00:00"
}
```

> `co2e_kg` 目前恆為 `null`（計算引擎未落地，見 §0）。App 端「碳足跡（預估）」欄位在收到 `null` 時應顯示「尚未計算」，**不可自行代算或以前端試算值頂替入庫值**。

### 錯誤情況

| 狀況 | 回應 |
| ------ | ------ |
| 缺 `Authorization` header | `401 { "detail": "Missing bearer token" }` |
| Access token 過期 | `401 { "detail": "Access token expired" }`（帶 `WWW-Authenticate: Bearer`）→ 走 401 攔截器換發＋重放 |
| Access token 無效／格式錯 | `401 { "detail": "Invalid access token" }` |
| 缺必填欄位（`transport_mode` / `travel_date` / `amount`）或型別錯 | `422`（FastAPI/Pydantic 自動驗證） |

---

## 4. `PATCH /api/travel-records/{record_id}`（修正既有紀錄）

- Header 同上需 `Bearer`；欄位皆選填（對應 `TravelRecordUpdate`，僅送要改的欄位），欄位集合與 §3 相同（不含 `co2e_kg`／`factor_id`／`entry_source`）。
- 全部欄位皆為 `None` / 不帶任何欄位 → 回 `400 { "detail": "No fields to update" }`。
- `record_id` 不存在 → `404 { "detail": "travel_record record not found" }`。

```json
// Request 範例：稽核後修正起訖點
{ "origin": "台北車站", "destination": "台中車站" }
```

---

## 5. `POST /api/travel-records/preview`（試算端點，§4.1 [D2](5)）

> 路由已落地（`modules/travel_records/router.py`），對應 Pydantic model：`TravelRecordPreviewRequest` / `TravelRecordPreviewResponse`（`modules/travel_records/schema.py`）。**里程／碳排計算目前仍為 stub**（`modules/travel_records/travel_estimate.py`），恆回 `degraded: true` ＋ 空值，待 §7.3／§7.4（OCR／NER／TDX／Maps）完成後才會換成真實計算，App 端可先對接本端點的 I/O 契約。

- 認證：需 `Bearer`（防匿名濫打 TDX／Maps 配額），但**不落庫、不碰 `employee_id`、不定 `entry_source`**。
- Request：`origin`／`destination`／`transport_mode`／`travel_date`（皆必填，缺任一 → `422`）。
- Response 200：`distance_km`／`co2e_kg`／`factor_id`／`degraded`（純回傳，App 僅用於確認畫面顯示）。**現況因計算引擎未串接，恆為 `degraded: true` ＋ 三者皆 `null`**。
- **degraded 降級**：TDX／Maps 查不到里程（地名無法解析／外部 API 中斷，或現況 stub 尚未實作）時回 `HTTP 200` ＋ 空 `distance_km`/`co2e_kg` ＋ `"degraded": true` 旗標，**非 4xx/5xx**；App 收到 `degraded: true` 才開放里程欄手填（見 §1）。
- preview 回傳值僅供顯示，**送出 `POST /api/travel-records` 時後端會重算**，不會採信 preview 帶回的值（防竄改）——此重算邏輯本身亦待 §7.4 完成。
- 測試：`tests/test_travel_records_preview.py`（401 缺 Bearer、200 degraded、422 缺必填欄位）。

---

## 6. 現況提醒（App 端整合前應留意）

- **本次未落地項目**（見 §0）：OCR／NER 管線、里程/碳排後端自動計算、`entry_source` 寫入邏輯（`preview` 路由本身已落地，見 §5／§7.1，但計算為 stub）。App 端目前仍需自行完成里程換算並帶值於 `distance_km`；`co2e_kg` 恆回 `null`。
- **GET/DELETE 端點目前未掛 `get_current_employee`**，即不需 Bearer 也可呼叫，且 `GET /api/travel-records` 列表**不會依呼叫者過濾**，會回所有員工的紀錄；`DELETE` 亦無擁有者檢查，任何人可刪任意紀錄（v28 §5.1 已列為 P1 待補項目）。App 端「我的差旅紀錄」列表暫時需自行以回傳的 `employee_id` 過濾。
- `status` 欄位**無資料庫 enum 約束、無狀態機**（`db/schema.sql` 僅 `text not null default 'pending'`），App 若要用它驅動 UI，需與後端另行約定允許值。
- 完整欄位與型別以 `modules/travel_records/schema.py` 的 `TravelRecordCreate` / `TravelRecordUpdate`（Pydantic model）為準，本文件為求可讀性做了摘要，異動時請重新核對程式碼。

---

## 7. 開發步驟表

> 依 §0 現況（僅落地 `TravelRecordCreate`/`TravelRecordUpdate` 輸入欄位形狀）排出後續開發順序。**本文件僅將第 1、2、5 項展開為可執行的細部步驟**；第 3、4 項屬 OCR／NER／外部 API 計算引擎範疇，僅列大項以標示順序與依賴關係，細節開發步驟不在本文件範圍（見文末「附註」）。
>
> 狀態標記：⬜ 未開始　🔄 進行中　✅ 已完成　🚧 阻塞／待決策

### 7.1 建立 `POST /api/travel-records/preview`（對應 §5）

| # | 步驟 | 對應章節／檔案 | 狀態 |
| --- | ------ | ------ | ------ |
| 1.1 | 定義 `TravelRecordPreviewRequest`（`origin`／`destination`／`transport_mode`／`travel_date`）與 `TravelRecordPreviewResponse`（`distance_km`／`co2e_kg`／`factor_id`／`degraded`）兩個 Pydantic model | `modules/travel_records/schema.py` | ✅ |
| 1.2 | 新增路由 `POST /api/travel-records/preview`，掛 `Depends(get_current_employee)`；僅驗證身分，**不**寫入 `employee_id`、不落庫 | `modules/travel_records/router.py` | ✅ |
| 1.3 | 里程／碳排計算暫以 stub 串接（回傳 `null` + `"degraded": true`），待 7.3／7.4（項目 3、4）完成後替換為真實計算，避免 preview 端點被計算引擎進度卡住 | `modules/travel_records/travel_estimate.py` | ✅ |
| 1.4 | 實作 degraded 邏輯：TDX／Maps 查無結果時回 `HTTP 200` + 空值 + `degraded: true`，**不得**回 4xx/5xx（§5 定案） | 同上（stub 現況：一律 degraded，真實 TDX／Maps 查無結果分支待 7.4） | ✅ |
| 1.5 | 撰寫測試：401（缺 Bearer）、200 degraded、422（缺必填欄位）；200 正常（非 degraded）待 7.4 真實計算落地後補測 | `tests/test_travel_records_preview.py` | ✅ |
| 1.6 | 回填本文件 §5 的「尚未實作」註記與 §2 端點總覽 | 本文件 | ✅ |

### 7.2 App 上傳圖片／照片：初步回饋（確認 Request／Response 2xx／4xx／5xx）

> 目的：先把「拍照上傳」這段 I/O 契約釘死，讓 App 端可以先對接，OCR／NER 邏輯（7.3／7.4）之後再接上，不阻塞前端開發。

| # | 步驟 | 對應章節／檔案 | 狀態 |
| --- | ------ | ------ | ------ |
| 2.1 | 與 App 端確認上傳端點路徑與方法（例如 `POST /api/travel-records/scan`，`multipart/form-data`），並確認是否與 7.1 的 `preview` 端點合併或分離 | 待與 App 端對齊，回填 §2 端點總覽 | ⬜ |
| 2.2 | 定義 Request：欄位名稱（如 `file`）、允許的 content-type（`image/jpeg`／`image/png`／`application/pdf`？）、檔案大小上限 | 新路由 | ⬜ |
| 2.3 | 定義 Response 2xx：初步回饋 payload 形狀（例如 `{ "upload_id": ..., "status": "received" }`），**此階段不含 OCR 結果**，OCR 結果待 7.3／7.4 完成後再補欄位 | 新路由 | ⬜ |
| 2.4 | 定義 4xx：`400`（檔案格式不符）、`401`（缺／過期 Bearer，沿用 `get_current_employee` 既有錯誤形狀）、`413`（檔案過大）、`422`（缺 multipart 欄位） | 新路由 | ⬜ |
| 2.5 | 定義 5xx：`500`（暫存／上傳寫入失敗）；決定是否需要重試或非同步處理旗標 | 新路由 | ⬜ |
| 2.6 | 決定原始圖片暫存位置（如 Supabase Storage bucket）與存取權限；確認是否需要 `employee_id` 隔離路徑 | `db/supabase.py` 或新 storage 服務 | ⬜ |
| 2.7 | 撰寫測試：覆蓋 2xx／400／401／413／422／500 各狀況 | `tests/` | ⬜ |
| 2.8 | 回填本文件（新增「App 圖片上傳」章節，比照 §3 格式列出 Request/Response/錯誤表） | 本文件 | ⬜ |

### 7.3 建置 OpenCV、Tesseract OCR

| # | 步驟 | 對應章節／檔案 | 狀態 |
| --- | ------ | ------ | ------ |
| 3.1 | 評估 OpenCV 前處理（去雜訊／校正傾斜／裁切票據區域）與 Tesseract OCR 辨識管線 | 屬計算引擎範疇，細節不在本文件範圍 | ⬜ |
| 3.2 | 決定 OCR 產出如何餵給 7.2 的上傳結果（同步回傳 or 非同步 callback/polling） | 待與 7.2 Response 形狀整合 | ⬜ |

### 7.4 串接 GPT-4o NER、TDX／Maps

| # | 步驟 | 對應章節／檔案 | 狀態 |
| --- | ------ | ------ | ------ |
| 4.1 | 以 GPT-4o 對 OCR 文字做 NER，抽出 `origin`／`destination`／`travel_date`／`amount` 等結構化欄位 | 屬計算引擎範疇，細節不在本文件範圍 | ⬜ |
| 4.2 | 串接 TDX／Google Maps 換算里程，並接回 7.1 的 `modules/travel_records/travel_estimate.py` stub，取代暫時的 degraded-only 回傳 | 同上 | ⬜ |

### 7.5 解決 `DELETE /api/travel-records/{record_id}` 不需 Bearer 的處理方式（對應 §6）

| # | 步驟 | 對應章節／檔案 | 狀態 |
| --- | ------ | ------ | ------ |
| 5.1 | `delete_travel_record` 補上 `Depends(get_current_employee)`，比照 `update_travel_record` 的寫法 | `modules/travel_records/router.py:47-49` | ⬜ |
| 5.2 | 加入擁有者檢查：刪除前先以 `get_record("travel_record", record_id)` 取出 `employee_id`，與 token 解出的 `employee_id` 不符則回 `403` | `modules/travel_records/router.py`／`shared/crud.py` | ⬜ |
| 5.3 | 確認系統是否有「管理者可刪任意紀錄」的角色需求；目前 `employee` 表無角色欄位，若無則不處理，若有則需回頭核對 v28 §4.1 決議範圍 | 待與 context 文件核對，🚧 待決策 | ⬜ |
| 5.4 | 一併檢視 `GET /api/travel-records`（list 不過濾）、`GET /api/travel-records/{record_id}` 是否同屬本次修補範圍，或維持現況列為獨立 P1 項目（見 §6） | 待決策，範疇可能超出本次「DELETE」子題 | 🚧 |
| 5.5 | 更新錯誤情況表：新增 `401`（缺 Bearer，沿用既有形狀）、`403`（非擁有者） | 本文件 §3／新增 §7.5 對應小節 | ⬜ |
| 5.6 | 撰寫測試：無 Bearer → 401；帶他人 token 刪除非本人紀錄 → 403；本人刪除 → 200 | `tests/` | ⬜ |
| 5.7 | 回填本文件 §2 端點總覽「認證」欄與 §6 現況提醒（移除已解決項目） | 本文件 | ⬜ |

---

## 附註：不屬本文件範圍

- OCR／GPT-4o NER／TDX 里程查詢／Google Maps 換算的實作細節：屬後端計算引擎（尚未實作），非本端點契約現況範圍。
- 認證與 401 攔截器機制：見 `Eco-Sensing_App_驗證機制_開發參考.md`。
- 差旅碳排如何併入月度統計、EXP／碳幣、Shared Savings：屬計算與遊戲化模組，非本端點契約範圍。
