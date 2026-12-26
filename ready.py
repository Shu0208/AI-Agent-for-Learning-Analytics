from urllib.request import urlopen
import time
for i in range(30):
    try:
        with urlopen("http://127.0.0.1:8080/health", timeout=2) as response:
            print(response.read().decode())
            break
    except OSError:
        time.sleep(0.5)
else:
    raise SystemExit("Service startup failed. Inspect the Podman logs.")
