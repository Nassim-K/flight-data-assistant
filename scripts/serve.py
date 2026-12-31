"""Start the web app: API + built page on http://localhost:8000.

    cd frontend && npm install && npm run build     # once, and after front-end changes
    python scripts/serve.py
For front-end development use `npm run dev` in frontend/ (port 5173) next to this server instead.
"""
import threading
import webbrowser

import uvicorn

from flights.web.api import DEFAULT_STATIC_DIR, create_app

PORT = 8000

if __name__ == "__main__":
    if not DEFAULT_STATIC_DIR.is_dir():
        print(f"No built page at {DEFAULT_STATIC_DIR}: run `cd frontend && npm run build` first (the API alone still works).")
    threading.Timer(1.5, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
    uvicorn.run(create_app(), host="127.0.0.1", port=PORT, log_level="warning")
