# TurboGemini360

A **100% local AI computer-use & personal-context agent** powered by [Ollama](https://ollama.com). Share your screen with a local LLM so it can autonomously search your **Gmail** for updates, read your **browser history & bookmarks**, and control your desktop—without sending your private data to external AI clouds.

## Features

- **Local LLM Engine (`Ollama`)**: Runs models like `qwen2.5:7b`, `llama3.2`, or `gemma3` completely offline on your machine with tool-calling support.
- **Computer Sharing & Desktop Control**: Live MJPEG screen-share dashboard (`http://localhost:3600`) + `mss` screen capture + `pyautogui` mouse/keyboard automation with built-in fail-safe (`FAILSAFE = True`, move mouse to top-left corner to abort).
- **Gmail Update Scanner**: Connects via official Google OAuth2 (read-only by default) to fetch recent/unread emails and summarize updates locally.
- **Browser History & Bookmarks Reader**: Safely copies and queries your local Chrome, Edge, or Brave `History` SQLite database and `Bookmarks` JSON across Windows, macOS, and Linux.

## Quick Start

### 1. Install Prerequisites
- **Python 3.10+**
- **[Ollama](https://ollama.com/download)** installed and running locally:
  ```bash
  ollama pull qwen2.5:7b
  ```

### 2. Clone & Install Dependencies
```bash
git clone https://github.com/TurboTwitch0/TurboGemini360.git
cd TurboGemini360
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. (Optional) Enable Gmail Sync
1. Go to [Google Cloud Console](https://console.cloud.google.com/) and create an **OAuth 2.0 Client ID (Desktop App)** with the Gmail API enabled (`gmail.readonly`).
2. Download the JSON file and save it as `credentials.json` in the project root.
3. On first run, a browser window will open to authorize read-only Gmail access and save `token.json` locally.

### 4. Launch TurboGemini360
```bash
python run.py
```
Open **http://localhost:3600** in your browser to view the live shared screen, Gmail updates, browser history/bookmarks context, and run agent tasks.

## Safety & Privacy
- `credentials.json`, `token.json`, and `.env` are excluded in `.gitignore`.
- Desktop automation uses `pyautogui.FAILSAFE = True`: slam your cursor to the top-left corner of your screen at any time to immediately stop the agent.
- All inference runs locally via Ollama (`http://localhost:11434`).
