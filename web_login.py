import sys
import threading
import time

try:
    import webview
except ImportError:
    webview = None


def _run_standalone_login():
    if webview is None:
        print("ERR:pywebview belum terpasang. Jalankan: pip install pywebview", flush=True)
        sys.exit(1)

    captured = {"cookie": None}

    window = webview.create_window(
        "Login Resmi Roblox — RbxDeck",
        "https://www.roblox.com/login",
        width=480,
        height=680,
        resizable=True,
    )

    def poll_cookie():
        while captured["cookie"] is None:
            time.sleep(1.0)
            try:
                cookies = window.get_cookies()
                for c in cookies:
                    item = c.get(".ROBLOSECURITY") if hasattr(c, "get") else None
                    if item and getattr(item, "value", None):
                        val = item.value.strip('"')
                        if val.startswith("_|WARNING:"):
                            captured["cookie"] = val
                            print(f"COOKIE_CAPTURED:{val}", flush=True)
                            time.sleep(0.4)
                            window.destroy()
                            return
            except Exception:
                pass

    threading.Thread(target=poll_cookie, daemon=True).start()
    webview.start(private_mode=True)


if __name__ == "__main__":
    _run_standalone_login()