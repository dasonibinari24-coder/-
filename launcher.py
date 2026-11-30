"""Windows entry point for the installed local-only service."""
import threading
import time
import webbrowser

from app import app


def open_browser():
    time.sleep(1.2)
    webbrowser.open("http://127.0.0.1:8080")


if __name__ == "__main__":
    threading.Thread(target=open_browser, daemon=True).start()
    app.run(host="127.0.0.1", port=8080, debug=False, use_reloader=False)
