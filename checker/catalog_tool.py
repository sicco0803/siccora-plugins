"""Plugin-Katalog pflegen und signieren.

  python catalog_tool.py keygen                                  Katalog-Schluessel erzeugen (einmalig)
  python catalog_tool.py add <datei.scplugin> <download-url> [quelle.json] [einreicher]
                                                                 Plugin pruefen und in die Liste eintragen
  python catalog_tool.py review <id> [quelle.json]               "von Siccora geprueft" (Mikes Schluessel)
  python catalog_tool.py remove <id> [quelle.json]               Plugin aus der Liste nehmen
  python catalog_tool.py sign [quelle.json] [catalog.json]       signierte Liste fuer den Launcher schreiben
  python catalog_tool.py upload-secret <owner/repo>              Katalog-Schluessel als GitHub-Secret hinterlegen
                                                                 (Umgebung "catalog"; der Schluessel wird nie angezeigt)

quelle.json (Standard: catalog-src.json) ist die unsignierte Arbeitsliste. Veroeffentlicht wird nur
catalog.json. Der Katalog-Schluessel liegt mit Windows-DPAPI verschluesselt in
%USERPROFILE%\\.siccora\\catalog-signing-key.bin oder kommt (auf dem Pruef-Server) aus der
Umgebungsvariable SICCORA_CATALOG_KEY (64 Hex-Zeichen). Fuer "review" wird der Schluessel fuer
offizielle Plugins gebraucht (plugin_sign.py) - der bleibt immer offline auf Mikes PC.
"""
import base64
import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = HERE if os.path.isdir(os.path.join(HERE, "backend")) else os.path.join(HERE, "..", "app")
sys.path.insert(0, APP)
from backend import ed25519, plugin_catalog, plugins  # noqa: E402

KEY = os.path.join(os.path.expanduser("~"), ".siccora", "catalog-signing-key.bin")
REVIEW_KEY = os.path.join(os.path.expanduser("~"), ".siccora", "plugin-signing-key.bin")
KEYS_PY = os.path.join(APP, "backend", "plugin_keys.py")
SRC = "catalog-src.json"


def _seed():
    env = os.environ.get("SICCORA_CATALOG_KEY", "").strip()
    if env:
        return bytes.fromhex(env)
    if not os.path.isfile(KEY):
        sys.exit("Kein Katalog-Schluessel gefunden. Zuerst: python catalog_tool.py keygen")
    with open(KEY, "rb") as f:
        return plugins._dpapi(f.read(), False)


def _kid(pub):
    return hashlib.sha256(pub).hexdigest()[:16]


def keygen():
    if os.path.exists(KEY):
        sys.exit(f"Es gibt schon einen Katalog-Schluessel: {KEY}\nNicht ueberschrieben.")
    seed = secrets.token_bytes(32)
    pub = ed25519.public_key(seed)
    os.makedirs(os.path.dirname(KEY), exist_ok=True)
    with open(KEY, "wb") as f:
        f.write(plugins._dpapi(seed, True))
    s = open(KEYS_PY, encoding="utf-8", newline="").read()
    marker = "CATALOG_KEYS = {"
    s = s.replace(marker, f'{marker}\n    "{_kid(pub)}": "{pub.hex()}",  # Katalog', 1)
    open(KEYS_PY, "w", encoding="utf-8", newline="").write(s)
    print(f"Katalog-Schluessel erzeugt. Kennung: {_kid(pub)}\nOeffentlicher Schluessel in plugin_keys.py eingetragen.")


def _load(src):
    if not os.path.isfile(src):
        return {"v": 1, "plugins": []}
    with open(src, encoding="utf-8") as f:
        return json.load(f)


def _save(src, data):
    data["plugins"].sort(key=lambda e: e["id"])
    with open(src, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def add(package, url, src=SRC, submitter=""):
    """Paket genau so pruefen wie der Launcher und den Eintrag schreiben (eine alte Version wird ersetzt)."""
    if not plugin_catalog._download_ok(url):
        sys.exit("Fehler: Download-Adresse muss https und auf GitHub sein.")
    size = os.path.getsize(package)
    with open(package, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    tmp = tempfile.mkdtemp(prefix="sc-catalog-")
    try:
        plugins._extract(package, tmp)
        m = plugins._check_folder(tmp, None)
    except plugins.PluginError as e:
        sys.exit(f"Abgelehnt: {e}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    entry = {k: m[k] for k in ("id", "name", "version", "author", "description", "homepage", "minLauncher",
                               "permissions") if m[k] not in ("", None)}
    entry.update({"url": url, "size": size, "sha256": digest, "review": "auto", "updated": int(time.time())})
    data = _load(src)
    old = next((e for e in data["plugins"] if e["id"] == m["id"]), None)
    entry["submitter"] = submitter or (old or {}).get("submitter", "")
    data["plugins"] = [e for e in data["plugins"] if e["id"] != m["id"]] + [entry]
    _save(src, data)
    for w in m["warnings"]:
        print("Warnung:", w)
    print(f"Eingetragen: {m['id']} {m['version']} (automatisch geprueft)")


def review(pid, src=SRC):
    if not os.path.isfile(REVIEW_KEY):
        sys.exit("Der Schluessel fuer 'von Siccora geprueft' liegt nicht auf diesem PC.")
    with open(REVIEW_KEY, "rb") as f:
        seed = plugins._dpapi(f.read(), False)
    data = _load(src)
    e = next((x for x in data["plugins"] if x["id"] == pid), None)
    if not e:
        sys.exit(f"{pid} steht nicht in der Liste.")
    sig = ed25519.sign(seed, plugin_catalog.review_message(e["id"], e["version"], e["sha256"]))
    e.update({"review": "siccora", "reviewSig": base64.b64encode(sig).decode()})
    _save(src, data)
    print(f"{pid} {e['version']}: von Siccora geprueft")


def remove(pid, src=SRC):
    data = _load(src)
    data["plugins"] = [e for e in data["plugins"] if e["id"] != pid]
    _save(src, data)
    print(f"{pid} entfernt")


def sign(src=SRC, out="catalog.json", seed=None):
    data = _load(src)
    # nur signieren, was der Launcher auch annimmt (schuetzt vor Tippfehlern beim Bearbeiten von Hand)
    bad = [e.get("id", "?") for e in data["plugins"] if not plugin_catalog._clean_entry(e, None)]
    if bad:
        sys.exit("Fehler: ungueltige Eintraege, nichts signiert: " + ", ".join(map(str, bad)))
    seed = seed or _seed()
    payload = json.dumps({"v": 1, "generated": int(time.time()), "plugins": data["plugins"]},
                         ensure_ascii=False, separators=(",", ":"))
    pub = ed25519.public_key(seed)
    sig = ed25519.sign(seed, plugin_catalog.catalog_message(payload.encode("utf-8")))
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"v": 1, "key": _kid(pub), "sig": base64.b64encode(sig).decode(), "payload": payload}, f)
    print(f"Signierte Liste geschrieben: {out} ({len(data['plugins'])} Plugins)")


def upload_secret(repo):
    """Schluessel direkt an 'gh secret set' geben - er erscheint nie auf dem Bildschirm oder in einer Datei."""
    import subprocess
    seed = _seed()
    r = subprocess.run(["gh", "secret", "set", "SICCORA_CATALOG_KEY", "--env", "catalog", "--repo", repo],
                       input=seed.hex(), text=True)
    sys.exit(r.returncode)


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else ""
    if cmd == "keygen":
        keygen()
    elif cmd == "add" and len(a) >= 3:
        add(a[1], a[2], *a[3:5])
    elif cmd == "upload-secret" and len(a) >= 2:
        upload_secret(a[1])
    elif cmd == "review" and len(a) >= 2:
        review(a[1], *a[2:3])
    elif cmd == "remove" and len(a) >= 2:
        remove(a[1], *a[2:3])
    elif cmd == "sign":
        sign(*a[1:3])
    else:
        print(__doc__)
