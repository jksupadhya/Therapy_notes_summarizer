# Deployment Guide: Therapy Notes Summarizer

This project is configured as a **unified, single-service production application**. When deployed, FastAPI serves both the REST API and the compiled React user interface on a single port.

---

## 🌟 Why It Works Anywhere (Production Architecture)

1. **Unified Host & Port Binding**:
   - The backend binds to `0.0.0.0` and dynamically reads the standard `PORT` environment variable used by cloud platforms (Render, Railway, Heroku, Cloud Run, AWS).
2. **Integrated Static & SPA Serving**:
   - `backend/__init__.py` automatically detects `frontend/dist/`.
   - All client-side React routes (`/dashboard`, `/billing`, `/login`, `/patient/home`, etc.) seamlessly fallback to `index.html`.
   - All API routes (`/api/*`) are preserved and handled by FastAPI.
3. **No CORS / Multi-Port Headaches**:
   - Because both frontend and backend run on the same domain and port in production, there are zero CORS or proxy configuration issues.

---

## 🚀 Deployment Options

### Option 1: Render.com (Recommended - Easiest & Free/Affordable)

1. Push your repository to **GitHub**.
2. Go to [Render Dashboard](https://dashboard.render.com/) and click **New + > Web Service**.
3. Select your repository.
4. Render will automatically detect the **`Dockerfile`**:
   - **Environment**: Docker
   - **Branch**: main (or master)
   - Click **Deploy Web Service**.
5. Once built, your app will be live at `https://your-app-name.onrender.com`.

*(Alternatively, use `render.yaml` blueprint: **New + > Blueprint** and select the repository).*

---

### Option 2: Railway.app

1. Go to [Railway](https://railway.app/) and create a new project.
2. Choose **Deploy from GitHub repo**.
3. Railway automatically detects the `Dockerfile` and builds the frontend and backend together.
4. Under your service settings, generate a domain (e.g. `your-app.up.railway.app`).
5. Done!

---

### Option 3: Docker / Docker Compose (Any VPS, DigitalOcean, Linode, AWS EC2)

To run anywhere with Docker:

```bash
# Build and run with persistence
docker compose up -d --build
```

Access the application in your browser at:
`http://your-server-ip:8000`

The SQLite database will be automatically persisted in `./data/therapy_notes.db`.

---

### Option 4: Manual Production Server (Ubuntu / Debian VPS)

If hosting on a bare VPS without Docker:

```bash
# 1. Clone repository
git clone <your-repo-url>
cd Therapy_notes_summarizer

# 2. Build frontend
cd frontend
npm install
npm run build
cd ..

# 3. Setup Python virtual environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 4. Start production server
export HOST=0.0.0.0
export PORT=8000
python backend/main.py
```

You can manage it as a systemd service or via `pm2`:
```bash
pm2 start "python backend/main.py" --name therapy-app
```

---

## 🔑 Environment Variables (Optional)

| Variable | Default | Description |
|---|---|---|
| `PORT` | `8000` | Port for the web server (automatically set by cloud providers) |
| `HOST` | `0.0.0.0` | Bind address (`0.0.0.0` allows outside internet access) |
| `RELOAD` | `false` | Enable/disable auto-reloading (`false` for production) |
| `DATABASE_PATH` | `data/therapy_notes.db` | Custom path for SQLite database file |
| `APP_USERNAME` | `admin` | Default clinician login username |
| `APP_PASSWORD` | `admin123` | Default clinician login password |
| `AZURE_OPENAI_KEY` | *(None)* | Optional Azure OpenAI key for live AI completions |
| `AZURE_OPENAI_ENDPOINT` | *(None)* | Optional Azure OpenAI endpoint URL |

---

## 🛠 Local Development (Dual-Server Mode)

For local development with hot reload:
1. **Backend**: `python backend/main.py` (Runs on `http://127.0.0.1:8000`)
2. **Frontend**: `cd frontend && npm run dev` (Runs on `http://localhost:5173`, proxies `/api` to backend)
