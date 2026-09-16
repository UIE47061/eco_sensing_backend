# eco_sensing_backend

FastAPI backend project using routers.

## Project Structure

```text
app.py
modules/
  eco_agent/                  # Eco-Agent (auto sensing)
    auth.py
    router.py
    service.py
  eco_sensing_app/
    app_auth/                 # App login / token / session
      router.py
      service.py
    digital_usage_manual/     # Digital usage (manual upload)
      router.py
  elevator/                   # placeholder, not yet wired into app.py
  organizations/              # Company / Department / Employee
    router.py
    service.py
  trash/                      # Waste recognition
    router.py
    service.py
    trash_processing.py
  travel_records/
    router.py
shared/                       # cross-module utilities
  crud.py
  supabase_health.py
util/
  config.py
scripts/
  seed_test_accounts.py
db/
```

## Setup

macOS / Linux:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

> If `Activate.ps1` is blocked by execution policy, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

Windows (cmd.exe):

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.example .env
```

## Run

```bash
uvicorn app:app --reload
```

Or:

```bash
python app.py
```

Open:

- API docs: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health
- Companies: http://127.0.0.1:8000/api/companies
- Departments: http://127.0.0.1:8000/api/departments
- Employees: http://127.0.0.1:8000/api/employees
- Travel records: http://127.0.0.1:8000/api/travel-records
- Digital usages (manual upload): http://127.0.0.1:8000/api/digital-usages
- Eco-Agent (auto sensing): http://127.0.0.1:8000/api/agent
- Trash (waste recognition): http://127.0.0.1:8000/trash
- Supabase test: http://127.0.0.1:8000/api/supabase/test
