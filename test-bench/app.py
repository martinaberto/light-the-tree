"""Light the Tree – test bench. Starts the local server and opens the app in your browser.

    pixi run start          real headsets, or Try demo for a simulated one
    python app.py --port 8800 --no-browser
"""

import argparse
import threading
import webbrowser
from pathlib import Path

from christmas.game import Game
from christmas.server import make_server

HERE = Path(__file__).parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args()

    game = Game(recordings_dir=HERE / "recordings")
    server = make_server(game, web_dir=HERE / "web", port=args.port)
    url = f"http://127.0.0.1:{args.port}/"

    print(f"Light the Tree test bench: {url}")
    print(f"Recordings go to {HERE / 'recordings'}")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        print("Stopping...")
        server.server_close()
        game.close()


if __name__ == "__main__":
    main()
