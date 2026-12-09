"""Start the app:  python -m anonymizer  [--port 8765] [--no-browser]"""

import argparse
import threading
import webbrowser

from .config import HOST, PORT


def main() -> None:
    parser = argparse.ArgumentParser(prog="anonymizer", description="Local document anonymizer (Presidio)")
    parser.add_argument("--port", type=int, default=PORT, help=f"port to listen on (default {PORT})")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser automatically")
    args = parser.parse_args()

    try:
        import uvicorn
    except ImportError:
        raise SystemExit("uvicorn is not installed. Run:  pip install -r requirements.txt")

    url = f"http://{HOST}:{args.port}"
    print(f"Anonymizer running at {url}  (press Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    uvicorn.run("anonymizer.app:app", host=HOST, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
