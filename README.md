# HealthLens

HealthLens is a personal health record that runs on your own computer. You can create an account, save a profile, upload a digital PDF or an image, confirm extracted lab lines, log food and water, save a daily check-in, and ask the assistant about records that are already saved.

It does not diagnose, prescribe, or invent missing measurements. A meal, a drink, a step count, or a lab value that was not saved is shown as not recorded. A digital PDF is read with pypdf. A photo or a scanned page is read with Tesseract, which is installed on this computer. Android Health Connect stays “Not connected”; steps, sleep, exercise, and heart rate are saved only when you enter them. The assistant answers from those saved records. This computer has Ollama with `llama3.2:3b`, and `OLLAMA_MODEL` is set, so that local model is added to the answer.

No paid API or credit card is required. Food search uses a saved USDA FoodData Central list, then Open Food Facts. A nutrient number is stored only when you pick a listed food and enter a weight in grams.

## What you need

- Windows
- Node.js 20 or newer
- Python 3.11 or newer
- Docker Desktop, with the `healthlens-mysql` container running

## Start MySQL

If the container is not already running:

```powershell
docker start healthlens-mysql
```

The first time, create it:

```powershell
docker run -d --name healthlens-mysql -e MYSQL_ROOT_PASSWORD=root_local_only -e MYSQL_DATABASE=healthlens -e MYSQL_USER=healthlens -e MYSQL_PASSWORD=healthlens_local -p 3306:3306 mysql:8.4
```

## Run the Python service

```powershell
cd c:\satvika\project\medAlign\backend
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python run.py
```

Leave this window open. The service listens at http://127.0.0.1:5000 and creates the tables on startup.

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

`database.state` should be `connected`.

## Run the website

Open a second PowerShell window:

```powershell
cd c:\satvika\project\medAlign\frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173 and create an account. The password needs at least 8 characters.

## Walk through for a demo

The site is http://localhost:5173 and the API is http://127.0.0.1:5000.

You can create a local account through the registration page to explore the application.

1. Sign in, then open Profile and save a dietary preference.
2. On Reports, upload a digital PDF or a clear photo. Check the extracted lines, then confirm them. **Explain with local model** uses `llama3.2:3b` and the checked notes. The first reply can take a minute.
3. On Food, search `dal` or `egg`, enter grams, and save. On Water, add a drink.
4. On Activity, enter steps or a sleep start and end. Health Connect stays **Not connected**.
5. Open Recommendations, Check-in, Weekly insights, and Assistant. Empty items stay blank. The assistant answers from what you saved and adds the local model when Ollama is running.

## Checks

From `c:\satvika\project\medAlign\backend`:

```powershell
.\.venv\Scripts\python -m unittest discover -s tests
```

## What still depends on this computer

- Scanned reports need Tesseract. It is installed at `C:\Program Files\Tesseract-OCR\tesseract.exe`. Digital PDFs are read with pypdf because the PyMuPDF binary is blocked on this laptop.
- The assistant uses the local Ollama model `llama3.2:3b`. Ollama has to be running. If it is not, the assistant still answers from saved records.
- Android Health Connect is not part of this Windows app. The Activity page stays “Not connected” and stores the readings you type.
- The end-of-day reminder is a Windows notification from the Python service. It still runs after the browser closes. It stops when that Python window is closed. One reminder is sent each day, and it is skipped after the check-in is submitted. Quiet hours are respected.
