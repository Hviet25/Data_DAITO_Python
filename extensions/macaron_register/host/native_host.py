"""Chrome native messaging host for 📦 Macaron Register.

Chrome starts this process itself when the button "Tạo file template" is clicked
(chrome.runtime.sendNativeMessage) – nothing to start by hand, nothing left running.
Protocol: 4-byte little-endian length + UTF-8 JSON, one request -> one reply -> exit.

Requests: {"action": "ping"} | {"action": "generate", "spreadsheet_name", "csv"}
          | {"action": "open_folder", "path"}
Registered once by install.bat.
"""
import json
import os
import struct
import sys
import tempfile
import time
import traceback
from pathlib import Path

# The stdout pipe is the channel to Chrome: keep a binary handle and send prints to stderr.
if sys.platform == "win32":
    import msvcrt

    msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
    msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
CHANNEL_IN = sys.stdin.buffer
CHANNEL_OUT = sys.stdout.buffer
sys.stdout = sys.stderr

LOG_FILE = Path(tempfile.gettempdir()) / "macaron_register_host.log"


def read_message():
    raw = CHANNEL_IN.read(4)
    if len(raw) < 4:
        return None
    (length,) = struct.unpack("<I", raw)
    return json.loads(CHANNEL_IN.read(length).decode("utf-8"))


def send_message(obj) -> None:
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    CHANNEL_OUT.write(struct.pack("<I", len(data)))
    CHANNEL_OUT.write(data)
    CHANNEL_OUT.flush()


def handle(msg: dict) -> dict:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import register_core as core

    action = msg.get("action")
    if action == "ping":
        return {"ok": True, "template_dir": str(core.TEMPLATE_DIR), "output_dir": str(core.OUTPUT_DIR),
                "missing_templates": core.missing_templates()}
    if action == "generate":
        started = time.perf_counter()
        try:
            result = core.generate(msg.get("spreadsheet_name", ""), msg.get("csv", ""))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        result.update(ok=True, seconds=round(time.perf_counter() - started, 2))
        return result
    if action == "open_folder":
        target = Path(msg.get("path") or core.OUTPUT_DIR).resolve()
        root = core.OUTPUT_DIR.resolve()
        if target != root and root not in target.parents:
            return {"ok": False, "error": "Chỉ mở được thư mục output."}
        target.mkdir(parents=True, exist_ok=True)
        os.startfile(target)  # noqa: S606 - local Explorer window
        return {"ok": True}
    return {"ok": False, "error": f"Unknown action: {action}"}


def main() -> None:
    try:
        msg = read_message()
        if msg is None:
            return
        send_message(handle(msg))
    except Exception as exc:
        LOG_FILE.write_text(traceback.format_exc(), encoding="utf-8")
        send_message({"ok": False, "error": f"{exc} (chi tiết: {LOG_FILE})"})


if __name__ == "__main__":
    main()
