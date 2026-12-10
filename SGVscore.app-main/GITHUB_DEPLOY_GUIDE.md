# 🚀 How to Publish SOVEX PRO on GitHub & Keep Live Updates Automatic

Your folder `SGVscore.app-main` is now fully prepared for GitHub and live cloud hosting!

---

## 📦 Part 1: What Documents / Files Are Needed

### ✅ Files to Upload to GitHub (Included & Ready)
| File / Folder | Purpose |
|---|---|
| `streamlit_app.py` | Main web dashboard UI, charts, history, and exports |
| `scanner_engine.py` | Stock data fetcher, company-name & multi-column parser, SGVscore engine |
| `requirements.txt` | Clean Python package list for cloud servers (`streamlit`, `yfinance`, `plotly`, etc.) |
| `.streamlit/config.toml` | Dark theme, upload size, and server settings for live hosting |
| `assets/bg.jpg` & `assets/bg_contour.jpg` | Dashboard background artwork |
| `sample_100_watchlist.csv` | Sample watchlist CSV |
| `.gitignore` | Blocks private/local files from being uploaded |
| `README.md` | Project overview & instructions |
| `.devcontainer/devcontainer.json` | Optional GitHub Codespaces setup |

### 🚫 Files Automatically Excluded (Do NOT Upload)
`.gitignore` keeps these out of GitHub:
- `.venv/` (your local Windows Python environment — cloud builds its own Linux environment from `requirements.txt`)
- `.cache_data/` and `__pycache__/` (temporary cached data)
- `.scan_history.json` (your personal local scan history)
- `*.bat`, `*.url`, `test_*.py`, `render_mockup_preview.py` (Windows-only launchers and local test scripts)

---

## 🌐 Part 2: How to Upload to GitHub & Publish the Website

### Method A: Using GitHub Website (No Commands Needed)
1. Go to [github.com](https://github.com) and create a **New Repository** (e.g., `SOVEX-PRO` or `SGVscore.app`). Keep it **Public** (free Streamlit hosting works out of the box on public repos; private repos also work on Streamlit Cloud).
2. Click **"uploading an existing file"**.
3. Open `SGVscore.app-main` on your computer and upload:
   - `streamlit_app.py`
   - `scanner_engine.py`
   - `requirements.txt`
   - `README.md`
   - `sample_100_watchlist.csv`
   - `.gitignore`
   - `assets` folder (drag the folder so `assets/bg.jpg` stays inside `assets/`)
   - `.streamlit` folder (so `.streamlit/config.toml` stays inside `.streamlit/`)
   > **Important:** Do NOT upload `.venv`, `.cache_data`, `__pycache__`, or `.scan_history.json`.
4. Click **Commit changes**.

### Method B: Using Git in Terminal (Fastest for Future Updates)
Open PowerShell inside `SGVscore.app-main`:
```powershell
git init
git add .
git commit -m "Initial release of SOVEX PRO V2.5"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/<YOUR_REPO_NAME>.git
git push -u origin main
```
*(Because `.gitignore` is already set up, `git add .` automatically skips `.venv/`, `.cache_data/`, and `.scan_history.json`!)*

### Step 3: Publish Live on Streamlit Community Cloud (Free)
1. Go to [share.streamlit.io](https://share.streamlit.io/) and sign in with your GitHub account.
2. Click **Create app** → **Deploy a public app from GitHub**.
3. Choose:
   - **Repository**: `<YOUR_USERNAME>/<YOUR_REPO_NAME>`
   - **Branch**: `main`
   - **Main file path**: `streamlit_app.py`
4. Click **Deploy!** In 1–2 minutes, you will get a live public link (e.g., `https://sovex-pro.streamlit.app`) that anyone can open on phone or desktop.

---

## 🔄 Part 3: How Updates Work After Users Give Feedback

**Yes — updates are automatic, just like app updates (and even faster for users)!**

1. **Test locally first**: Make your changes in `SGVscore.app-main` and verify them locally with `Run_Sovex_Pro.bat` (without disturbing live users).
2. **Push the update to GitHub**:
   - Either run:
     ```powershell
     git add .
     git commit -m "Fix/update based on user feedback"
     git push
     ```
   - Or upload the edited file (`streamlit_app.py` / `scanner_engine.py`) directly on GitHub.
3. **Automatic Live Rollout**:
   - Streamlit Community Cloud watches your GitHub `main` branch.
   - Within **30–60 seconds** of your push, the live website automatically updates itself.
   - **Users don't have to download or install anything** — the moment they open or refresh the link, they immediately get your new version!
   - *(Tip: If someone is in the middle of a scan at the exact second an update deploys, their browser tab will simply reset to the updated app.)*
