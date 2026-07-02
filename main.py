import sys
import time
import threading
import webbrowser
from server import app

def launch_browser():
    # Give Flask a brief moment to boot
    time.sleep(1.2)
    # Attempt to open Google Chrome specifically on Windows
    try:
        chrome_names = ['google-chrome', 'chrome', 'chrome-browser']
        opened = False
        for name in chrome_names:
            try:
                browser = webbrowser.get(name)
                browser.open("http://127.0.0.1:5000")
                opened = True
                break
            except Exception:
                continue
        if not opened:
            webbrowser.open("http://127.0.0.1:5000")
    except Exception:
        webbrowser.open("http://127.0.0.1:5000")

def main():
    # Start browser launcher thread
    threading.Thread(target=launch_browser, daemon=True).start()

    # Run Flask server locally (blocks the main thread to keep application alive)
    app.run(host='127.0.0.1', port=5000, debug=False, use_reloader=False)

if __name__ == '__main__':
    main()