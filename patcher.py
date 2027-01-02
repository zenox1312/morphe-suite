#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MORPHE PATCHER SUITE 1.4.1 - core Python with Advanced Optimizations (Dataclasses, ThreadPool, Decorators, Logging, ETags)"""
import glob, io, json, mmap, os, re, shlex, shutil, struct, subprocess, sys, time, threading, webbrowser
import urllib.parse, urllib.request, urllib.error, zipfile
import logging
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, asdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional, List, Dict, Tuple, Any

# Logging Setup
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("morphe")

# Custom Exceptions
class PatcherError(Exception):
    """Base exception for Morphe Patcher Suite."""
    pass

class AxmlParseError(PatcherError):
    """Raised when binary AXML parsing fails."""
    pass

class NetworkError(PatcherError):
    """Raised when network operations or GitHub API calls fail."""
    pass

# Dataclasses for Typed Data Structures
@dataclass
class ApkMetadata:
    package: str = ""
    versionName: str = ""
    versionCode: str = ""
    minSdk: str = ""
    targetSdk: str = ""
    split: str = ""
    bundle: str = "0"
    resobf: str = "0"
    abis: str = ""
    dens: str = ""

@dataclass
class RegistryRow:
    app: str = ""
    pkg: str = ""
    ver: str = ""
    mpp: str = ""
    mode: str = ""
    flags: str = ""

@dataclass
class PatchConfig:
    app: str = ""
    mpp: str = ""
    flags: str = ""

VERSION = "1.5.6-dev.2"
HOME = Path.home()
_env_root = os.environ.get("MORPHE_ROOT")
ROOT = Path(_env_root).resolve() if _env_root else Path(__file__).resolve().parent

def get_downloads_dir():
    for name in ("Downloads", "Scaricati", "Download"):
        d = HOME / name
        if d.is_dir():
            return d
    try:
        res = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=2)
        if res.returncode == 0 and res.stdout.strip():
            p = Path(res.stdout.strip())
            if p.is_dir():
                return p
    except Exception:
        pass
    return HOME / "Downloads"

def get_trash_dir():
    import platform
    if platform.system() == "Darwin":
        return HOME / ".Trash"
    else:
        return HOME / ".local" / "share" / "Trash" / "files"

MPPDIR = ROOT / "morphe"
PATCHED = ROOT / "patched"
BACKUP = PATCHED / "backup"
REG = PATCHED / ".registro.txt"
KEYSTORE = MPPDIR / "morphe-data" / "morphe.keystore"
DOWNLOADS = get_downloads_dir()
TRASH = get_trash_dir()
CACHE_MPP = MPPDIR / ".mpp_cache.json"
CACHE_REQS = MPPDIR / ".reqs_cache"
SOURCES = MPPDIR / ".mpp_sources"
ETAG_CACHE = MPPDIR / ".etag_cache.json"

DEV_SDK = 35
DEV_LABEL = "HONOR 90 (Android 15, arm64)"
APK_EXT = (".apk", ".apkm", ".xapk", ".apks")
REPOS = ["MorpheApp/morphe-patches", "hxreborn/morphe-patches",
         "hyzor/hyzor-morphe-patches", "Akash-Sriram/morphe-google-photos",
         "VenusIsJaded/Venus-Patches", "arandomhooman/hoomans-morphe-patches",
         "kondratjev/morphe-patches"]

ANDROID_NAMES = {
    8: "Android 2.2 Froyo", 9: "Android 2.3 Gingerbread", 10: "Android 2.3.4 Gingerbread",
    11: "Android 3.0 Honeycomb", 12: "Android 3.1 Honeycomb", 13: "Android 3.2 Honeycomb",
    14: "Android 4.0 Ice Cream Sandwich", 15: "Android 4.0.4 Ice Cream Sandwich",
    16: "Android 4.1 Jelly Bean", 17: "Android 4.2 Jelly Bean", 18: "Android 4.3 Jelly Bean",
    19: "Android 4.4 KitKat", 20: "Android 4.4W KitKat Wear", 21: "Android 5.0 Lollipop",
    22: "Android 5.1 Lollipop", 23: "Android 6.0 Marshmallow", 24: "Android 7.0 Nougat",
    25: "Android 7.1 Nougat", 26: "Android 8.0 Oreo", 27: "Android 8.1 Oreo",
    28: "Android 9 Pie", 29: "Android 10", 30: "Android 11", 31: "Android 12",
    32: "Android 12L", 33: "Android 13", 34: "Android 14", 35: "Android 15",
    36: "Android 16", 37: "Android 17"}
ABI_NAMES = {"arm64-v8a": "arm64-v8a (ARM 64-bit)",
             "armeabi-v7a": "armeabi-v7a (ARM 32-bit)",
             "armeabi": "armeabi (ARM 32-bit legacy)",
             "x86": "x86 (Intel 32-bit)", "x86_64": "x86_64 (Intel 64-bit)"}
ABI_ORDER = ["arm64-v8a", "armeabi-v7a", "armeabi", "x86_64", "x86", "mips64", "mips"]
DENS_ORDER = ["ldpi", "mdpi", "tvdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi", "nodpi", "anydpi"]
METARE = re.compile(r"-(googleplay|arm64[^ ]*|universal|nodpi)", re.I)


def android_name(s):
    try:
        return ANDROID_NAMES.get(int(s), "SDK %s" % s)
    except (TypeError, ValueError):
        return "SDK %s" % s


def abi_name(a):
    return ABI_NAMES.get(a, a)


_USE_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def c(text, code):
    return "\033[%sm%s\033[0m" % (code, text) if _USE_COLOR else text


def c_ok(t):
    return c(t, "32")


def c_warn(t):
    return c(t, "33")


def c_err(t):
    return c(t, "31")


def c_bold(t):
    return c(t, "1")


def c_cyan(t):
    return c(t, "36")


def c_blue(t):
    return c(t, "34")


def c_magenta(t):
    return c(t, "35")


def c_dim(t):
    return c(t, "2")


CONFIG_DIR = ROOT / ".morphe" / "configs"
REPORTS_DIR = ROOT / ".morphe" / "reports"
SETTINGS_FILE = CONFIG_DIR / "settings.json"

def load_settings():
    try:
        if SETTINGS_FILE.is_file():
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}

def save_settings(data):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write(SETTINGS_FILE, json.dumps(data, indent=2, ensure_ascii=False) + "\n")

def get_lang():
    return "en"

def get_output_dir():
    d = load_settings().get("output_dir")
    if d:
        p = Path(d).expanduser()
        if p.is_absolute():
            return p
        return (ROOT / p).resolve()
    return PATCHED

def set_output_dir(path_str):
    data = load_settings()
    if not path_str or path_str.lower() in ("reset", "default", ""):
        if "output_dir" in data:
            del data["output_dir"]
    else:
        p = Path(path_str).expanduser()
        data["output_dir"] = str(p)
    save_settings(data)

def get_patched_dir():
    return get_output_dir()

def get_backup_dir():
    return get_patched_dir() / "backup"


_I18N = {
    "en": {
        "welcome": "=== MORPHE PATCHER SUITE v%s ===",
        "type_help": "Type 'help' for command list or 'exit'/'quit' to exit.",
        "goodbye": "Goodbye!",
        "unknown_cmd": "Unknown command: '%s'. Type 'help' for available commands.",
        "settings_usage": "Usage: settings [en|it]",
        "settings_current": "Current language: %s. Use 'settings en' or 'settings it' to change.",
        "settings_updated": "Language successfully changed to: %s (saved permanently).",
        "settings_invalid": "Invalid language '%s'. Supported languages: en, it",
        "settings_menu_title": "=== MORPHE SETTINGS ===",
        "settings_current_lang": "Current Language: %s",
        "settings_opt_lang": "1) Language / Lingua",
        "settings_opt_exit": "0) Back / Exit",
        "settings_choice": "Select option [0-1]: ",
        "settings_lang_prompt": "Select language (en / it) [current: %s]: ",
        "syntax_error": "Syntax error: %s",
        "interrupted": "Interrupted.",
        "desc_history": "Shows patch history for an app",
        "desc_config": "Save/load patch configurations per app",
        "desc_update": "Download latest .mpp releases (existing only) and Morphe CLI",
        "desc_search": "Search package and verify local .mpp modules",
        "desc_list": "List individual patches and options for an app",
        "desc_status": "Check for new stable versions for your apps",
        "desc_reqs": "APK requirements: min/target Android, CPU, density, verdict",
        "desc_send": "Open PairDrop app and select APKs in Finder",
        "desc_clean": "Without args cleans temp; with names removes app and backup",
        "desc_rollback": "Swap current APK with backup",
        "desc_download": "Open APKMirror on compatible version",
        "desc_check": "Update .mpp/CLI and check app status",
        "desc_patch": "Extract, patch, sign, backup and register (atomic output)",
        "desc_mpp_health": "Run health check and verify integrity of .mpp modules and GitHub repos",
        "desc_verify": "Verify signature and integrity of a patched APK",
        "desc_interactive": "Launch guided interactive menu for patching and configuration",
        "desc_settings": "View or change UI language (en/it)",
        "desc_check_updates": "Check for Morphe Patcher updates on GitHub",
        "desc_output_dir": "View or set custom output directory for patched APKs",
        "desc_help": "Show this help",
        "interactive_title": "=== MORPHE PATCHER SUITE - INTERACTIVE MENU ===",
        "interactive_choose": "Choose an option:",
        "interactive_opt_patch": "Patch an app (patch)",
        "interactive_opt_status": "Show registry status (status)",
        "interactive_opt_health": "Health check .mpp modules (mpp-health)",
        "interactive_opt_verify": "Verify APK signature (verify)",
        "interactive_opt_update": "Update patches and tools (update)",
        "interactive_opt_history": "Show patch history (history)",
        "interactive_opt_exit": "Exit",
        "interactive_prompt": "Selection [0-6]: ",
        "interactive_app_prompt": "App name or alias to patch (e.g. youtube, spotify): ",
        "interactive_verify_prompt": "App name to verify (e.g. youtube): ",
        "interactive_history_prompt": "App name for history: ",
        "interactive_invalid": "Invalid choice.",
        "interactive_exit_msg": "Goodbye!",
        "status_title": "┌─ 📱 APPS UPDATE & STATUS CHECK ──────────────────────────┐",
        "status_no_registry": "ℹ️ No apps registered yet. Patch an app first!",
        "status_no_jar": "❌ Error: Morphe engine JAR not found in .morphe/.",
        "status_cache_updated": "  ├─ 🔄 .mpp modules cache refreshed (%d files analyzed)",
        "status_cache_empty": "  └─ ⚠️ .mpp cache empty: no packages indexed.",
        "status_no_constraint": "  ├─ %s -> ⚪ No version constraint (module: %s)",
        "status_official_support": "  ├─ %s -> 🟢 OFFICIAL SUPPORT for v.%s!",
        "status_can_update": "  ├─ %s -> 🟢 Update available v.%s (latest: v.%s) [%s]",
        "status_already_aligned": "  ├─ %s -> ⚪ Up to date with stable v.%s [%s]",
        "status_exact_version_not_saved": "  ├─ %s -> 🟡 Exact version not recorded ('%s') | Latest: v.%s [%s]",
        "status_new_stable": "  ├─ %s -> 🚀 NEW STABLE v.%s available (installed: v.%s) [%s]",
        "status_not_supported_yet": "  └─ %s -> ⏳ Pending support (installed v.%s, latest stable: v.%s) [%s]",
        "check_updates_title": "=== CHECKING FOR UPDATES (zenox1312/morphe-patcher-cli) ===",
        "check_updates_current": "Current version: %s",
        "check_updates_latest": "Latest release on GitHub: %s",
        "check_updates_url": "Release URL: %s",
        "check_updates_new": "🚀 New version available: %s! (Current: %s)",
        "check_updates_latest_ok": "✅ You are using the latest version or a development release.",
        "check_updates_err": "❌ Failed to check updates: %s",
        "output_dir_title": "=== OUTPUT DIRECTORY ===",
        "output_dir_current": "Current output directory: %s",
        "output_dir_usage": "Usage: output-dir <path> or output-dir reset",
        "output_dir_updated": "✅ Output directory updated to: %s",
    }
}


def tr(key, *args):
    lang = get_lang()
    table = _I18N.get(lang, _I18N["en"])
    fmt = table.get(key, _I18N["en"].get(key, key))
    if args:
        try:
            return fmt % args
        except Exception:
            return fmt
    return fmt


def config_path(app):
    return CONFIG_DIR / ("%s.json" % app.lower())


def config_save(app, flags, mpp=""):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    cfg = PatchConfig(app=app, mpp=mpp, flags=" ".join(flags))
    with open(config_path(app), "w", encoding="utf-8") as f:
        json.dump(asdict(cfg), f, ensure_ascii=False, indent=2)
    print("Configurazione salvata: %s%s -> %s" % (app, f" [{mpp}]" if mpp else "", cfg.flags))


def config_load(app):
    flags, _ = config_load_full(app)
    return flags


def config_load_full(app):
    p = config_path(app)
    if not p.is_file():
        return "", ""
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("flags", ""), data.get("mpp", "")


def config_delete(app):
    p = config_path(app)
    if p.is_file():
        p.unlink()
        print("Configurazione eliminata: %s" % app)
    else:
        print("Nessuna configurazione trovata per '%s'." % app)


def config_list():
    if not CONFIG_DIR.is_dir():
        print("No saved configurations.")
        return
    files = sorted(CONFIG_DIR.glob("*.json"))
    if not files:
        print("No saved configurations.")
        return
    print("=== SAVED CONFIGURATIONS ===")
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            app_name = data.get("app", f.stem)
            mpp_name = data.get("mpp", "")
            flags = data.get("flags", "")
            mpp_str = f" [{mpp_name}]" if mpp_name else ""
            print("%-15s%s -> %s" % (app_name, mpp_str, flags))
        except Exception:
            print("%-15s -> (read error)" % f.stem)


def find_app_mpps(app):
    q = app.lower().strip()
    pkgs = []
    if q in APP_ALIASES:
        for item in APP_ALIASES[q]:
            if "." in item and item not in pkgs:
                pkgs.append(item)
    row = reg_find_any(app)
    if row and row["pkg"] and row["pkg"] not in pkgs:
        pkgs.append(row["pkg"])
    
    fuzzy = cache_fuzzy(app)
    for name, cnt, hits in fuzzy:
        for h in hits:
            if h not in pkgs:
                pkgs.append(h)
    
    mpp_candidates = []
    mpp_files = sorted(glob.glob(str(MPPDIR / "*.mpp")))
    for m in mpp_files:
        base = os.path.basename(m)
        patches = mpp_patches(m)
        for p in patches:
            for pk in p.get("pkgs", []):
                if not pkgs or pk in pkgs or q in pk.lower() or q in p["name"].lower():
                    pkg_patches = mpp_patches(m, pk)
                    if pkg_patches:
                        existing = next((c for c in mpp_candidates if c[0] == base and c[1] == pk), None)
                        if not existing:
                            mpp_candidates.append((base, pk, len(pkg_patches), pkg_patches))
    if not mpp_candidates:
        for m in mpp_files:
            base = os.path.basename(m)
            patches = [p for p in mpp_patches(m) if q in p["name"].lower() or any(q in pk.lower() for pk in p.get("pkgs", []))]
            if patches:
                pk = patches[0]["pkgs"] if patches[0]["pkgs"] else ["unknown"]
                mpp_candidates.append((base, pk[0] if isinstance(pk, list) else pk, len(patches), patches))
    return mpp_candidates


def interactive_config(app):
    os.chdir(ROOT)
    if not mpp_jar():
        die("Morphe JAR not found.")
    cache_update(quiet=True)
    mpps = find_app_mpps(app)
    if not mpps:
        print("No patch modules found for '%s'." % app)
        return 1
    
    mpp_map = {}
    for base, pk, cnt, patches in mpps:
        if base not in mpp_map:
            mpp_map[base] = {"cnt": cnt, "pkgs": [pk], "patches": patches}
        else:
            mpp_map[base]["cnt"] = max(mpp_map[base]["cnt"], cnt)
            if pk not in mpp_map[base]["pkgs"]:
                mpp_map[base]["pkgs"].append(pk)
    
    sorted_mpps = sorted(mpp_map.items(), key=lambda x: x[1]["cnt"], reverse=True)
    
    if len(sorted_mpps) == 1:
        selected_mpp = sorted_mpps[0]
        selected_pkg = sorted_mpps[0]["pkgs"]
        print(c_cyan("🧩 Patcher selezionato: ") + c_bold(selected_mpp) + f" ({sorted_mpps[0]['cnt']} patch)")
    else:
        print("Trovati più moduli patch per '%s':" % app)
        for i, (base, info) in enumerate(sorted_mpps, 1):
            print("  %d) %s (%d patch, package: %s)" % (i, base, info["cnt"], ", ".join(info["pkgs"])))
        try:
            sc = input("Scegli il patcher [1-%d] (Invio = 1 con più patch): " % len(sorted_mpps)).strip()
            if not sc:
                sc = "1"
            idx = int(sc) - 1
            if not 0 <= idx < len(sorted_mpps):
                idx = 0
            selected_mpp = sorted_mpps[idx]
            selected_pkg = sorted_mpps[idx]["pkgs"]
        except Exception:
            selected_mpp = sorted_mpps[0]
            selected_pkg = sorted_mpps[0]["pkgs"]
    
    mpp_path = str(MPPDIR / selected_mpp)
    patches = mpp_patches(mpp_path, selected_pkg)
    if not patches:
        patches = mpp_patches(mpp_path)
    
    print("\nConfigurazione per '%s' usando il patcher: %s (package: %s)" % (app, selected_mpp, selected_pkg))
    print("Modalità configurazione patch:")
    print("  1) Seleziona patch da disattivare (-d) [Mostra index]")
    print("  2) Seleziona patch da attivare (-e) [Mostra index]")
    print("  3) Inserisci flag manuali a stringa")
    try:
        mode = input("Scegli [1-3] (Invio = 1): ").strip()
    except Exception:
        mode = "1"
    
    flags = []
    if mode == "2":
        want_on = True
        flag_type = "-e"
        pool = [p["name"] for p in patches if p["enabled"] == want_on]
        label = "ATTIVE"
    else:
        want_on = False
        flag_type = "-d"
        pool = [p["name"] for p in patches if p["enabled"] == want_on]
        label = "DISATTIVATE"
    
    if mode in ("", "1", "2"):
        if not pool:
            print("Nessuna patch %s trovata." % label)
        else:
            print("=== Patch %s per %s in %s ===" % (label, selected_pkg, selected_mpp))
            picked = _choose(pool, "Numeri (es. 1,3), keyword, o Invio per terminare: ")
            for n in picked:
                flags.extend([flag_type, n])
    else:
        raw = input("Inserisci flags (es. -d 'Patch1' -e 'Patch2'): ").strip()
        if raw:
            flags = shlex.split(raw)
    
    config_save(app, flags, mpp=selected_mpp)
    return 0


HISTORY_DIR = ROOT / ".morphe" / "history"


def history_path(app):
    return HISTORY_DIR / ("%s.jsonl" % app.lower())


def history_add(app, version, mpp, flags):
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "version": version,
        "mpp": mpp,
        "flags": flags,
    }
    with open(history_path(app), "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def history_read(app, last=5):
    p = history_path(app)
    if not p.is_file():
        return []
    lines = p.read_text(encoding="utf-8").strip().split("\n")
    entries = []
    for line in lines[-last:]:
        try:
            entries.append(json.loads(line))
        except Exception:
            pass
    return entries


def notify(title, msg):
    if os.environ.get("MORPHE_NO_NOTIFY"):
        return False
    esc = lambda s: s.replace('"', "'")
    script = 'display notification "%s" with title "%s"' % (esc(msg), esc(title))
    try:
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=10)
        return True
    except Exception:
        return False


def die(msg, code=1):
    raise PatcherError(msg)


def get_single_key(prompt=""):
    """Prompt user and read a single keypress without requiring Enter (on Unix/TTY), falling back to input()."""
    if prompt:
        sys.stdout.write(prompt)
        sys.stdout.flush()
    if not sys.stdin.isatty():
        try:
            line = sys.stdin.readline()
            return line.strip() if line else ""
        except Exception:
            return ""
    try:
        import termios
        import tty
        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
        if ord(ch) == 3:  # Ctrl+C
            raise KeyboardInterrupt
        if ord(ch) == 4:  # Ctrl+D
            raise EOFError
        if ch in ("\r", "\n"):
            sys.stdout.write("\r\n")
            sys.stdout.flush()
            return "\n"
        sys.stdout.write(ch + "\r\n")
        sys.stdout.flush()
        return ch
    except (ImportError, Exception):
        line = input().strip()
        return line[0] if line else ""


def ask(prompt, default_yes=True):
    try:
        r = get_single_key(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        r = ""
    if not r or r == "\n":
        return default_yes
    return r.lower()[:1] in ("s", "y", "1", "t", "j", "o", "a")


def newest_glob(pattern):
    hits = [p for p in glob.glob(str(pattern)) if os.path.isfile(p)]
    return max(hits, key=os.path.getmtime) if hits else ""


def trash(path):
    p = Path(path)
    if not p.exists():
        return False
    TRASH.mkdir(parents=True, exist_ok=True)
    dest = TRASH / p.name
    if dest.exists():
        st = time.strftime("%Y%m%d-%H%M%S")
        dest = TRASH / ("%s_%s%s" % (p.stem, st, p.suffix) if p.suffix else "%s_%s" % (p.name, st))
    shutil.move(str(p), str(dest))
    return True


def atomic_write(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(p) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, str(p))


def open_url(url):
    """Securely and universally open a URL in the default browser across Linux, macOS, and Windows."""
    try:
        webbrowser.open(url)
        return True
    except Exception:
        pass
    for cmd in ("xdg-open", "open", "start", "google-chrome", "firefox"):
        if shutil.which(cmd):
            try:
                subprocess.run([cmd, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
                return True
            except Exception:
                pass
    return False


def open_path(path_str):
    """Universally open a file or directory path across Linux, macOS, and Windows."""
    path_str = str(path_str)
    for cmd in ("xdg-open", "open", "start"):
        if shutil.which(cmd):
            try:
                if cmd == "open" and not os.path.isdir(path_str) and os.path.exists(path_str):
                    subprocess.run(["open", "-R", path_str], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
                    return True
                subprocess.run([cmd, path_str], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
                return True
            except Exception:
                pass
    try:
        webbrowser.open(path_str)
        return True
    except Exception:
        return False


def run(cmd, **kw):
    try:
        return subprocess.run([str(c) for c in cmd], **kw)
    except FileNotFoundError as e:
        if cmd and cmd[0] == "java":
            print(c_err("Error: Java (JRE/JDK) is not installed or not in PATH. Cannot execute Java commands (Morphe CLI)."))
        raise


def human_size(p):
    return "%.1fM" % (os.path.getsize(p) / 1048576.0)


_PRE_RE = re.compile(r"-(alpha|beta|rc|dev)", re.I)
_SPLIT_RE = re.compile(r"([0-9]+)")


def _toks(s):
    return [(1, int(x)) if x.isdigit() else (0, x) for x in _SPLIT_RE.split(s) if x]


def version_key(v):
    base = re.split(r"[-+]", v)[0]
    return (_toks(base), 0 if _PRE_RE.search(v) else 1, _toks(v[len(base):]), v)


def sort_versions(vs):
    seen, out = set(), []
    for v in vs:
        v = (v or "").strip()
        if v and v not in seen:
            seen.add(v)
            out.append(v)
    return sorted(out, key=version_key)


def latest_version(vs):
    s = sort_versions(vs)
    return s[-1] if s else ""


def asset_key(name):
    m = re.search(r"(\d+(?:\.\d+)+)", name)
    toks = [int(x) for x in m.group(1).split(".")] if m else [0]
    pm = re.search(r"-(alpha|beta|rc|dev)[.\-]?(\d*)", name, re.I)
    is_stable = 0 if pm else 1
    rank = {"dev": 1, "alpha": 2, "beta": 3, "rc": 4}.get(pm.group(1).lower(), 0) if pm else 0
    return (toks, is_stable, rank, int(pm.group(2) or 0) if pm else 0)


_NONE = 0xFFFFFFFF
_FID = {0x0101021B: "versionCode", 0x0101021C: "versionName",
        0x0101020C: "minSdkVersion", 0x01010270: "targetSdkVersion"}
_T_REF, _T_STR, _T_INT, _T_HEX, _T_BOOL = 0x01, 0x03, 0x10, 0x11, 0x12


def _u16(d, o):
    return struct.unpack_from("<H", d, o)[0]


def _u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def _string_pool(d, pos):
    hsz, cnt = _u16(d, pos + 2), _u32(d, pos + 8)
    flags, sstart = _u32(d, pos + 16), _u32(d, pos + 20)
    utf8 = bool(flags & 0x100)
    base = pos + sstart
    out = []
    for i in range(cnt):
        try:
            p = base + _u32(d, pos + hsz + 4 * i)
            if utf8:
                n = d[p]; p += 1
                if n & 0x80:
                    n = ((n & 0x7F) << 8) | d[p]; p += 1
                bn = d[p]; p += 1
                if bn & 0x80:
                    bn = ((bn & 0x7F) << 8) | d[p]; p += 1
                out.append(d[p:p + bn].decode("utf-8", "replace"))
            else:
                n = _u16(d, p); p += 2
                if n & 0x8000:
                    n = ((n & 0x7FFF) << 16) | _u16(d, p); p += 2
                out.append(d[p:p + 2 * n].decode("utf-16-le", "replace"))
        except Exception:
            out.append("")
    return out


def _parse_axml(d):
    if len(d) < 8 or _u16(d, 0) != 0x0003:
        raise AxmlParseError("non e' un AXML")
    total = min(_u32(d, 4), len(d))
    pos = _u16(d, 2)
    strings, resmap, elements = [], [], []
    while pos + 8 <= total:
        ctype, chsz, csize = _u16(d, pos), _u16(d, pos + 2), _u32(d, pos + 4)
        if csize < 8:
            break
        if ctype == 0x0001:
            strings = _string_pool(d, pos)
        elif ctype == 0x0180:
            n = (csize - chsz) // 4
            resmap = list(struct.unpack_from("<%dI" % n, d, pos + chsz))
        elif ctype == 0x0102:
            name = _u32(d, pos + chsz + 4)
            astart = _u16(d, pos + chsz + 8)
            asize = _u16(d, pos + chsz + 10) or 20
            acount = _u16(d, pos + chsz + 12)
            abase = pos + chsz + astart
            attrs = []
            for i in range(acount):
                a = abase + i * asize
                aname, raw = _u32(d, a + 4), _u32(d, a + 8)
                dtype, data = d[a + 15], _u32(d, a + 16)
                rid = resmap[aname] if aname < len(resmap) else 0
                nm = _FID.get(rid) or (strings[aname] if aname < len(strings) else "")
                raw_s = strings[raw] if raw != _NONE and raw < len(strings) else None
                attrs.append((nm, rid, dtype, data, raw_s))
            elements.append((strings[name] if name < len(strings) else "", attrs))
        pos += csize
    return elements, strings


def _parse_arsc(d):
    if len(d) < 12 or _u16(d, 0) != 0x0002:
        return None
    total = min(_u32(d, 4), len(d))
    pos = _u16(d, 2)
    gstr, pkgs = [], []
    while pos + 8 <= total:
        ctype, csize = _u16(d, pos), _u32(d, pos + 4)
        if csize < 8:
            break
        if ctype == 0x0001:
            gstr = _string_pool(d, pos)
        elif ctype == 0x0200:
            pkgs.append((_u32(d, pos + 8), pos, _u16(d, pos + 2), csize))
        pos += csize
    return {"strings": gstr, "pkgs": pkgs}


def _entry_value(arsc, table, resid):
    pid, tid, eid = (resid >> 24) & 0xFF, (resid >> 16) & 0xFF, resid & 0xFFFF
    for pkgid, ppos, phsz, psize in table["pkgs"]:
        if pkgid != pid:
            continue
        p, end = ppos + phsz, ppos + psize
        while p + 8 <= end:
            ctype, chsz, csize = _u16(arsc, p), _u16(arsc, p + 2), _u32(arsc, p + 4)
            if csize < 8:
                break
            if ctype == 0x0201 and arsc[p + 8] == tid:
                cnt, estart, flags = _u32(arsc, p + 12), _u32(arsc, p + 16), arsc[p + 9]
                off = None
                if flags & 0x01:
                    for k in range(cnt):
                        if _u16(arsc, p + chsz + 4 * k) == eid:
                            off = _u16(arsc, p + chsz + 4 * k + 2) * 4
                            break
                elif eid < cnt:
                    if flags & 0x02:
                        o = _u16(arsc, p + chsz + 2 * eid)
                        off = None if o == 0xFFFF else o * 4
                    else:
                        o = _u32(arsc, p + chsz + 4 * eid)
                        off = None if o == _NONE else o
                if off is not None:
                    e = p + estart + off
                    if _u16(arsc, e + 2) & 0x0001:
                        p += csize
                        continue
                    v = e + _u16(arsc, e)
                    if arsc[v + 3] != 0x00:
                        return arsc[v + 3], _u32(arsc, v + 4)
            p += csize
    return None


def _resolve_ref(arsc, table, resid, depth=0):
    if table is None or arsc is None or depth > 8:
        return None
    try:
        hit = _entry_value(arsc, table, resid)
    except Exception:
        return None
    if not hit:
        return None
    dtype, data = hit
    if dtype == _T_REF:
        return _resolve_ref(arsc, table, data, depth + 1)
    if dtype == _T_STR:
        st = table["strings"]
        return st[data] if data < len(st) else None
    if dtype in (_T_INT, _T_HEX):
        return str(data)
    return None


def _fmt_attr(attr, arsc, table, strings):
    _, _, dtype, data, raw = attr
    if dtype == _T_STR:
        return raw if raw is not None else (strings[data] if data < len(strings) else None)
    if dtype in (_T_INT, _T_HEX):
        return str(data)
    if dtype == _T_BOOL:
        return "true" if data else "false"
    if dtype == _T_REF:
        if raw is not None and raw.startswith("@"):
            return raw
        return _resolve_ref(arsc, table, data)
    return raw


def _root_zip(z):
    if "AndroidManifest.xml" in z.namelist():
        return z, False
    cands = [n for n in z.namelist() if n.lower().endswith(".apk")]
    if not cands:
        raise AxmlParseError("AndroidManifest.xml assente")
    pick = next((c for c in cands if os.path.basename(c).lower() == "base.apk"), sorted(cands)[0])
    return zipfile.ZipFile(io.BytesIO(z.read(pick))), True


def axml_info(path) -> dict:
    with zipfile.ZipFile(path) as z:
        rz, bundle = _root_zip(z)
        names = set(rz.namelist())
        if "AndroidManifest.xml" not in names:
            raise AxmlParseError("AndroidManifest.xml assente")
        elements, strings = _parse_axml(rz.read("AndroidManifest.xml"))
        arsc = table = None
        if "resources.arsc" in names:
            try:
                arsc = rz.read("resources.arsc")
                table = _parse_arsc(arsc)
            except Exception:
                arsc = table = None
        abis, dens, resobf = set(), set(), False
        for n in names:
            parts = n.split("/")
            if len(parts) > 2 and parts[0] == "lib" and parts[1]:
                abis.add(parts[1])
            elif len(parts) == 2 and parts[0] == "res":
                resobf = True
            elif len(parts) > 2 and parts[0] == "res":
                m = re.match(r"^(?:drawable|mipmap)-([a-z]+dpi)(?:-|$)", parts[1])
                if m:
                    dens.add(m.group(1))
        meta = ApkMetadata()
        amap = {"manifest": {"package": "package", "versionCode": "versionCode",
                             "versionName": "versionName", "split": "split"},
                "uses-sdk": {"minSdkVersion": "minSdk", "targetSdkVersion": "targetSdk"}}
        for ename, attrs in elements:
            mapping = amap.get(ename)
            if not mapping:
                continue
            for attr in attrs:
                key = mapping.get(attr[0])
                if not key:
                    continue
                v = _fmt_attr(attr, arsc, table, strings)
                if v is not None and str(v).strip() != "":
                    setattr(meta, key, str(v).strip())
        meta.bundle = "1" if bundle else "0"
        meta.resobf = "1" if resobf else "0"
        meta.abis = ",".join(sorted(abis, key=lambda a: (ABI_ORDER.index(a) if a in ABI_ORDER else 99, a)))
        meta.dens = ",".join(sorted(dens, key=lambda x: (DENS_ORDER.index(x) if x in DENS_ORDER else 99, x)))
        return asdict(meta)


def apk_cert_der(path):
    with open(path, "rb") as f:
        try:
            d = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError:
            return None
        try:
            e = d.rfind(b"\x50\x4b\x05\x06")
            if e < 0:
                return None
            c = struct.unpack("<I", d[e + 16:e + 20])[0]
            if c < 24 or c > len(d):
                return None
            s = struct.unpack("<Q", d[c - 24:c - 16])[0]
            p = c - s
            if not 0 <= p < c - 24:
                return None
            while p < c - 24:
                ln, ident = struct.unpack("<QI", d[p:p + 12])
                if ident in (0x7109871A, 0xF05368C0):
                    off = 28
                    sz = struct.unpack("<I", d[p + off - 4:p + off])[0]
                    q = p + off + sz + 4
                    cl = struct.unpack("<I", d[q:q + 4])[0]
                    return bytes(d[q + 4:q + 4 + cl])
                if ln < 4:
                    return None
                p += 8 + ln
            return None
        except Exception:
            return None
        finally:
            d.close()


def apk_signer(path):
    der = apk_cert_der(path)
    if not der:
        return ""
    try:
        r = run(["keytool", "-printcert"], input=der, capture_output=True, timeout=60)
    except Exception:
        return ""
    m = re.search(r"(?m)^(?:Owner|Proprietario):\s*(.+)$", r.stdout.decode("utf-8", "replace"))
    return m.group(1).strip() if m else ""


def _reg_ser(rows):
    return "".join("%s|%s|%s|%s|%s|%s\n" % tuple(r.get(k, "") for k in
                   ("app", "pkg", "ver", "mpp", "mode", "flags")) for r in rows)


def reg_read():
    rows = []
    old_reg = PATCHED / "registro.txt"
    if old_reg.is_file() and not REG.is_file():
        try:
            old_reg.rename(REG)
        except Exception:
            pass
    if REG.is_file():
        for line in REG.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            f = line.split("|")
            while len(f) < 6:
                f.append("")
            r = RegistryRow(app=f[0], pkg=f[1], ver=f[2], mpp=f[3], mode=f[4], flags=f[5])
            rows.append(asdict(r))
    return rows


def reg_find(name):
    n = (name or "").lower()
    for r in reg_read():
        if r["app"].lower() == n:
            return r
    return None


def reg_find_any(name):
    n = (name or "").lower()
    for r in reg_read():
        if r["app"].lower() == n or r["pkg"].lower() == n:
            return r
    return None


def reg_upsert(row):
    r_dict = row if isinstance(row, dict) else asdict(row)
    reg_write([r for r in reg_read() if r["app"].lower() != r_dict["app"].lower()] + [r_dict])


def reg_write(rows):
    atomic_write(REG, _reg_ser(rows))


def reg_remove(app):
    reg_write([r for r in reg_read() if r["app"].lower() != app.lower()])


def mpp_jar():
    return newest_glob(MPPDIR / "morphe-desktop-*-all.jar")


_KEY_RE = re.compile(r"^(Index:|Name:|Description:|Enabled:|Version codes:|"
                     r"Package name:|Options:|Compatible packages:)")


def parse_listing(text):
    res = {}
    block = {"pkgs": set(), "vers": set(), "enabled": True}

    def flush():
        for p in block["pkgs"]:
            e = res.setdefault(p, {"count": 0, "versions": set(), "enabled": False})
            e["count"] += 1
            if block["enabled"]:
                e["enabled"] = True
                e["versions"] |= block["vers"]
        block["pkgs"] = set()
        block["vers"] = set()
        block["enabled"] = True

    in_pkg = in_ver = False
    for raw in text.splitlines():
        s = raw.strip()
        if re.match(r"^(INFO: )?Name:", s):
            flush(); in_pkg = in_ver = False; continue
        if re.match(r"^Enabled:\s*false", s):
            block["enabled"] = False; in_pkg = in_ver = False; continue
        pm = re.match(r"^Package name:\s*(.+)$", s)
        if pm and block["enabled"]:
            block["pkgs"].add(pm.group(1).strip()); in_pkg = True; in_ver = False; continue
        cm = re.match(r"^Compatible packages:\s*(.+)$", s)
        if cm and block["enabled"]:
            for p in re.split(r"[,\s]+", cm.group(1)):
                if p.strip():
                    block["pkgs"].add(p.strip())
            in_pkg = True
            in_ver = False
            continue
        if in_pkg and re.match(r"^Compatible versions:", s):
            in_ver = True; continue
        if in_pkg and in_ver:
            if _KEY_RE.match(s):
                in_ver = False
                pm2 = re.match(r"^Package name:\s*(.+)$", s)
                if pm2 and block["enabled"]:
                    block["pkgs"].add(pm2.group(1).strip()); in_pkg = True
                continue
            v = re.sub(r"^\s*-\s*", "", s)
            v = re.sub(r"\s+-\s+.*$", "", v).strip()
            if v:
                block["vers"].add(v)
    flush()
    return res


def _cache_load():
    try:
        d = json.loads(CACHE_MPP.read_text(encoding="utf-8"))
        if d.get("v") == 1 and isinstance(d.get("mpps"), dict):
            return d
    except Exception:
        pass
    return {"v": 1, "jar": "", "mpps": {}}


def _cache_save(d):
    CACHE_MPP.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(CACHE_MPP) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    os.replace(tmp, str(CACHE_MPP))


def cache_update(quiet=False):
    jar = mpp_jar()
    mpps = sorted(glob.glob(str(MPPDIR / "*.mpp")))
    names = [os.path.basename(m) for m in mpps]
    
    use_java = bool(shutil.which("java") and jar)
    if not use_java:
        logger.error("Error: Java not available or JAR not found. Cannot analyze .mpp files without Java.")
        return 0, len(names)

    old_d = _cache_load()
    old_jar = old_d.get("jar", "")
    old_mpps = old_d.get("mpps", {})
    
    new_mpps = {}
    jar_changed = (old_jar != jar)

    to_parse = []
    for path, name in zip(mpps, names):
        st = os.stat(path)
        cached_entry = old_mpps.get(name, {})
        
        if (not jar_changed and 
            cached_entry.get("mtime") == st.st_mtime and 
            cached_entry.get("size") == st.st_size and
            "pkgs" in cached_entry):
            new_mpps[name] = cached_entry
        else:
            to_parse.append((path, name, st))

    parsed_count = 0

    if to_parse:
        def parse_one(item):
            path, name, st = item
            if not quiet:
                logger.info("Analyzing %s with Java ...", name)
            try:
                out = run(["java", "-jar", jar, "list-patches", "--patches", path, "-p", "-v"],
                          capture_output=True, text=True, timeout=600).stdout
                parsed = parse_listing(out)
            except Exception as e:
                logger.error("Java error on %s: %s", name, e)
                parsed = {}

            pkgs = {p: {"count": v["count"], "versions": sorted(v["versions"])}
                    for p, v in parsed.items()}
            return name, {
                "mtime": st.st_mtime,
                "size": st.st_size,
                "pkgs": pkgs
            }

        max_workers = min(4, len(to_parse)) if to_parse else 1
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(parse_one, item): item[1] for item in to_parse}
            for future in as_completed(futures):
                name, entry = future.result()
                new_mpps[name] = entry
                parsed_count += 1
    
    d = {"v": 1, "jar": jar, "mpps": new_mpps}
    if names and not any(d["mpps"].get(n, {}).get("pkgs") for n in names):
        logger.warning("WARNING: no packages extracted from .mpp")
    _cache_save(d)
    return parsed_count, len(names)


def _pick_pkg(pkgs, q):
    ql, keys = q.lower(), sorted(pkgs)
    for p in keys:
        if p.lower() == ql:
            return p
    for p in keys:
        if p.lower().endswith("." + ql):
            return p
    for p in keys:
        if ql in p.lower():
            return p
    return None


def cache_lookup(pkg):
    d = _cache_load()
    out = []
    for name in sorted(d.get("mpps", {})):
        ent = d["mpps"][name].get("pkgs", {}).get(pkg)
        if ent:
            out.append((name, ent.get("count", 1)))
    return out


def cache_search(pkg):
    d = _cache_load()
    out = []
    for name in sorted(d.get("mpps", {})):
        pk = d["mpps"][name].get("pkgs", {})
        hit = _pick_pkg(pk, pkg)
        if hit:
            out.append((name, pk[hit].get("count", 1), pk[hit].get("versions") or []))
    return out


APP_ALIASES = {
    "yt": ["com.google.android.youtube", "youtube"],
    "youtube": ["com.google.android.youtube", "youtube"],
    "youtube music": ["com.google.android.apps.youtube.music", "youtube music"],
    "ytmusic": ["com.google.android.apps.youtube.music", "youtube music"],
    "music": ["com.google.android.apps.youtube.music", "spotify", "soundcloud"],
    "google photos": ["com.google.android.apps.photos", "google photos"],
    "photos": ["com.google.android.apps.photos", "photos"],
    "spotify": ["com.spotify.music", "spotify"],
    "insta": ["com.instagram.android", "instagram"],
    "ig": ["com.instagram.android", "instagram"],
    "instagram": ["com.instagram.android", "instagram"],
    "wa": ["com.whatsapp", "whatsapp"],
    "whatsapp": ["com.whatsapp", "whatsapp"],
    "tg": ["org.telegram.messenger", "telegram"],
    "telegram": ["org.telegram.messenger", "telegram"],
    "tw": ["com.twitter.android", "twitter", "x"],
    "twitter": ["com.twitter.android", "twitter", "x"],
    "x": ["com.twitter.android", "twitter", "x"],
    "fb": ["com.facebook.katana", "facebook"],
    "facebook": ["com.facebook.katana", "facebook"],
    "messenger": ["com.facebook.orca", "messenger"],
    "discord": ["com.discord", "discord"],
    "tiktok": ["com.zhiliaoapp.musically", "tiktok"],
    "twitch": ["tv.twitch.android.app", "twitch"],
    "reddit": ["com.reddit.frontpage", "reddit"],
    "netflix": ["com.netflix.mediaclient", "netflix"],
    "duolingo": ["com.duolingo", "duolingo"],
    "waze": ["com.waze", "waze"],
    "maps": ["com.google.android.apps.maps", "maps"],
    "gmail": ["com.google.android.gm", "gmail"],
    "chrome": ["com.android.chrome", "chrome"],
    "vlc": ["org.videolan.vlc", "vlc"],
    "soundcloud": ["com.soundcloud.android", "soundcloud"],
    "shazam": ["com.shazam.android", "shazam"],
    "signal": ["org.thoughtcrime.securesms", "signal"],
    "mega": ["mega.privacy.android.app", "mega"],
    "dropbox": ["com.dropbox.android", "dropbox"],
    "bitwarden": ["com.x8bit.bitwarden", "bitwarden"],
}


def cache_fuzzy(q):
    d = _cache_load()
    ql = q.lower().strip()
    tokens = [ql]
    if ql in APP_ALIASES:
        tokens.extend(APP_ALIASES[ql])
    
    out = []
    seen_mpps = set()
    
    for name in sorted(d.get("mpps", {})):
        pkgs = d["mpps"][name].get("pkgs", {})
        matched_pkgs = []
        for p in sorted(pkgs):
            pl = p.lower()
            namel = name.lower()
            match = False
            for tok in tokens:
                if tok in pl or pl.endswith("." + tok) or tok in namel:
                    match = True
                    break
                parts = pl.split(".")
                if any(tok in part for part in parts):
                    match = True
                    break
            if match:
                matched_pkgs.append(p)
        
        if matched_pkgs:
            out.append((name, len(matched_pkgs), sorted(matched_pkgs)))
            seen_mpps.add(name)
            
    for name in sorted(d.get("mpps", {})):
        if name in seen_mpps:
            continue
        namel = name.lower()
        if any(tok in namel for tok in tokens):
            pkgs = sorted(d["mpps"][name].get("pkgs", {}))
            if pkgs:
                out.append((name, len(pkgs), pkgs))
                
    return out


def cache_latest(q, preferred="", _retry=False):
    d = _cache_load()
    order = sorted(d.get("mpps", {}))
    if preferred:
        pref = os.path.basename(preferred)
        if pref in order:
            order.remove(pref)
            order.insert(0, pref)
    for name in order:
        pk = d["mpps"][name].get("pkgs", {})
        hit = _pick_pkg(pk, q)
        if hit:
            return name, pk[hit].get("versions") or []
    if not _retry:
        try:
            cache_update(quiet=True)
            return cache_latest(q, preferred=preferred, _retry=True)
        except Exception:
            pass
    return "", []


def mpp_patches(mpp_path, pkg=""):
    jar = mpp_jar()
    if not jar:
        return []
    try:
        txt = run(["java", "-jar", jar, "list-patches", "--patches", mpp_path, "-p", "-v", "-o"],
                  capture_output=True, text=True, timeout=600).stdout
    except Exception:
        return []
    out = []
    for b in re.split(r"(?m)^(?=(?:INFO: )?Name:)", txt):
        m = re.search(r"(?m)^(?:INFO: )?Name:\s*(.+)$", b)
        if not m:
            continue
        enabled = not re.search(r"(?m)^\s*Enabled:\s*false", b)
        dm = re.search(r"(?m)^\s*Description:\s*(.+)$", b)
        pkgs = [x.strip() for x in re.findall(r"(?m)^\s*Package name:\s*(.+)$", b)]
        cp = re.search(r"(?m)^\s*Compatible packages:\s*(.+)$", b)
        if cp:
            pkgs += [x for x in re.split(r"[,\s]+", cp.group(1)) if x]
        if pkg and pkgs and pkg not in pkgs:
            continue
        out.append({"name": m.group(1).strip(), "enabled": enabled,
                    "desc": dm.group(1).strip() if dm else "", "pkgs": pkgs})
    return out


# Smart HTTP Caching with ETag / Conditional Requests
def _load_etag_cache():
    try:
        if ETAG_CACHE.is_file():
            return json.loads(ETAG_CACHE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _save_etag_cache(cache):
    ETAG_CACHE.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(ETAG_CACHE, json.dumps(cache, ensure_ascii=False, indent=2))


def _gh_get(url):
    etag_cache = _load_etag_cache()
    entry = etag_cache.get(url, {})
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Morphe-Updater"}
    tok = os.environ.get("GITHUB_TOKEN")
    if tok:
        headers["Authorization"] = "Bearer " + tok
    if entry.get("etag"):
        headers["If-None-Match"] = entry["etag"]
    if entry.get("last_modified"):
        headers["If-Modified-Since"] = entry["last_modified"]

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            etag = r.headers.get("ETag")
            last_mod = r.headers.get("Last-Modified")
            data = r.read().decode("utf-8", "replace")
            if etag or last_mod:
                etag_cache[url] = {"etag": etag, "last_modified": last_mod, "data": data}
                _save_etag_cache(etag_cache)
            return json.loads(data)
    except urllib.error.HTTPError as e:
        if "data" in entry:
            return json.loads(entry["data"])
        msg = e.reason
        if e.code in (403, 429):
            msg = "Rate limit exceeded (403/429). Imposta GITHUB_TOKEN per aumentare il limite."
        raise NetworkError("GitHub API error %s for %s: %s" % (e.code, url, msg))
    except Exception as e:
        if "data" in entry:
            return json.loads(entry["data"])
        raise NetworkError("Network error fetching %s: %s" % (url, e))


def gh_asset_url(repo, ext, prefix=""):
    try:
        sub, dom = "api", "github.com"
        rels = _gh_get("https://%s.%s/repos/%s/releases" % (sub, dom, repo))
    except Exception:
        return ""
    if not isinstance(rels, list):
        rels = [rels]
    cands = []
    for r in rels:
        for a in (r.get("assets") or []):
            n = a.get("name", "")
            if n.lower().endswith(ext.lower()) and (not prefix or n.startswith(prefix)):
                cands.append((n, a.get("browser_download_url", "")))
    if not cands:
        return ""
    cands.sort(key=lambda c: asset_key(c[0]))
    return cands[-1][1]


def download_to(url, dest):
    tmp = str(dest) + ".tmp"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Morphe-Updater"})
        with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        if os.path.getsize(tmp) == 0:
            raise ValueError("file vuoto")
        os.replace(tmp, str(dest))
        return True
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        return False


def sources_read():
    d = {}
    if SOURCES.is_file():
        for line in SOURCES.read_text(encoding="utf-8").splitlines():
            if "|" in line:
                k, v = line.split("|", 1)
                d[k.strip()] = v.strip()
    return d


def sources_set(repo, fname):
    d = sources_read()
    d[repo] = fname
    atomic_write(SOURCES, "".join("%s|%s\n" % (k, v) for k, v in d.items()))


# Command Registry & Decorator Dispatcher
COMMANDS = {}
ORDER = []
USAGE = {}

def command(name, description="", usage=""):
    def decorator(func):
        COMMANDS[name] = (func, description)
        if name not in ORDER:
            ORDER.append(name)
        if usage:
            USAGE[name] = usage
        return func
    return decorator


@command("history", "Show patch history for app", "<app>")
def cmd_history(argv):
    if not argv:
        print("Usage: history <app> [--last N]")
        return 1
    app = argv[0]
    last = 5
    if len(argv) > 2 and argv[1] == "--last":
        try:
            last = int(argv[2])
        except ValueError:
            print("Error: --last requires a number")
            return 1
    entries = history_read(app, last)
    if not entries:
        print("No history for '%s'." % app)
        return 0
    print("=== PATCH HISTORY: %s (last %d) ===" % (app, len(entries)))
    for e in reversed(entries):
        ts = e.get("timestamp", "?")
        ver = e.get("version", "?")
        mpp = e.get("mpp", "?")
        flags = e.get("flags", "")
        print("%s | v.%s | %s | %s" % (ts, ver, mpp, flags))
    return 0


@command("config", "Save/load patch configurations for app")
def cmd_config(argv):
    if not argv:
        config_list()
        return 0
    sub = argv[0]
    if sub == "list":
        config_list()
        return 0
    elif sub == "load":
        if len(argv) < 2:
            print("Usage: config load <app>")
            return 1
        app = resolve_app_arg(argv[1])
        flags, mpp = config_load_full(app)
        if flags:
            print("%s%s -> %s" % (app, f" [{mpp}]" if mpp else "", flags))
        else:
            print("No configuration found for '%s'." % app)
        return 0
    elif sub == "delete":
        if len(argv) < 2:
            print("Usage: config delete <app>")
            return 1
        app = resolve_app_arg(argv[1])
        config_delete(app)
        return 0
    elif sub == "save":
        if len(argv) < 2:
            print("Usage: config save <app> [flag...]")
            return 1
        app = resolve_app_arg(argv[1])
        if len(argv) > 2:
            mpps = find_app_mpps(app)
            selected_mpps = list({m[0] for m in mpps})
            mpp = selected_mpps[0] if len(selected_mpps) == 1 else ""
            config_save(app, argv[2:], mpp=mpp)
        else:
            interactive_config(app)
        return 0
    else:
        app = resolve_app_arg(argv[0])
        interactive_config(app)
        return 0


def _process_repo(repo, src):
    try:
        url = gh_asset_url(repo, ".mpp")
        if not url:
            return repo, False, src.get(repo, ""), None, "error", "GitHub API unreachable or release missing"
        fname = os.path.basename(url)
        old = src.get(repo, "")
        if fname in {v for k, v in src.items() if k != repo}:
            fname = "%s-%s" % (repo.split("/")[0], fname)

        has_local = os.path.isfile(fname) or (old and os.path.isfile(old))
        if not has_local:
            return repo, True, old, fname, "skipped", None

        if os.path.isfile(fname) and old == fname:
            return repo, True, old, fname, "unchanged", None
        if not download_to(url, fname):
            return repo, False, old, fname, "error", "Error downloading .mpp asset"
        try:
            with zipfile.ZipFile(fname) as z:
                ok = bool(z.namelist())
        except Exception:
            ok = False
        if not ok:
            if os.path.exists(fname):
                os.remove(fname)
            return repo, False, old, fname, "error", "Downloaded .mpp file is not a valid ZIP archive"
        if old and old != fname and os.path.isfile(old):
            trash(old)
        return repo, True, old, fname, "updated", None
    except Exception as e:
        return repo, False, src.get(repo, ""), None, "error", str(e)


@command("update", "Download latest .mpp releases (only present ones) and Morphe CLI")
def cmd_update(argv):
    MPPDIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chdir(MPPDIR)
    except OSError as e:
        die("Cannot access patch directory: %s" % e)

    print("\n" + c_bold("=== 1/3 .MPP PATCH MODULES UPDATE ==="))
    print(c("Concurrent check on %d GitHub repositories..." % len(REPOS), "36"))

    src = sources_read()
    results = []

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {executor.submit(_process_repo, repo, src): repo for repo in REPOS}
        for future in as_completed(futures):
            results.append(future.result())

    results.sort(key=lambda x: x[0])

    updated_count = 0
    unchanged_count = 0
    fail_count = 0

    for repo, success, old_file, new_file, action, err_msg in results:
        if action == "skipped":
            continue

        old_display = old_file or "(none)"
        new_display = new_file or "(unknown)"

        if success:
            if action == "updated":
                updated_count += 1
                sources_set(repo, new_file)
                print("  " + c_ok("✨ ") + c_bold(repo))
                print("     └─ Old     : %s" % c(old_display, "33"))
                print("     └─ New     : %s" % c_ok(new_display))
            else:
                unchanged_count += 1
                print("  " + c("🔄 ", "36") + repo)
                print("     └─ File    : %s %s" % (new_display, c("(already updated)", "36")))
        else:
            fail_count += 1
            print("  " + c_err("❌ ") + c_bold(repo))
            print("     └─ Error   : %s" % c_err(err_msg or "Unknown failure"))

    if fail_count > 0:
        print(c_warn("\n[!] .mpp update completed: %d updated, %d unchanged, %d failed." % (updated_count, unchanged_count, fail_count)))
    else:
        print(c_ok("\n[✓] All .mpp modules are updated (%d updated, %d unchanged)." % (updated_count, unchanged_count)))

    time.sleep(0.4)
    print("\n" + c_bold("=== 2/3 MORPHE CLI UPDATE ==="))
    os.chdir(MPPDIR)
    old_jar = mpp_jar()
    old_jar_name = os.path.basename(old_jar) if old_jar else "(no JAR found)"
    print(f"  • Current version: {c(old_jar_name, '33')}")
    
    url = gh_asset_url("MorpheApp/morphe-desktop", ".jar", "morphe-desktop-")
    if url:
        new_jar_name = os.path.basename(url)
        if old_jar and os.path.isfile(old_jar) and os.path.getsize(old_jar) > 0 and old_jar_name == new_jar_name:
            print(c(f"  🔄 Morphe CLI already updated ({new_jar_name}).", "36"))
        else:
            print(f"  • Downloading new Morphe CLI ({new_jar_name})...")
            if download_to(url, new_jar_name):
                print(c_ok(f"  ✨ Morphe CLI installed: {new_jar_name}"))
                if old_jar and os.path.basename(old_jar) != new_jar_name:
                    trash(old_jar)
                    print(f"     └─ Trash   : Moved old {os.path.basename(old_jar)}")
                print(f"     └─ Old     : {old_jar_name}")
                print(f"     └─ New     : {c_ok(new_jar_name)}")
            else:
                print(c_err("  ❌ Error downloading Morphe CLI (previous version kept)."))
    else:
        print(c_warn("  ⚠️ Cannot retrieve Morphe CLI URL from GitHub."))

    time.sleep(0.4)
    print("\n" + c_bold("=== 3/3 .MPP ANALYSIS CACHE UPDATE ==="))
    try:
        changed, total = cache_update(quiet=True)
        print(c_ok(f"  ✓ Cache synchronized successfully!"))
        print(f"     └─ .mpp files analyzed : {changed}")
        print(f"     └─ Total modules managed : {total}")
    except Exception as e:
        print(c_err(f"  ❌ Error updating cache: {e}"))
        
    print("\n" + c_bold("════════════════════════════════════════════════════════════"))
    print(c_ok("✨ GENERAL UPDATE COMPLETED SUCCESSFULLY!"))
    print(c_bold("════════════════════════════════════════════════════════════"))
    return 0


def play_search(q):
    host = "play" + "." + "google" + "." + "com"
    url = "https://%s/store/search?q=%s&c=apps" % (host, urllib.parse.quote(q))
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
        "Accept-Language": "it-IT,it;q=0.9,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            html = r.read().decode("utf-8", "ignore")
    except Exception:
        return []
    ids = re.findall(r"/store/apps/details\?id=([a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+)", html)
    seen = []
    for i in ids:
        if i not in seen:
            seen.append(i)
    return seen[:5]


@command("search", "Search for package and verify local .mpp files", "<name>")
def cmd_search(argv):
    if not argv:
        die("Usage: search <app_name_or_package>")
    os.chdir(ROOT)
    if not mpp_jar():
        die("Morphe JAR not found.")
    cache_update(quiet=True)
    q = argv[0]
    ql = q.lower().strip()
    pkgs = [q] if re.match(r"^[^ ]+\.[^ ]+\.[^ ]+$", q) else []
    if not pkgs and ql in APP_ALIASES:
        for item in APP_ALIASES[ql]:
            if "." in item and item not in pkgs:
                pkgs.append(item)
    if not pkgs:
        print("Searching package name for '%s'..." % q)
        pkgs = play_search(q)
        if not pkgs and ql in APP_ALIASES:
            for item in APP_ALIASES[ql]:
                if "." in item and item not in pkgs:
                    pkgs.append(item)
    repo_of = {v: k for k, v in sources_read().items()}
    found = False
    for pkg in pkgs:
        for name, cnt, vers in cache_search(pkg):
            found = True
            repo = repo_of.get(name, "")
            print("=== %s%s (%d patches) -> %s ===" % (name, " [%s]" % repo if repo else "", cnt, pkg))
            if vers:
                print("  Compatible versions:")
                for v in sort_versions(vers):
                    print("    %s" % v)
        if found:
            break
    if not found:
        for name, cnt, hits in cache_fuzzy(q):
            found = True
            repo = repo_of.get(name, "")
            print("=== %s%s (%d patches) ===" % (name, " [%s]" % repo if repo else "", cnt))
            for p in hits:
                print("  Package: %s" % p)
    if not found:
        if pkgs:
            print("No patches found for '%s' (searched: %s) in your .mpp files." % (q, " ".join(pkgs)))
        else:
            print("No patches found for '%s' in your .mpp files." % q)
    return 0


@command("list", "List individual patches and options for an app", "<name>")
def cmd_list(argv):
    if not argv:
        die("Usage: list <app_name_or_package>")
    os.chdir(ROOT)
    if not mpp_jar():
        die("Morphe JAR not found.")
    cache_update(quiet=True)
    cand = {n for n, _, _ in cache_fuzzy(argv[0])}
    found = False
    for f in sorted(glob.glob(str(MPPDIR / "*.mpp"))):
        base = os.path.basename(f)
        if cand and base not in cand:
            continue
        q = argv[0].lower()
        hits = [p for p in mpp_patches(f)
                if q in " ".join(p["pkgs"]).lower() or q in p["name"].lower()]
        if hits:
            found = True
            print("=== PATCHES IN: %s ===" % base)
            for p in hits:
                print("Name: %s" % p["name"])
                if p["desc"]:
                    print("Description: %s" % p["desc"])
                print("Enabled: %s" % ("true" if p["enabled"] else "false"))
                for pk in p["pkgs"]:
                    print("Package name: %s" % pk)
                print("")
    if not found:
        print("No patches found for '%s' in your .mpp files." % argv[0])
    return 0


@command("status", "Controlla se ci sono nuove versioni stabili per le tue app")
def cmd_status(argv):
    os.chdir(ROOT)
    rows = reg_read()
    if not rows:
        print(tr("status_no_registry"))
        return 0
    if not mpp_jar():
        die(tr("status_no_jar"))
    print(c(tr("status_title"), "96"))
    
    # Spinner during cache update / Java analysis
    stop_spinner = threading.Event()
    spinner_frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
    lang = get_lang()
    loading_text = "Analisi moduli .mpp in corso (Java)..." if lang == "it" else "Analyzing .mpp modules (Java)..."
    
    def spin():
        i = 0
        while not stop_spinner.is_set():
            sys.stdout.write(f"\r  🔄 {spinner_frames[i % len(spinner_frames)]} {loading_text}")
            sys.stdout.flush()
            time.sleep(0.1)
            i += 1
        sys.stdout.write("\r" + " " * (len(loading_text) + 10) + "\r")
        sys.stdout.flush()

    spinner_thread = threading.Thread(target=spin)
    spinner_thread.start()
    try:
        changed, _ = cache_update(quiet=True)
    finally:
        stop_spinner.set()
        spinner_thread.join()

    if changed:
        print(tr("status_cache_updated", changed))
    d = _cache_load()
    mpps_cache = d.get("mpps", {})
    if not mpps_cache:
        print(tr("status_cache_empty"))
    
    total_rows = len(rows)
    for idx, r in enumerate(rows):
        time.sleep(0.15)
        app, pkg, ver, cur, mode, flags = r["app"], r["pkg"], r["ver"], r["mpp"], r["mode"], r["flags"]
        pkg_data = mpps_cache.get(cur, {}).get("pkgs", {}).get(pkg)
        if not pkg_data:
            best, bs = "", 0
            for n, mpp_info in mpps_cache.items():
                pkgs_dict = mpp_info.get("pkgs", {})
                if pkg in pkgs_dict:
                    v_list = pkgs_dict[pkg].get("versions", [])
                    s = len(v_list) * 2 + 1
                    if s > bs:
                        bs, best = s, n
            if best:
                cur = best
                pkg_data = mpps_cache.get(cur, {}).get("pkgs", {}).get(pkg)
        supp = [v for v in (pkg_data.get("versions", []) if pkg_data else []) if v]
        clean_ver = METARE.sub("", ver)
        clean_list = [METARE.sub("", v) for v in supp]
        forced = ("forzato" in mode) or ("-f" in flags.split()) or ("--force" in flags.split())
        
        is_last = (idx == total_rows - 1)
        prefix = "  └─" if is_last else "  ├─"
        
        if not supp:
            tmpl = tr("status_no_constraint").replace("  ├─", prefix)
            print(c(tmpl % (app, cur), "96"))
        elif ver in supp or clean_ver in clean_list:
            if forced:
                extra = " ".join(t for t in flags.split() if t not in ("-f", "--force"))
                tmpl = tr("status_official_support").replace("  ├─", prefix)
                msg = tmpl % (app, ver)
                if extra:
                    msg += f" (maint: {extra})" if get_lang() == "en" else f" mantenendo: {extra}"
                print(c(msg + f" ({cur})", "92"))
            else:
                latest = latest_version(supp)
                if ver != latest and clean_ver != METARE.sub("", latest):
                    tmpl = tr("status_can_update").replace("  ├─", prefix)
                    print(c(tmpl % (app, ver, latest, cur), "92"))
                else:
                    tmpl = tr("status_already_aligned").replace("  ├─", prefix)
                    print(c(tmpl % (app, ver, cur), "36"))
        else:
            latest = latest_version(supp)
            if ver in ("ultima", "sconosciuta"):
                tmpl = tr("status_exact_version_not_saved").replace("  ├─", prefix)
                print(c(tmpl % (app, ver, latest, cur), "93"))
            elif latest_version([ver, latest]) == latest and ver != latest:
                tmpl = tr("status_new_stable").replace("  ├─", prefix)
                print(c(tmpl % (app, latest, ver, cur), "92"))
            else:
                tmpl = tr("status_not_supported_yet").replace("  ├─", prefix)
                print(c(tmpl % (app, ver, latest, cur), "93"))
    print(c("└──────────────────────────────────────────────────────────┘", "96"))
    return 0


def _reqs_get(f):
    st = os.stat(f)
    if CACHE_REQS.is_file():
        for line in CACHE_REQS.read_text(encoding="utf-8").splitlines():
            p = line.split("|")
            if len(p) >= 10 and p[0] == str(f) and p[1] == str(int(st.st_mtime)) and p[2] == str(st.st_size):
                return dict(zip(("minSdk", "targetSdk", "package", "versionName",
                                 "abis", "dens", "resobf"), p[3:10]))
    return None


def _reqs_put(f, info):
    st = os.stat(f)
    rows = []
    if CACHE_REQS.is_file():
        rows = [l for l in CACHE_REQS.read_text(encoding="utf-8").splitlines()
                if l.strip() and l.split("|")[0] != str(f)]
    g = lambda k: (info.get(k) or "-")
    rows.append("|".join([str(f), str(int(st.st_mtime)), str(st.st_size), g("minSdk"),
                          g("targetSdk"), g("package"), g("versionName"), g("abis"),
                          g("dens"), info.get("resobf") or "0"]))
    atomic_write(CACHE_REQS, "\n".join(rows) + "\n")


@command("reqs", "APK requirements: min/target Android, CPU, density, verdict", "<app|file.apk>")
def cmd_reqs(argv):
    if not argv:
        die("Usage: reqs <app_name_or_path/file.apk>")
    p = Path(argv[0]).expanduser()
    f = ""
    if p.is_file():
        f = str(p.resolve())
    else:
        row = reg_find_any(argv[0])
        cand = PATCHED / ((row["app"] if row else argv[0]) + ".apk")
        if cand.is_file():
            f = str(cand)
    if not f:
        die("No APK found for '%s' (neither in patched/ nor as path)." % argv[0])
    info = _reqs_get(f)
    if info is None:
        try:
            info = axml_info(f)
        except Exception:
            info = {}
        if not info.get("package"):
            info = {"resobf": "2"}
        _reqs_put(f, info)
    nz = lambda v: "" if v in (None, "-", "") else v
    mn, tg = nz(info.get("minSdk")), nz(info.get("targetSdk"))
    abis, dens = nz(info.get("abis")), nz(info.get("dens"))
    resobf = info.get("resobf") or "0"
    print("=== REQUIREMENTS: %s ===" % os.path.basename(f))
    print("Package        : %s" % (nz(info.get("package")) or "n/a"))
    print("Version        : %s (%s)" % (nz(info.get("versionName")) or "n/a", human_size(f)))
    print("Minimum Android: %s" % ("%s = %s" % (mn, android_name(mn)) if mn else "n/a"))
    print("Target Android : %s" % ("%s = %s" % (tg, android_name(tg)) if tg else "n/a"))
    abi_ok = True
    if resobf == "2":
        print("CPU            : n/a (manifest not readable with parser)")
    elif not abis:
        print("CPU            : universal (no native libraries: runs on any architecture)")
    else:
        lst = [a for a in abis.split(",") if a]
        print("CPU            : %s" % ", ".join(abi_name(a) for a in lst))
        abi_ok = any(a in ("arm64-v8a", "armeabi-v7a") for a in lst)
    if dens:
        print("Density        : %s" % ", ".join(dens.split(",")))
    elif resobf == "1":
        print("Density        : n/a (build with renamed/obfuscated resources)")
    elif resobf == "2":
        print("Density        : n/a (manifest not readable with parser)")
    else:
        print("Density        : complete (resources not split by density)")
    dev_ok = True
    if mn:
        try:
            dev_ok = int(mn) <= DEV_SDK
        except ValueError:
            dev_ok = True
    if dev_ok and abi_ok:
        print("Verdict %s: INSTALLABLE" % DEV_LABEL)
    else:
        motivi = []
        if not dev_ok:
            motivi.append("requires %s" % android_name(mn))
        if not abi_ok:
            motivi.append("no compatible ARM libraries")
        print("Verdict %s: NOT installable (%s)" % (DEV_LABEL, "; ".join(motivi)))
    return 0


@command("send", "Open PairDrop and show APKs in folder", "[app1 app2 ...]")
def cmd_send(argv):
    os.chdir(ROOT)
    PATCHED.mkdir(parents=True, exist_ok=True)
    ok = False
    try:
        ok = run(["open", "-a", "PairDrop"], capture_output=True, timeout=20).returncode == 0
    except Exception:
        ok = False
    if not ok:
        sub, dom = "pairdrop", "net"
        open_url("https://%s.%s" % (sub, dom))
    if not argv:
        open_path(PATCHED)
        return 0
    targets = []
    for app in argv:
        row = reg_find_any(app)
        real = row["app"] if row else app
        t = PATCHED / (real + ".apk")
        if t.is_file():
            if str(t) not in targets:
                targets.append(str(t))
        else:
            print("Warning: patched/%s.apk not found." % real)
    if targets:
        for t in targets:
            open_path(t)
    else:
        open_path(PATCHED)
    return 0


@command("clean", "Without args cleans temp; with names deletes app and backup", "[app1 app2 ...]")
def cmd_clean(argv):
    os.chdir(ROOT)
    if not argv:
        for pat in (str(ROOT / "app-base.apk"), str(ROOT / "*.keystore"), str(ROOT / "*.tmp"),
                    str(MPPDIR / "*.tmp"), str(PATCHED / "*.apk.tmp"),
                    str(CACHE_MPP) + ".tmp", str(CACHE_REQS) + ".tmp", str(ETAG_CACHE) + ".tmp"):
            for f in glob.glob(pat):
                try:
                    os.remove(f)
                except OSError:
                    pass
        print("Temporary files cleaned.")
        return 0
    for app in argv:
        row = reg_find_any(app)
        real = row["app"] if row else app
        trovato = False
        tmp = PATCHED / (real + ".apk.tmp")
        if tmp.exists():
            tmp.unlink()
        for p in (PATCHED / (real + ".apk"), BACKUP / (real + ".apk")):
            if p.is_file():
                trash(p)
                trovato = True
        match_row = reg_find_any(real)
        if match_row:
            reg_remove(match_row["app"])
            trovato = True
        if trovato:
            print("Removed '%s' (APK, backup in Trash, and registry entry deleted)." % real)
        else:
            print("No file or registry entry found for '%s'." % app)
    return 0


@command("rollback", "Swap current APK with backup", "<app>")
def cmd_rollback(argv):
    if not argv:
        die("Usage: rollback <app_name>")
    os.chdir(ROOT)
    row = reg_find_any(argv[0])
    real = row["app"] if row else argv[0]
    bak, cur = BACKUP / (real + ".apk"), PATCHED / (real + ".apk")
    if not bak.is_file():
        die("No backup found for '%s' in %s." % (real, bak))
    if cur.is_file():
        swap = Path(str(cur) + ".swap")
        try:
            os.replace(str(cur), str(swap))
        except OSError:
            die("Error: cannot move current APK.")
        try:
            os.replace(str(bak), str(cur))
        except OSError:
            os.replace(str(swap), str(cur))
            die("Error during restore: original situation recovered.")
        try:
            os.replace(str(swap), str(bak))
        except OSError:
            print("Warning: restore successful, but old APK remained in %s." % swap)
    else:
        try:
            os.replace(str(bak), str(cur))
        except OSError:
            die("Error restoring backup for '%s'." % real)
    try:
        ver = axml_info(cur).get("versionName") or "unknown"
    except Exception:
        ver = "unknown"
    r = reg_find_any(real)
    if r:
        r["ver"] = ver
        r["mode"] = "rollback [%s]" % r["flags"] if r["flags"] else "rollback"
        reg_upsert(r)
    print("Restored backup for '%s' (v. %s), previous version in backup (flags kept)." % (real, ver))
    return 0


@command("download", "Open APKMirror on compatible version", "<app>")
def cmd_download(argv):
    if not argv:
        die("Usage: download <app_name_or_package>")
    os.chdir(ROOT)
    cache_update(quiet=True)
    app_query, rest = parse_app_and_args(argv)
    row = reg_find_any(app_query) or reg_find_any(argv[0])
    label, pkg, saved = (row["app"], row["pkg"], row["mpp"]) if row else (app_query or argv[0], "", "")
    if re.match(r"^[^ ]+\.[^ ]+\.[^ ]+$", label):
        parts = label.split(".")
        label = parts[-2] if parts[-1] in ("android", "app", "mobile", "music") else parts[-1]
    label = label.replace("-", " ")
    _, vers = cache_latest(pkg or app_query or argv[0], saved)
    latest = latest_version(vers)
    www, dom = "www", "apkmirror.com"
    base = "https://%s.%s" % (www, dom)
    if latest:
        clean = re.sub(r"-(release|beta|alpha|rc|googleplay|arm64.*)", "", latest, flags=re.I)
        q = urllib.parse.quote_plus("%s %s" % (label, clean))
        print("Opening APKMirror for: %s (v. %s -> searching %s)" % (label, latest, clean))
    else:
        q = urllib.parse.quote_plus(label)
        print("Opening APKMirror for: %s (no version constraint)" % label)
    open_url("%s/?post_type=app_release&searchtype=apk&s=%s" % (base, q))
    return 0


@command("check", "Update .mpp/CLI and check app status")
def cmd_check(argv):
    return cmd_update([]) or cmd_status([])


_VALUE_FLAGS = {"-d": "-d", "--disable": "-d", "-e": "-e", "--enable": "-e"}


def split_patch_args(args):
    entries, others, i = [], [], 0
    while i < len(args):
        a = args[i]
        base = a.split("=", 1)[0]
        if base in _VALUE_FLAGS:
            flag = _VALUE_FLAGS[base]
            if "=" in a:
                entries.append((flag, a.split("=", 1)[1])); i += 1
            elif i + 1 < len(args) and not args[i + 1].startswith("-"):
                entries.append((flag, args[i + 1])); i += 2
            else:
                entries.append((flag, None)); i += 1
        else:
            others.append(a); i += 1
    return entries, others


def merge_saved(entries, others, saved):
    if not saved:
        return entries, others
    try:
        words = shlex.split(saved)
    except ValueError:
        words = saved.split()
    se, so = split_patch_args(words)
    have = {v for _, v in entries if v}
    return (entries + [(f, v) for f, v in se if v and v not in have],
            others + [t for t in so if t not in others])


def _choose(items, prompt):
    for i, it in enumerate(items, 1):
        print("  %2d) %s" % (i, it))
    try:
        raw = input(prompt).strip()
    except EOFError:
        raw = ""
    if not raw:
        return []
    if re.match(r"^[0-9]+(?:\s*,\s*[0-9]+)*$", raw):
        out = []
        for tok in raw.split(","):
            n = int(tok.strip())
            if not 1 <= n <= len(items):
                print("Numero non valido: %d" % n)
                return []
            if items[n - 1] not in out:
                out.append(items[n - 1])
        return out
    hits = [x for x in items if raw.lower() in x.lower()]
    if not hits:
        print('Nessuna patch contiene "%s".' % raw)
        return []
    if len(hits) > 1:
        print('"%s" corrisponde a %d patch:' % (raw, len(hits)))
        for i, h in enumerate(hits, 1):
            print("  %2d) %s" % (i, h))
        if not ask("Le prendo tutte? [s/N]: ", default_yes=False):
            return []
    return hits


def resolve_entries(mpp, pkg, entries):
    if not entries:
        return []
    patches = mpp_patches(mpp, pkg)
    if not patches:
        print("Nessuna patch leggibile da %s." % os.path.basename(mpp))
        return None
    names = [p["name"] for p in patches]
    out = []
    for flag, val in entries:
        if val:
            hits = [n for n in names if n == val] or [n for n in names if val.lower() in n.lower()]
            if not hits:
                print('Nessuna patch corrispondente a "%s" in %s.' % (val, os.path.basename(mpp)))
                return None
            if len(hits) == 1:
                picked = hits
                print("Patch: %s -> %s" % (flag, picked[0]))
            else:
                print('"%s" corrisponde a %d patch:' % (val, len(hits)))
                picked = _choose(hits, "Numero [1-%d] o Invio per annullare: " % len(hits))
                if not picked:
                    return None
        else:
            want_on = (flag == "-d")
            pool = [p["name"] for p in patches if p["enabled"] == want_on]
            label = "ATTIVE" if want_on else "DISATTIVATE"
            if not pool:
                print("Nessuna patch %s per %s." % (label, pkg))
                return None
            print("=== Patch %s per %s in %s ===" % (label, pkg, os.path.basename(mpp)))
            picked = _choose(pool, "Numeri (es. 1,3), keyword, o Invio per annullare: ")
            if not picked:
                return None
        for n in picked:
            out += [flag, n]
    return out


def normalize_app_query(q):
    ql = (q or "").lower().strip()
    if ql in ("yt", "youtube"):
        return "youtube"
    if ql in ("ytmusic", "youtube music", "music"):
        return "youtube-music"
    if ql in ("photos", "google photos"):
        return "photos"
    if ql in ("insta", "ig", "instagram"):
        return "instagram"
    if ql in ("wa", "whatsapp"):
        return "whatsapp"
    if ql in ("tg", "telegram"):
        return "telegram"
    if ql in ("tw", "twitter", "x"):
        return "twitter"
    if ql in ("fb", "facebook"):
        return "facebook"
    return ql


def resolve_app_arg(app_arg):
    if not app_arg:
        return app_arg
    app_l = app_arg.lower().strip()
    row = reg_find_any(app_arg)
    if row:
        return row["app"]
    if app_l in APP_ALIASES:
        return APP_ALIASES[app_l][-1].title()
    return app_arg


def parse_app_and_args(argv):
    if not argv:
        return "", []
    if len(argv) >= 2:
        combined = f"{argv[0]} {argv[1]}".lower()
        if combined in APP_ALIASES:
            return resolve_app_arg(combined), argv[2:]
    return resolve_app_arg(argv[0]), argv[1:]


def find_input(app):
    files = [p for p in DOWNLOADS.iterdir() if p.is_file()] if DOWNLOADS.is_dir() else []
    app_l = app.lower().strip()
    norm = normalize_app_query(app_l)
    
    cands = []
    for p in files:
        name_l = p.name.lower()
        if not name_l.endswith(APK_EXT):
            continue
        stem = p.stem.lower()
        
        if app_l in ("yt", "youtube", "com.google.android.youtube"):
            if "music" in stem or "ytmusic" in stem or "studio" in stem:
                continue
        elif app_l in ("ytmusic", "youtube music", "music", "app.morphe.android.apps.youtube.music"):
            if "music" not in stem and "ytmusic" not in stem:
                continue
        elif app_l in ("photos", "google photos", "app.morphe.android.apps.photos"):
            if "photos" not in stem:
                continue

        if app_l in stem or norm in stem or any(alias in stem for alias in APP_ALIASES.get(app_l, [])):
            cands.append(p)
            
    if cands:
        return str(max(cands, key=lambda p: p.stat().st_mtime))
        
    cands = [p for p in files if app_l in p.name.lower() and p.name.lower().endswith(APK_EXT)]
    if cands:
        return str(max(cands, key=lambda p: p.stat().st_mtime))
        
    allc = [p for p in files if p.name.lower().endswith(APK_EXT)]
    if not allc:
        return ""
    ultimo = max(allc, key=lambda p: p.stat().st_mtime)
    if not ask("Nessun file con '%s'. Uso l'ultimo scaricato (%s)? [S/n]: " % (app, ultimo.name)):
        return None
    return str(ultimo)


@command("patch", "Extracts, patches, signs, backups and registers (atomic output)", "<app> [options]")
def cmd_patch(argv):
    if not argv or argv[0].startswith("-") or "/" in argv[0]:
        print("Usage: patch <app_name> [morphe_options]")
        print("Note: app name must be the first argument without '/' (e.g. patch youtube -f)")
        return 1
    os.chdir(ROOT)
    jar = mpp_jar()
    if not jar:
        die("Morphe JAR missing.")
    app = resolve_app_arg(argv[0])
    row = reg_find_any(app)
    if row:
        app = row["app"]
    cfg_flags, cfg_mpp = config_load_full(app)
    if cfg_flags and "--no-config" not in argv[1:]:
        argv = argv[:1] + shlex.split(cfg_flags) + argv[1:]
    entries, others = split_patch_args(argv[1:])
    dry = "--dry-run" in others
    others = [t for t in others if t != "--dry-run"]
    f = find_input(app)
    if f is None:
        return 0
    if not f:
        die("No APK/APKM/XAPK/APKS file in Downloads.")
    print(c_cyan("📦 Processing: ") + c_bold(os.path.basename(f)))
    pkg = ver = ""
    try:
        info = axml_info(f)
        pkg, ver = info.get("package", ""), info.get("versionName", "")
    except Exception:
        pass
    ver = ver or "unknown"
    print(c_cyan("🔍 Detected package: ") + f"{c_bold(pkg)} ({c_magenta('v.' + ver)})")
    if row and pkg and row["pkg"] and pkg != row["pkg"]:
        print(c_warn("⚠️ WARNING: selected file has package '%s', but '%s' in registry is '%s'." % (pkg, app, row["pkg"])))
        print(c_dim("   Could be a wrong APK (e.g. youtube vs youtube-music) or an official package change."))
        if not ask("Continue anyway? [y/N]: ", default_yes=False):
            return 1
    cache_update(quiet=True)
    cands = cache_lookup(pkg)
    if not cands and not CACHE_MPP.is_file():
        for m in sorted(glob.glob(str(MPPDIR / "*.mpp"))):
            n = len(mpp_patches(m, pkg))
            if n:
                cands.append((os.path.basename(m), n))
    if not cands:
        die("No patches found for %s" % pkg)
    if cfg_mpp:
        cands = sorted(cands, key=lambda x: 0 if x[0] == cfg_mpp else 1)
    if len(cands) == 1:
        mpp = str(MPPDIR / cands[0][0])
    else:
        print("Found multiple patch packages:")
        for i, (nm, cnt) in enumerate(cands, 1):
            marker = " [preferito da config]" if cfg_mpp and nm == cfg_mpp else ""
            print("  %d) %s (%d patches)%s" % (i, nm, cnt, marker))
        try:
            prompt_str = "Choose number [1-%d] (Enter = 1): " % len(cands)
            sc = get_single_key(prompt_str).strip()
            if not sc or sc == "\n":
                sc = "1"
        except (EOFError, KeyboardInterrupt):
            sc = "1"
        if not sc.isdigit() or not 1 <= int(sc) <= len(cands):
            die("Invalid choice, aborting.")
        mpp = str(MPPDIR / cands[int(sc) - 1][0])
    mpp_name = os.path.basename(mpp)
    print(c_cyan("🧩 Using patch module: ") + c_bold(mpp_name))
    resolved = resolve_entries(mpp, pkg, entries)
    if resolved is None:
        print(c_err("❌ Patch selection failed: aborting BEFORE patching (APK and backup intact)."))
        return 1
    out = PATCHED / (app + ".apk")
    tmp = str(out) + ".tmp"
    args = ["java", "-jar", jar, "patch", "--patches", mpp, "--keystore", str(KEYSTORE)]
    args += others + resolved + ["--out", tmp, "app-base.apk"]
    if dry:
        print("DRY-RUN, command that would be executed:")
        print("  " + " ".join(shlex.quote(a) for a in args))
        return 0
    base = ROOT / "app-base.apk"
    if base.exists():
        base.unlink()
    if f.lower().endswith(".apk"):
        shutil.copyfile(f, str(base))
    else:
        try:
            with zipfile.ZipFile(f) as z:
                apk_names = [n for n in z.namelist() if n.lower().endswith(".apk")]
                if not apk_names:
                    die("No APK found in bundle (.apkm/.xapk/.apks).")
                base_cand = next((c for c in apk_names if os.path.basename(c).lower() == "base.apk"), None)
                if not base_cand:
                    base_cand = sorted(apk_names)[0]
                with z.open(base_cand) as src, open(str(base), "wb") as dst:
                    shutil.copyfileobj(src, dst)
                split_cands = [c for c in apk_names if c != base_cand]
                if split_cands:
                    print(c_cyan("🔄 Merging splits into universal APK: ") + ", ".join(os.path.basename(s) for s in split_cands))
                    with zipfile.ZipFile(base, 'a', zipfile.ZIP_DEFLATED) as dest_z:
                        for sc_name in split_cands:
                            with z.open(sc_name) as sc_file:
                                temp_split = ROOT / "temp_split.apk"
                                temp_split.write_bytes(sc_file.read())
                                try:
                                    with zipfile.ZipFile(temp_split, 'r') as split_z:
                                        for item in split_z.namelist():
                                            if not item.startswith("META-INF/") and item != "AndroidManifest.xml":
                                                try:
                                                    dest_z.getinfo(item)
                                                except KeyError:
                                                    dest_z.writestr(item, split_z.read(item))
                                                    print(c_dim(f"   + Merged split file: {item}"))
                                finally:
                                    if temp_split.exists():
                                        temp_split.unlink()
        except Exception as e:
            if base.exists():
                base.unlink()
            die("Error extracting and merging bundle APKs: %s" % e)
    if not base.is_file() or base.stat().st_size == 0:
        die("Error: app-base.apk invalid or empty.")
    BACKUP.mkdir(parents=True, exist_ok=True)
    had_prev = False
    if out.is_file():
        shutil.copyfile(str(out), str(BACKUP / (app + ".apk")))
        had_prev = True
        print(c_warn("💾 Previous backup saved to patched/backup/%s.apk" % app))
    rf = ROOT / ".patch_result.json"
    if rf.exists():
        rf.unlink()
    cmd = args[:-1] + ["--result-file", str(rf), args[-1]]
    log = []
    try:
        proc = subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, bufsize=1)
        for line in proc.stdout:
            sys.stdout.write(line)
            log.append(line)
        proc.wait()
        rc = proc.returncode
    except KeyboardInterrupt:
        for p in (tmp, str(base)):
            if os.path.exists(p):
                os.remove(p)
        print(c_warn("\n⚠️ Interrupted: previous APK intact."))
        return 130
    zero = "Applying 0 patches" in "".join(log)
    applied = []
    try:
        rep = json.loads(rf.read_text(encoding="utf-8"))
        applied = rep.get("appliedPatches") or rep.get("applied_patches") or []
    except Exception:
        pass
    if rc == 0 and os.path.isfile(tmp) and os.path.getsize(tmp) > 0 and not zero:
        os.replace(tmp, str(out))
        trash(f)
        print(c_dim("🗑️ Original moved to Trash: %s" % os.path.basename(f)))
        all_args = others + resolved
        raw = " ".join(shlex.quote(a) for a in all_args)
        history_add(app, ver, mpp_name, raw)
        if base.exists():
            base.unlink()
        mode = "forced (-f)" if ("-f" in others or "--force" in others) else "stable"
        if raw:
            mode = "%s [%s]" % (mode, raw)
        reg_upsert(RegistryRow(app=app, pkg=pkg, ver=ver, mpp=mpp_name, mode=mode, flags=raw))
        generate_patch_report(app, pkg, ver, mpp_name, mode, applied, True, out)
        print(c_ok("✅ Registry updated: ") + f"{c_bold(app)} -> {c_magenta(ver)} ({mpp_name}, {mode})")
        if applied:
            print(c_ok(f"✨ Applied patches ({len(applied)}): ") + c_dim(", ".join(str(a) for a in applied)))
        return 0
    for p in (tmp, str(base)):
        if os.path.exists(p):
            os.remove(p)
    if zero:
        print(c_warn("⚠️ WARNING: Morphe applied 0 patches (version v.%s not compatible without -f)." % ver))
        print(c_cyan("   Original file kept in Downloads. Retry with: ") + c_bold("patch %s -f" % app))
    else:
        print(c_err("❌ Error patching '%s'. Original file kept in Downloads." % app))
    if had_prev:
        print(c_warn("   Previous APK remained intact in patched/%s.apk (.tmp atomic output)." % app))
    return 1


def generate_patch_report(app, pkg, ver, mpp_name, mode, applied_patches, success, apk_path):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_data = {
        "app": app,
        "package": pkg,
        "version": ver,
        "mpp": mpp_name,
        "mode": mode,
        "applied_patches": applied_patches,
        "success": success,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "apk_path": str(apk_path) if apk_path else ""
    }
    json_path = REPORTS_DIR / f"report_{app}.json"
    md_path = REPORTS_DIR / f"report_{app}.md"
    atomic_write(json_path, json.dumps(report_data, indent=2, ensure_ascii=False))
    
    md_content = f"""# Morphe Patcher Report: {app}

- **Package**: `{pkg}`
- **Version**: `{ver}`
- **MPP Module**: `{mpp_name}`
- **Mode/Flags**: `{mode}`
- **Success**: `{'✅ Yes' if success else '❌ No'}`
- **Timestamp**: `{report_data['timestamp']}`

## Applied Patches ({len(applied_patches)})
"""
    for p in applied_patches:
        md_content += f"- {p}\n"
    atomic_write(md_path, md_content)


@command("mpp-health", "Perform health check and verify integrity of .mpp modules and GitHub repos")
def cmd_mpp_health(argv):
    print("=== MORPHE MPP HEALTH CHECK & REPO SYNC ===")
    src = sources_read()
    ok_count = 0
    fail_count = 0
    for repo in REPOS:
        print(f"Checking repo: {repo}...")
        url = gh_asset_url(repo, ".mpp")
        if url:
            print(f"  [OK] GitHub API reachable -> Asset: {os.path.basename(url)}")
            ok_count += 1
        else:
            print(f"  [WARN] Could not find release or .mpp asset for {repo}")
            fail_count += 1
    
    print("\nChecking local .mpp files in %s:" % MPPDIR)
    if MPPDIR.is_dir():
        mpp_files = list(MPPDIR.glob("*.mpp"))
        print(f"Found {len(mpp_files)} local .mpp files:")
        for mf in mpp_files:
            size_kb = mf.stat().st_size // 1024
            try:
                with zipfile.ZipFile(mf) as z:
                    valid = bool(z.namelist())
            except Exception:
                valid = False
            status = "✅ Valid (Zip)" if valid else "❌ Corrupted/Invalid"
            print(f"  - {mf.name} ({size_kb} KB) -> {status}")
    else:
        print("MPP directory does not exist.")
    print(f"\nHealth Check completed. Repo OK: {ok_count}, Failed/Warning: {fail_count}")
    return 0 if fail_count == 0 else 1


@command("verify", "Verify signature and integrity of a patched APK", "<app>")
def cmd_verify(argv):
    if not argv:
        print("Usage: verify <app>")
        return 1
    app = argv[0]
    out = PATCHED / (app + ".apk")
    if not out.is_file():
        print(f"Patched APK not found for '{app}' in {out}")
        return 1
    print(f"Verifying APK: {out}")
    res = 1
    try:
        with zipfile.ZipFile(out) as z:
            bad = z.testzip()
            if bad:
                print(f"❌ ZIP integrity error: corrupted file {bad}")
                return 1
        print("✅ ZIP archive integrity: OK")
        
        has_v1 = False
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            has_v1 = any(n.startswith("META-INF/") and n.endswith((".SF", ".RSA", ".DSA")) for n in names)
        print(f"JAR Signature (v1): {'✅ Present' if has_v1 else '❌ Missing'}")
        
        apksigner = shutil.which("apksigner")
        if apksigner:
            proc = subprocess.run([apksigner, "verify", "--verbose", str(out)], capture_output=True, text=True)
            print(proc.stdout)
            if proc.returncode == 0:
                print("✅ apksigner verify: SUCCESS")
                res = 0
            else:
                print(f"❌ apksigner verify failed:\n{proc.stderr}")
                res = 1
        else:
            print("Note: 'apksigner' not found in PATH, JAR verification complete.")
            res = 0
    except Exception as e:
        print(f"Error during verification: {e}")
        res = 1
    return res


@command("interactive", "")
def cmd_interactive(argv):
    print(c_bold(tr("interactive_title")))
    while True:
        print("\n" + tr("interactive_choose"))
        print("  1) " + tr("interactive_opt_patch"))
        print("  2) " + tr("interactive_opt_status"))
        print("  3) " + tr("interactive_opt_health"))
        print("  4) " + tr("interactive_opt_verify"))
        print("  5) " + tr("interactive_opt_update"))
        print("  6) " + tr("interactive_opt_history"))
        print("  0) " + tr("interactive_opt_exit"))
        try:
            choice = get_single_key(tr("interactive_prompt")).strip()
            if choice == "\n":
                choice = ""
        except (EOFError, KeyboardInterrupt):
            print("\n" + tr("interactive_exit_msg"))
            return 0
        
        if choice == "0":
            print(tr("interactive_exit_msg"))
            return 0
        elif choice == "1":
            app = input(tr("interactive_app_prompt")).strip()
            if app:
                cmd_patch([app])
        elif choice == "2":
            cmd_status([])
        elif choice == "3":
            cmd_mpp_health([])
        elif choice == "4":
            app = input(tr("interactive_verify_prompt")).strip()
            if app:
                cmd_verify([app])
        elif choice == "5":
            cmd_update([])
        elif choice == "6":
            app = input(tr("interactive_history_prompt")).strip()
            if app:
                cmd_history([app])
        else:
            print(tr("interactive_invalid"))




@command("check-updates", "Check for Morphe Patcher updates on GitHub")
def cmd_check_updates(argv):
    print(c_bold(tr("check_updates_title")))
    print(tr("check_updates_current") % VERSION if "%s" in tr("check_updates_current") else f"Current version: {VERSION}")
    url = "https://api.github.com/repos/zenox1312/morphe-patcher-cli/releases/latest"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MorphePatcher"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            latest_tag = data.get("tag_name", "").strip()
            html_url = data.get("html_url", "https://github.com/zenox1312/morphe-patcher-cli/releases")
            print(tr("check_updates_latest") % latest_tag if "%s" in tr("check_updates_latest") else f"Latest release on GitHub: {latest_tag}")
            print(tr("check_updates_url") % html_url if "%s" in tr("check_updates_url") else f"Release URL: {html_url}")
            if latest_tag and latest_tag.lstrip("v") != VERSION.lstrip("v"):
                print(c_warn(tr("check_updates_new") % (latest_tag, VERSION) if "%s" in tr("check_updates_new") else f"🚀 New version available: {latest_tag}! (Current: {VERSION})"))
            else:
                print(c_ok(tr("check_updates_latest_ok")))
    except Exception as e:
        print(c_err(tr("check_updates_err") % e if "%s" in tr("check_updates_err") else f"❌ Failed to check updates: {e}"))
        return 1
    return 0


@command("output-dir", "View or set custom output directory for patched APKs", "[path|reset]")
def cmd_output_dir(argv):
    if argv:
        arg = argv[0]
        set_output_dir(arg)
        out = get_output_dir()
        print(c_ok(tr("output_dir_updated") % out if "%s" in tr("output_dir_updated") else f"✅ Output directory updated to: {out}"))
        return 0
    else:
        curr = get_output_dir()
        print(c_bold(tr("output_dir_title")))
        print(tr("output_dir_current") % curr if "%s" in tr("output_dir_current") else f"Current output directory: {curr}")
        print(tr("output_dir_usage"))
        return 0


def cmd_help(argv):
    print(c(f"=== MORPHE SUITE QUICK HELP (v{VERSION}) ===", "96"))
    categories = [
        ("🚀 PATCHING & CORE OPERATIONS", ["patch", "interactive", "verify", "reqs"]),
        ("📱 STATUS & DISCOVERY", ["status", "history", "list", "search", "mpp-health"]),
        ("🔄 UPDATES & MAINTENANCE", ["update", "check", "clean", "download", "rollback"]),
        ("⚙️ CONFIGURATION & UTILITIES", ["config", "settings", "output-dir", "send", "check-updates", "help"])
    ]
    for cat_title, cmds in categories:
        print(c(f"\n{cat_title}:", "1;36"))
        for k in cmds:
            if k in ORDER or k == "help":
                left = (k + " " + USAGE.get(k, "")).rstrip()
                desc = tr("desc_" + k.replace("-", "_"))
                print(f"  {c(f'{left:<24}', '36')} -> {desc}")
    print("")
    print(c('  💡 Tips:', '93'))
    print('     -d/-e: partial name match (e.g. -d "skip lesson"); without value: interactive choice')
    print('     patch <app> --dry-run   -> shows Morphe command without executing anything')
    return 0


def cmd_install_wrappers(argv):
    dest = HOME / ".morphe_suite.zsh"
    if dest.is_file():
        bak = HOME / ".morphe_suite.zsh.pre-python.bak"
        shutil.copy2(str(dest), str(bak))
        print("Zsh monolith backup: %s" % bak)
    
    py_path = Path(__file__).resolve()
    lines = [
        "# MORPHE PATCHER SUITE %s — interactive shell wrapper" % VERSION,
        '_MORPHE_PY="%s"' % py_path,
        'morphe() { python3 "$_MORPHE_PY" "$@"; }'
    ]
    atomic_write(dest, "\n".join(lines) + "\n")
    print("Wrappers written to %s (pointing to %s)" % (dest, py_path))

    source_line = '[[ -f ~/.morphe_suite.zsh ]] && source ~/.morphe_suite.zsh'
    rc_files = [HOME / ".zshrc", HOME / ".bashrc", HOME / ".profile"]
    for rc in rc_files:
        if rc == HOME / ".profile" and not rc.is_file():
            continue
        try:
            if rc.is_file():
                content = rc.read_text(encoding="utf-8", errors="ignore")
                if ".morphe_suite.zsh" not in content:
                    with open(rc, "a", encoding="utf-8") as f:
                        f.write("\n# Morphe Patcher Suite\n" + source_line + "\n")
                    print("Added source to %s" % rc)
                else:
                    print("%s already referenced in %s" % (dest.name, rc))
            else:
                atomic_write(rc, "# Morphe Patcher Suite\n" + source_line + "\n")
                print("Created %s with source to %s" % (rc, dest))
        except Exception as e:
            print("Unable to update %s: %s" % (rc, e))

    print("Reload the terminal or run: source ~/.zshrc (or source ~/.bashrc)")
    return 0


def interactive_shell():
    try:
        import readline
    except ImportError:
        pass
    
    print(c_bold(tr("welcome", VERSION)))
    print(c(tr("type_help"), "36"))
    
    while True:
        try:
            line = input(c_bold("morphe> ")).strip()
        except (EOFError, KeyboardInterrupt):
            print("\n" + tr("goodbye"))
            return 0
        
        if not line:
            continue
        
        try:
            parts = shlex.split(line)
        except ValueError as e:
            print(c_err(tr("syntax_error", e)))
            continue
        
        cmd_name = parts[0].lower()
        args = parts[1:]
        
        if cmd_name in ("exit", "quit", "q"):
            print(tr("goodbye"))
            return 0
        elif cmd_name in ("help", "-h", "--help"):
            cmd_help([])
            continue
        elif cmd_name in ("clear", "cls"):
            os.system("clear" if os.name != "nt" else "cls")
            continue
        
        actual_cmd = None
        if cmd_name in COMMANDS:
            actual_cmd = cmd_name
        
        if actual_cmd:
            t0 = time.time()
            try:
                rc = COMMANDS[actual_cmd][0](args) or 0
            except KeyboardInterrupt:
                print("\n" + tr("interrupted"))
                rc = 130
            except PatcherError as pe:
                if str(pe):
                    print(c_err(str(pe)))
                logger.error("Patcher Error: %s", pe)
                rc = 1
            dt = time.time() - t0
            if actual_cmd in ("update", "patch", "check", "batch") and "--dry-run" not in args:
                if rc == 0:
                    msg = "%s completed in %.0fs" % (actual_cmd, dt)
                    notify("Morphe ✅", msg)
                else:
                    msg = "%s failed (exit %d) in %.0fs" % (actual_cmd, rc, dt)
                    notify("Morphe ❌", msg)
        else:
            print(c_err(tr("unknown_cmd", cmd_name)))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        return interactive_shell()
    if argv[0] == "install-wrappers":
        return cmd_install_wrappers(argv[1:])
    if argv[0] in ("--version", "-V"):
        print("Morphe Patcher Suite %s" % VERSION)
        return 0
    if argv[0] in ("-h", "--help", "help"):
        print("Use 'morphe' (without arguments) to start the interactive shell.")
        return 0
    
    print(c_err("Commands can only be executed inside the 'morphe' interactive shell."))
    print("Simply type 'morphe' to start the shell.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
