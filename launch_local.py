"""Start the local database and open the application once it responds."""
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
import webbrowser

from app import configuration


def main():
    config = configuration()
    url = f"http://127.0.0.1:{int(config.get('PORT', 8090))}/"
    opener = build_opener(ProxyHandler({}))

    def ready():
        try:
            with opener.open(url + 'login', timeout=1) as response:
                return '証明書貸出管理'.encode() in response.read()
        except (OSError, URLError):
            return False

    def open_when_ready():
        for _ in range(40):
            if ready():
                print(f'Open {url}', flush=True)
                if '--no-browser' not in sys.argv:
                    webbrowser.open(url)
                return
            time.sleep(0.25)

    if ready():
        open_when_ready()
        return 0

    project = Path(__file__).resolve().parent
    result = subprocess.run([sys.executable, str(project / 'setup_local.py')], cwd=project)
    if result.returncode:
        return result.returncode
    threading.Thread(target=open_when_ready, daemon=True).start()
    try:
        return subprocess.call([sys.executable, '-u', str(project / 'app.py')], cwd=project)
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
