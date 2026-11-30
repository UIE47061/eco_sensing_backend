# ⚙️ Eco-Sensing Backend：企業範疇三碳排 AI 智慧核算後端 API

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=flat&logo=supabase&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat&logo=docker&logoColor=white)
![Hugging Face](https://img.shields.io/badge/Hugging_Face_Spaces-FFD21E?style=flat&logo=huggingface&logoColor=black)
![Status](https://img.shields.io/badge/Status-Active_Development-brightgreen)

> **Eco-Sensing 系統的資料中樞：統一處理員工 App、Eco-Agent 桌面代理程式、智慧垃圾桶的身份認證與資料上行，並負責碳排運算。**

本 Repository 為 Eco-Sensing 系統的**後端 API（FastAPI + Supabase）**，其他元件見下方「相關 Repository」。

## 🔗 相關 Repository (Related Repositories)

| Repository | 內容 |
|------------|------|
| [eco_sensing_app](https://github.com/GuavaCode233/eco_sensing_app) | 員工端 Flutter App：登入、差旅單據掃描、垃圾桶投遞、Eco-Agent 綁定、手動上傳用紙量 |
| **eco_sensing_backend**（本 Repo） | 後端 API（FastAPI + Supabase）：身份認證、碳排運算引擎、各模組資料端點 |
| [eco-agent](https://github.com/GuavaCode233/eco-agent) | Eco-Agent 桌面代理程式（Go）：收集電腦、印表機、雲端儲存用量並上傳 |

> 各 Repository 的 README 未必與最新進度同步，系統規格以 App Repo 的 [專案 Context 文件](https://github.com/GuavaCode233/eco_sensing_app/tree/main/docs) 為準（本 Repo `docs/` 內的副本可能落後）。

---

## 📑 目錄

- [相關 Repository](#-相關-repository-related-repositories)
- [功能概述](#-功能概述-overview)
- [API 端點](#-api-端點-endpoints)
- [技術棧](#-技術棧-tech-stack)
- [專案結構](#-專案結構-project-structure)
- [安裝與運行](#️-安裝與運行-installation)
- [環境變數](#環境變數)
- [部署](#-部署-deployment)
- [開發進度](#-開發進度-current-progress)
- [文件](#-文件-documentation)
- [團隊與專題資訊](#-團隊與專題資訊-team)
- [AI 使用聲明](#-ai-使用聲明-ai-usage-statement)

---

## 🧭 功能概述 (Overview)

| 模組 | GHG 範疇 | 資料來源 | 後端職責 |
|------|----------|----------|----------|
| App 身份認證 | — | 員工端 App | 雙 token 登入（Access 1h + Refresh 30 天，後端存 hash 可撤銷） |
| 商務差旅碳核算 | Scope 3 Cat. 6 | App 拍攝單據 | 差旅紀錄 CRUD、`preview` 里程／碳排試算 |
| 辦公室廢棄物辨識 | Scope 3 Cat. 5 | 智慧垃圾桶（樹莓派 + YOLO 分類） | 建立投遞 session、接收原始重量與分類結果、換算碳排 |
| 數位能耗監測（Eco-Agent） | Scope 2／Scope 3 Cat. 1 | 桌面 Agent、App 手動上傳 | 裝置綁定鏈、集中配置下發、批次上傳冪等去重、手動用紙量 |
| 組織資料 | — | 企業端 | 公司／部門／員工 CRUD、撤銷員工 session |
| ~~電梯搭乘追蹤~~ | Scope 1/2 | — | 已停用（`modules/elevator/` 僅保留空殼，未掛載） |

- **資料存取分兩層**：一般 CRUD 走 Supabase PostgREST（`shared/crud.py` 泛用層）；Eco-Agent 批次上傳需要條件式 upsert 與交易控制，改走 asyncpg 直連 connection pooler（`db/pool.py`）。
- **`employee_id` 一律由憑證解出**：客戶端不可在 body 指定 `employee_id`，避免冒名歸戶。
- **只收原始量、後端計算**：Eco-Agent 與垃圾桶只上送感測值，能耗與碳排換算一律在後端完成。
- **冪等去重**：`DIGITAL_USAGE` 以穩定事件 ID + partial unique index + `collected_at` 勝出規則處理重送與亂序。
- **API 文件受保護**：`/docs`、`/redoc`、`/openapi.json` 需 HTTP Basic 認證（`DOCS_USERNAME`／`DOCS_PASSWORD`）。

---

## 🔌 API 端點 (Endpoints)

完整 request／response 格式見 `/docs`（Swagger UI）。

| 模組 | 端點 | 說明 |
|------|------|------|
| 系統 | `GET /`、`GET /health` | 服務狀態、docs 認證是否已設定 |
| 系統 | `GET /api/supabase/test` | Supabase 連線測試 |
| App 認證 | `POST /api/auth/login`、`POST /api/auth/token/refresh` | 員工登入、Access Token 換發 |
| 組織 | `/api/companies`、`/api/departments`、`/api/employees` | CRUD；`POST /api/employees/{id}/revoke-sessions` 撤銷員工所有 session |
| 差旅 | `/api/travel-records` | CRUD；`POST /api/travel-records/preview` 試算（尚未串接計算引擎，目前回 `degraded=true`） |
| 廢棄物 | `POST /trash/session`、`POST /trash/{session_id}/raw-data`、`PATCH /trash/{session_id}/status` | 開啟投遞 session、樹莓派上傳原始資料、更新狀態（App 以 Supabase Realtime 訂閱進度） |
| 手動用紙量 | `/api/digital-usages` | App 員工手動上傳用紙量 CRUD（`sensing_mode='manual'`） |
| Eco-Agent | `POST /api/agent/binding-code` | ① Agent 索取綁定碼 |
| Eco-Agent | `POST /api/agent/bind` | ② App 掃碼核銷綁定碼 |
| Eco-Agent | `GET /api/agent/binding-code/{code}/token` | ③ Agent 輪詢領取 token |
| Eco-Agent | `POST /api/agent/token/refresh` | ④ Agent Access Token 換發 |
| Eco-Agent | `GET /api/agent/device-bindings`、`POST /api/agent/device-bindings/{id}/revoke` | ⑤ App 列出／撤銷本人裝置 |
| Eco-Agent | `POST /api/agent/unbind` | Agent 端主動解綁 |
| Eco-Agent | `GET /api/agent/sensor_config` | 集中配置參數 |
| Eco-Agent | `POST /api/agent/digital-usage/batch` | 批次上傳三路徑用量（`sensing_mode='auto'`） |

> Eco-Agent 端點的詳細形狀見 [Eco-Agent 後端串接進度表](docs/eco_agent/Eco-Agent_後端串接進度表.md)。

---

## 💻 技術棧 (Tech Stack)

| 類別 | 技術 |
|------|------|
| 語言 | Python 3.11 |
| 框架 | FastAPI + Uvicorn |
| 資料庫 | Supabase（PostgreSQL）：PostgREST（一般 CRUD）＋ asyncpg（connection pooler 直連） |
| 驗證 | PyJWT（Access Token）、bcrypt（密碼與 token hash） |
| 檔案上傳 | `python-multipart`、Pillow |
| 部署 | Docker → GitHub Actions → Hugging Face Spaces |
| 測試 | pytest（以假 Supabase／假 pool 取代真實資料庫） |

---

## 📂 專案結構 (Project Structure)

```text
app.py                        # FastAPI 進入點：掛載 router、docs Basic 認證、CORS、lifespan 建立 pool
modules/
├── eco_agent/                # Eco-Agent 綁定鏈、Agent 認證、集中配置、批次上傳
├── eco_sensing_app/
│   ├── app_auth/             # App 登入、雙 token、get_current_employee
│   └── digital_usage_manual/ # App 手動上傳用紙量
├── organizations/            # 公司／部門／員工
├── travel_records/           # 差旅紀錄、preview 試算
├── trash/                    # 廢棄物投遞 session、原始資料處理
└── elevator/                 # 已停用，未掛載
shared/                       # 泛用 CRUD 層、Supabase 健康檢查
db/
├── schema.sql                # 資料表定義
├── migrations/               # 增量 migration（0001–0005）
├── pool.py                   # asyncpg connection pool
└── supabase.py               # PostgREST 請求封裝
util/config.py                # 環境變數
scripts/seed_test_accounts.py # 建立測試帳號（@test.local）
tests/                        # API 測試
docs/                         # 後端規格與串接文件
```

---

## ⚙️ 安裝與運行 (Installation)

**需求**：Python 3.11

macOS / Linux：

```bash
git clone https://github.com/UIE47061/eco_sensing_backend.git
cd eco_sensing_backend

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # 填入環境變數，見下節
```

Windows（PowerShell）：

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

> 若 `Activate.ps1` 被執行原則擋下，先執行一次：`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### 啟動

```bash
uvicorn app:app --reload      # 開發用，預設 http://127.0.0.1:8000
python app.py                 # 讀 PORT 環境變數，預設 http://127.0.0.1:7860
```

- API 文件：`/docs`（需輸入 `DOCS_USERNAME`／`DOCS_PASSWORD`）
- 健康檢查：`/health`

### 資料庫

在 Supabase 執行 `db/schema.sql` 建表，再依序套用 `db/migrations/` 內的 migration。建立測試帳號：

```bash
python scripts/seed_test_accounts.py   # 需先設定 SEED_TEST_ACCOUNT_PASSWORD
```

### 測試

```bash
pip install pytest
pytest
```

## 環境變數

完整範本見 [`.env.example`](.env.example)。`.env` 已列入 `.gitignore`，切勿提交版控。

| 環境變數 | 用途 |
|----------|------|
| `PROJECT_NAME`、`VERSION` | API 名稱與版本（顯示於 `/docs`） |
| `PORT` | `python app.py` 的監聽埠，預設 `7860` |
| `DOCS_USERNAME`、`DOCS_PASSWORD` | `/docs`、`/redoc`、`/openapi.json` 的 Basic 認證帳密；未設時 docs 回 500 |
| `SUPABASE_URL` | Supabase 專案網址（PostgREST） |
| `SUPABASE_KEY`、`SUPABASE_ANON_KEY`、`SUPABASE_SERVICE_ROLE_KEY` | Supabase 金鑰（**service_role key 只可放後端**） |
| `SUPABASE_DB_URL` | asyncpg 直連字串（connection pooler，Transaction mode `6543`）；未設時 Eco-Agent 批次上傳回 500 |
| `JWT_SECRET` | 簽發 App／Agent Access Token 的密鑰 |
| `SEED_TEST_ACCOUNT_PASSWORD` | `scripts/seed_test_accounts.py` 建立的測試帳號密碼 |

---

## 🚀 部署 (Deployment)

推送到 `main` 分支時，GitHub Actions（[`.github/workflows/deploy.yaml`](.github/workflows/deploy.yaml)）會把 repo 推送到 Hugging Face Space，由 Space 依 [`Dockerfile`](Dockerfile) 建置並以 `7860` 埠啟動。

- 需在 GitHub repo secrets 設定 `HF_TOKEN` 與 `HF_SPACE_ID`（格式 `username/space-name`）。
- 部署時會以 [`README_HF.md`](README_HF.md)（Space 設定的 front matter）覆蓋 Space 上的 `README.md`；GitHub 上仍顯示本檔。
- 執行期環境變數需另外在 Hugging Face Space 的 Settings → Variables and secrets 設定。

---

## 🚀 開發進度 (Current Progress)

- [x] FastAPI 專案架構、PostgREST 泛用 CRUD 層、asyncpg connection pool
- [x] Docker + GitHub Actions → Hugging Face Spaces 自動部署
- [x] API 文件 Basic 認證保護
- [x] 組織資料（公司／部門／員工）CRUD
- [x] App 雙 token 身份認證（登入、換發、撤銷、測試帳號）
- [x] Eco-Agent 綁定鏈（①–⑤、解綁）、集中配置、批次上傳端點
- [x] App 手動上傳用紙量
- [x] 智慧垃圾桶投遞 Demo（session + Supabase Realtime）
- [x] 差旅紀錄 CRUD、`preview` 端點 I/O 契約
- [ ] migration 0004、0005 套用到 Supabase 執行個體，批次上傳對真實資料庫跑通
- [ ] 差旅單據辨識（Azure AI Document Intelligence + GPT-4o）
- [ ] 差旅碳排運算引擎（里程查找、排放係數；目前 `preview` 回 `degraded=true`）
- [ ] 廢棄物真實排放係數（目前為 Demo 示意值）與 NFC／時間窗 session
- [ ] 企業端／IT 撤銷他人裝置（待企業端認證定案）
- [ ] 上傳回應夾帶配置版本號（P2）

---

## 📚 文件 (Documentation)

| 文件 | 內容 |
|------|------|
| [專案 Context 文件（副本）](docs/Eco-Sensing_專案context文件_v33.md) | 全系統規格與決策記錄；最新版見 App Repo |
| [Eco-Agent 後端串接進度表](docs/eco_agent/Eco-Agent_後端串接進度表.md) | 後端／Agent 雙軌串接進度與端點形狀速查 |
| [Eco-Agent 後端串接需求清單（0910）](docs/eco_agent/Eco-Agent_後端串接需求清單_0910.md) | 早期後端需求清單（已由進度表取代） |
| [App 驗證機制開發參考](docs/eco_sensing_app/auth/Eco-Sensing_App_驗證機制_開發參考.md) | 雙 token 認證實作細節 |
| [驗證機制端點關係表](docs/eco_sensing_app/auth/Eco-Sensing_驗證機制_端點關係表.md) | App／Agent／企業端認證端點對照 |
| [App 差旅上傳機制開發參考](docs/eco_sensing_app/travel_records/Eco-Sensing_App_差旅上傳機制_開發參考.md) | 差旅單據上傳與 preview 流程 |
| [差旅單據確認欄位（0915）](docs/eco_sensing_app/travel_records/receipt_confirmation_fields_0915.md) | 單據辨識後員工確認畫面的欄位 |
| [ERD](db/eco_sensing_erd_0915.mmd) | 資料表關聯圖（Mermaid） |

---

## 👥 團隊與專題資訊 (Team)

本專案為大學畢業專題，團隊成員、學校與指導教授等資訊見 [eco_sensing_app 的 README](https://github.com/GuavaCode233/eco_sensing_app#-團隊與專題資訊-team)。

---

## 🤖 AI 使用聲明 (AI Usage Statement)

### 一、開發過程中使用的 AI 工具

本 Repository 在開發過程中使用了以下生成式 AI 工具作為輔助：

| 工具 | 提供者 |
|------|--------|
| Claude / Claude Code | Anthropic |
| ChatGPT | OpenAI |

**使用範圍：**

- **程式碼撰寫與重構**：產生、修改與重構 Python／FastAPI 程式碼（端點、認證、資料存取層、SQL migration）。
- **除錯與測試**：協助找出錯誤原因、撰寫 API 測試。
- **架構與規格討論**：討論系統設計與技術選型，整理規格與串接文件。
- **文件與文字潤飾**：撰寫與潤飾 README、技術文件與 commit message。

**使用原則：**

1. 所有 AI 產出的程式碼與文字，都經團隊成員審閱、修改與測試後才採用。
2. 系統架構、設計決策與最終內容由團隊成員決定，並由團隊負完全責任。
3. 未將企業機密、真實員工個人資料或任何憑證（API key、密碼、token）提供給 AI 工具。

### 二、系統功能中使用的 AI

以下 AI 技術是 Eco-Sensing 系統**本身的功能**，與開發輔助工具不同：

| 功能 | 技術 | 執行位置 | 狀態 |
|------|------|----------|------|
| 差旅單據文字擷取 | Azure AI Document Intelligence（Tesseract OCR 為備援） | 後端 | 規劃中 |
| 差旅單據語意解析 | OpenAI GPT-4o | 後端 | 規劃中 |
| 廢棄物分類 | Ultralytics YOLO Classification | 智慧垃圾桶（樹莓派） | 已串通 Demo；後端只接收分類結果 |

AI 辨識結果僅作為輔助：差旅單據的辨識欄位需由員工在 App 確認畫面上核對後才送出；碳排量一律由後端碳排運算引擎依活動數據與排放係數計算，不直接採用 AI 輸出的數值。
