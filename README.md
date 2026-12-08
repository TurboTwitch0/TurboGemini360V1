# TurboGemini360

TurboGemini360 pairs a browser workspace with a local, screen-aware desktop assistant powered by Ollama. Use the web workspace to draft a task or preview a tab or window. Run the Python dashboard on the computer you want to work with.

## Use the web workspace

Type a task brief or pick a prompt. **Open with task** opens the local dashboard with your draft filled in for review. The draft travels in the URL fragment and the dashboard removes it after reading it. **Copy task brief** also works if you prefer to paste.

**Start preview** opens the browser's display picker on supported desktop browsers. **Stop preview** or the browser's stop-sharing control ends the stream. The preview stays in the tab. You can use the task editor on a phone or in a browser without screen sharing. The local-dashboard link always opens on the device you're using.

## Start the local dashboard

Install Python 3.10 or newer and clone the project.

```sh
git clone https://github.com/TurboTwitch0/TurboGemini360V1.git
cd TurboGemini360V1
```

**Windows.** Run `Start-TurboGemini360.cmd` from the checkout. It checks for Ollama, uses Windows Package Manager if an installation is needed, pulls the default vision model, installs Python dependencies in `.venv`, and starts the dashboard. The first run needs internet access to download the dependencies and model. If the model is already installed, the launcher reuses it.

**Manual setup.** Install and start [Ollama](https://ollama.com/download). Create a virtual environment, install the requirements, and download the vision model.

```sh
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell
# .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
ollama pull qwen2.5vl:3b
python run.py
```

Open [the local dashboard](http://127.0.0.1:3600/) on the same computer. Keep its terminal open. Stop the server with Ctrl+C.

## Run a task

1. Enter your task and select **Check model** to check that Ollama can find the selected vision model.
2. On Windows, **Confirm each desktop action** asks for your approval before each input. It starts enabled and resets after every task. Other operating systems decline desktop input while confirmation is enabled.
3. Select **Run task** and bring the target window to the front on the primary monitor. **Cancel countdown** cancels before the request starts.
4. Read the answer and its steps to inspect visual verification. The agent captures a new frame for each planning step and checks the screen again after it acts. Moving the mouse to the top-left triggers PyAutoGUI's fail-safe at its next input check.

The local screen preview is an independent control. A running vision task takes its own screenshots even when the preview is off.

## Optional local context

The local agent can query recent browser history and bookmarks from supported Chrome, Edge and Brave profiles. To enable Gmail, configure the Gmail API for desktop OAuth, place the downloaded `credentials.json` beside `run.py`, and complete the read-only Google sign-in when requested. Credentials, tokens and local databases are ignored by Git. Gmail uses Google's API. Vision inference runs against local Ollama.

## Project layout

- `web/` contains the hosted, dependency-free workspace. Vercel serves this directory as static files.
- `src/turbogemini360/` contains the FastAPI dashboard, Ollama integration, desktop actions and local context adapters.
- `tests/` contains regression checks using synthetic frames, model responses and desktop inputs.

```sh
python tests/check_agent.py
python tests/check_server.py
python -m unittest discover -s tests -p "test_*.py"
```

To preview the hosted workspace locally, run `python -m http.server 8080 --bind 127.0.0.1 --directory web` and open [the local web workspace](http://127.0.0.1:8080/).
