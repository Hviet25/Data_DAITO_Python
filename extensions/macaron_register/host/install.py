"""One-time setup: lets the DAITO Tools extension start native_host.bat by itself.

Writes com.daito.macaron_register.json next to this file and registers it under
HKCU\\Software\\Google\\Chrome\\NativeMessagingHosts (current user, no admin needed).

  install.py              find the extension ID automatically
  install.py <id> ...     add extension ID(s) by hand (shown in the popup when not installed)
  install.py --uninstall  remove the registration
"""
import glob
import hashlib
import json
import os
import re
import sys
import winreg
from pathlib import Path

HOST_NAME = "com.daito.macaron_register"
HERE = Path(__file__).resolve().parent
EXT_DIR = HERE.parents[1] / "daito_tools"
MANIFEST = HERE / f"{HOST_NAME}.json"
REG_KEY = rf"Software\Google\Chrome\NativeMessagingHosts\{HOST_NAME}"
ID_RE = re.compile(r"^[a-p]{32}$")


def unpacked_id(path: str) -> str:
    """ID Chrome gives an unpacked extension loaded from `path` (no "key" in manifest)."""
    if len(path) > 1 and path[1] == ":":
        path = path[0].upper() + path[1:]
    digest = hashlib.sha256(path.encode("utf-16-le")).hexdigest()[:32]
    return "".join(chr(ord("a") + int(c, 16)) for c in digest)


def ids_from_chrome_profiles(ext_dir: Path) -> set:
    """IDs of extensions loaded from ext_dir in any Chrome profile."""
    found = set()
    user_data = Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data"
    target = os.path.normcase(str(ext_dir))
    for pref in glob.glob(str(user_data / "*" / "*Preferences")):
        try:
            settings = json.loads(Path(pref).read_text(encoding="utf-8"))["extensions"]["settings"]
        except Exception:
            continue
        for ext_id, info in settings.items():
            path = (info or {}).get("path") or ""
            if path and os.path.normcase(os.path.abspath(path)) == target:
                found.add(ext_id)
    return found


def existing_ids() -> set:
    try:
        origins = json.loads(MANIFEST.read_text(encoding="utf-8"))["allowed_origins"]
    except Exception:
        return set()
    return {o.split("//")[1].strip("/") for o in origins}


def uninstall() -> None:
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, REG_KEY)
    except FileNotFoundError:
        pass
    MANIFEST.unlink(missing_ok=True)
    print("Đã gỡ Macaron Register native host.")


def install(manual_ids: list) -> int:
    bad = [i for i in manual_ids if not ID_RE.match(i)]
    if bad:
        print(f"[X] ID không hợp lệ: {', '.join(bad)} (32 chữ cái a-p, xem chrome://extensions)")
        return 1
    ext_dir = Path(os.path.realpath(EXT_DIR))
    from_profiles = ids_from_chrome_profiles(ext_dir)
    ids = sorted(set(manual_ids) | from_profiles | {unpacked_id(str(ext_dir))} | existing_ids())

    MANIFEST.write_text(json.dumps({
        "name": HOST_NAME,
        "description": "DAITO Tools - Macaron Register",
        "path": str(HERE / "native_host.bat"),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{i}/" for i in ids],
    }, indent=2), encoding="utf-8")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as key:
        winreg.SetValue(key, "", winreg.REG_SZ, str(MANIFEST))

    print("[OK] Đã cài Macaron Register cho Chrome.")
    print(f"     Extension: {ext_dir}")
    print(f"     ID: {', '.join(ids)}" + ("" if from_profiles else "  (tính từ đường dẫn)"))

    sys.path.insert(0, str(HERE))
    try:
        import register_core
        missing = register_core.missing_templates()
        print(f"[X] Thiếu template: {', '.join(missing)}" if missing else "[OK] Template đủ 5 file")
    except ImportError as exc:
        print(f"[X] Thiếu thư viện ({exc}) - chạy setup.bat ở thư mục gốc.")
        return 1
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--uninstall" in args:
        uninstall()
        sys.exit(0)
    sys.exit(install(args))
