"""Plugin-Katalog pflegen und signieren.

  python catalog_tool.py keygen                                  Katalog-Schluessel erzeugen (einmalig)
  python catalog_tool.py add <datei.scplugin> <download-url> [quelle.json] [einreicher]
                                                                 Plugin pruefen und in die Liste eintragen
  python catalog_tool.py official <datei.scplugin> <download-url> [quelle.json]
                                                                 eigenes, signiertes Plugin eintragen (Mikes Schluessel)
  python catalog_tool.py review <id> [quelle.json]               "von Siccora geprueft" (Mikes Schluessel)
  python catalog_tool.py remove <id> [quelle.json]               Plugin aus der Liste nehmen
  python catalog_tool.py add-design <datei.scdesign> <url> <bild.jpg> <bild-url> [quelle.json] [einreicher]
                                                                 Design pruefen und in die Liste eintragen
  python catalog_tool.py official-design <datei.scdesign> <url> <bild.jpg> <bild-url> [quelle.json]
                                                                 eigenes Design eintragen (Mikes Schluessel)
  python catalog_tool.py review-design <id> [quelle.json]        "von Siccora geprueft" (Mikes Schluessel)
  python catalog_tool.py remove-design <id> [quelle.json]        Design aus der Liste nehmen
  python catalog_tool.py sign [quelle.json] [catalog.json]       signierte Liste fuer den Launcher schreiben
  python catalog_tool.py upload-secret <owner/repo>              Katalog-Schluessel als GitHub-Secret hinterlegen
                                                                 (Umgebung "catalog"; der Schluessel wird nie angezeigt)
  python catalog_tool.py revoke [kennung]                        NOTFALL: gestohlenen Katalog-Schluessel sperren. Schaltet
                                                                 den Katalog bei allen Nutzern ab - endgueltig fuer diesen
                                                                 Schluessel (Mikes Offline-Schluessel, nur auf Mikes PC)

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
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = HERE if os.path.isdir(os.path.join(HERE, "backend")) else os.path.join(HERE, "..", "app")
sys.path.insert(0, APP)
from backend import design_catalog, ed25519, plugin_catalog, plugins, themes  # noqa: E402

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


def _review_seed():
    """Offline-Schluessel (fragt nach dem Passwort). Erst hier laden: auf dem Pruef-Server gibt es signing_key nicht."""
    sys.path.insert(0, HERE)
    import signing_key
    return signing_key.load(REVIEW_KEY)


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
        return {"v": 1, "plugins": [], "designs": []}
    with open(src, encoding="utf-8") as f:
        return json.load(f)


def _save(src, data):
    for kind in ("plugins", "designs"):
        data.setdefault(kind, []).sort(key=lambda e: e["id"])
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
                               "permissions", "i18n") if m[k] not in ("", None, {})}
    entry.update({"url": url, "size": size, "sha256": digest, "review": "auto", "updated": int(time.time())})
    data = _load(src)
    old = next((e for e in data["plugins"] if e["id"] == m["id"]), None)
    entry["submitter"] = submitter or (old or {}).get("submitter", "")
    data["plugins"] = [e for e in data["plugins"] if e["id"] != m["id"]] + [entry]
    _save(src, data)
    for w in m["warnings"]:
        print("Warnung:", w)
    print(f"Eingetragen: {m['id']} {m['version']} (automatisch geprueft)")
    return m


def official(package, url, src=SRC):
    """Plugin von Siccora Studio: das Paket muss selbst signiert sein, der Eintrag wird es auch."""
    m = add(package, url, src, "sicco0803")  # die ID gehoert damit uns - niemand sonst kann sie einreichen
    if m["tier"] != "official":
        remove(m["id"], src)
        sys.exit("Fehler: Das Paket ist nicht offiziell signiert (build_official.py).")
    review(m["id"], src, "official")


def _file_entry(path, url):
    if not plugin_catalog._download_ok(url):
        sys.exit("Fehler: Download-Adresse muss https und auf GitHub sein.")
    with open(path, "rb") as f:
        raw = f.read()
    return {"url": url, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def add_design(path, url, image, image_url, src=SRC, submitter=""):
    """Design genau so pruefen wie der Launcher und den Eintrag schreiben (eine alte Version wird ersetzt)."""
    text, err = themes._read(path)
    if err:
        sys.exit(f"Abgelehnt: {err}")
    try:
        d = themes.details(text)
    except ValueError as e:
        sys.exit(f"Abgelehnt: Feld {e} im Infoblock fehlt oder ist ungueltig.")
    err = themes.check(text, d["id"])
    if err or d["id"] in {t["id"] for t in themes.available() if not t["user"]}:
        sys.exit(f"Abgelehnt: {err or 'Name eines mitgelieferten Designs'}")
    with open(image, "rb") as f:
        head = f.read(3)
    if head != b"\xff\xd8\xff":
        sys.exit("Abgelehnt: Das Vorschaubild ist kein JPEG.")
    entry = {k: v for k, v in design_catalog.entry_fields(d).items() if v not in ("", {}, False)}
    entry.update({**_file_entry(path, url), "preview": _file_entry(image, image_url), "review": "auto", "updated": int(time.time())})
    if not design_catalog.clean_entry(entry):
        sys.exit("Abgelehnt: Der Launcher wuerde diesen Eintrag nicht annehmen (Bild zu gross?).")
    data = _load(src)
    old = next((e for e in data.get("designs", []) if e["id"] == d["id"]), None)
    entry["submitter"] = submitter or (old or {}).get("submitter", "")
    data["designs"] = [e for e in data.get("designs", []) if e["id"] != d["id"]] + [entry]
    _save(src, data)
    print(f"Eingetragen: Design {d['id']} {d['version']} (automatisch geprueft)")
    return d


def official_design(path, url, image, image_url, src=SRC):
    d = add_design(path, url, image, image_url, src, "sicco0803")  # die ID gehoert damit uns
    review(d["id"], src, "official", "designs")


def review(pid, src=SRC, level="siccora", kind="plugins"):
    if not os.path.isfile(REVIEW_KEY):
        sys.exit("Der Schluessel fuer 'von Siccora geprueft' liegt nicht auf diesem PC.")
    seed = _review_seed()
    data = _load(src)
    e = next((x for x in data.get(kind, []) if x["id"] == pid), None)
    if not e:
        sys.exit(f"{pid} steht nicht in der Liste.")
    message = design_catalog.review_message if kind == "designs" else plugin_catalog.review_message
    sig = ed25519.sign(seed, message(e["id"], e["version"], e["sha256"], level))
    e.update({"review": level, "reviewSig": base64.b64encode(sig).decode()})
    _save(src, data)
    print(f"{pid} {e['version']}: " + ("offiziell" if level == "official" else "von Siccora geprueft"))


def remove(pid, src=SRC, kind="plugins"):
    data = _load(src)
    data[kind] = [e for e in data.get(kind, []) if e["id"] != pid]
    _save(src, data)
    print(f"{pid} entfernt")


def sign(src=SRC, out="catalog.json", seed=None):
    data = _load(src)
    # nur signieren, was der Launcher auch annimmt (schuetzt vor Tippfehlern beim Bearbeiten von Hand)
    bad = [e.get("id", "?") for e in data["plugins"] if not plugin_catalog._clean_entry(e, None)]
    bad += ["Design " + str(e.get("id", "?")) for e in data.get("designs", []) if not design_catalog.clean_entry(e)]
    if bad:
        sys.exit("Fehler: ungueltige Eintraege, nichts signiert: " + ", ".join(map(str, bad)))
    seed = seed or _seed()
    payload = json.dumps({"v": 1, "generated": int(time.time()), "plugins": data["plugins"], "designs": data.get("designs", [])},
                         ensure_ascii=False, separators=(",", ":"))
    pub = ed25519.public_key(seed)
    sig = ed25519.sign(seed, plugin_catalog.catalog_message(payload.encode("utf-8")))
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"v": 1, "key": _kid(pub), "sig": base64.b64encode(sig).decode(), "payload": payload}, f)
    print(f"Signierte Liste geschrieben: {out} ({len(data['plugins'])} Plugins, {len(data.get('designs', []))} Designs)")


REVOKED_FILE = os.path.join(HERE, "..", "catalog-revoked.json")  # im Launcher-Quellordner: ueberlebt jedes Release


def revoke(kid=None, target=None, publish=True):
    """Katalog-Schluessel mit dem Offline-Schluessel sperren und ins oeffentliche Launcher-Repo stellen."""
    from backend import plugin_keys
    if not kid and len(plugin_keys.CATALOG_KEYS) == 1:
        kid = next(iter(plugin_keys.CATALOG_KEYS))
    if kid not in plugin_keys.CATALOG_KEYS:
        sys.exit("Welcher Schluessel? Bekannt: " + ", ".join(plugin_keys.CATALOG_KEYS))
    if not os.path.isfile(REVIEW_KEY):
        sys.exit("Der Offline-Schluessel liegt nicht auf diesem PC. Zuerst: python plugin_sign.py restore <sicherung>")
    target = target or REVOKED_FILE
    print(f"NOTFALL: Katalog-Schluessel {kid} wird ENDGUELTIG gesperrt. Der Plugin-Katalog ist danach bei allen\n"
          "Nutzern aus, bis ein Launcher-Update mit neuem Schluessel erscheint. Das laesst sich nicht rueckgaengig machen.")
    if input("Zum Bestaetigen SPERREN eintippen: ").strip() != "SPERREN":
        sys.exit("Abgebrochen, nichts geaendert.")
    old = set()
    if os.path.isfile(target):
        with open(target, encoding="utf-8") as f:
            old = plugin_catalog.parse_revoked(json.load(f))
        if old is None:
            sys.exit(f"Die vorhandene Sperre ist ungueltig, bitte erst ansehen: {target}")
    seed = _review_seed()
    payload = json.dumps({"v": 1, "revoked": sorted(old | {kid})})
    env = {"v": 1, "key": _kid(ed25519.public_key(seed)), "payload": payload,
           "sig": base64.b64encode(ed25519.sign(seed, plugin_catalog.revoke_message(payload.encode()))).decode()}
    if kid not in (plugin_catalog.parse_revoked(env) or ()):
        sys.exit("Fehler: Der Launcher wuerde diese Sperre nicht anerkennen. Nichts geaendert.")
    text = json.dumps(env, indent=1) + "\n"
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"Sperre geschrieben: {target}")
    if publish:
        _publish_revoked(text)


def _publish_revoked(text):
    from backend.selfupdate import REPO
    api = f"repos/{REPO}/contents/catalog-revoked.json"
    cur = subprocess.run(["gh", "api", api, "--jq", ".sha"], capture_output=True, text=True)
    body = {"message": "Revoke catalog key", "branch": "main", "content": base64.b64encode(text.encode()).decode(),
            "committer": {"name": "sicco0803", "email": "7019966+sicco0803@users.noreply.github.com"}}
    if cur.returncode == 0:
        body["sha"] = cur.stdout.strip()
    r = subprocess.run(["gh", "api", "-X", "PUT", api, "--input", "-", "--silent"], input=json.dumps(body), text=True)
    if r.returncode:
        sys.exit("FEHLER: Die Sperre ist NICHT veroeffentlicht. Bitte catalog-revoked.json von Hand ins Hauptverzeichnis\n"
                 f"von github.com/{REPO} (main) hochladen oder den Befehl wiederholen.")
    print("Veroeffentlicht. Launcher uebernehmen die Sperre vor der naechsten Installation aus dem Katalog.")


def upload_secret(repo):
    """Schluessel direkt an 'gh secret set' geben - er erscheint nie auf dem Bildschirm oder in einer Datei."""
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
    elif cmd == "revoke":
        revoke(*a[1:2])
    elif cmd == "upload-secret" and len(a) >= 2:
        upload_secret(a[1])
    elif cmd == "official" and len(a) >= 3:
        official(a[1], a[2], *a[3:4])
    elif cmd == "review" and len(a) >= 2:
        review(a[1], *a[2:3])
    elif cmd == "remove" and len(a) >= 2:
        remove(a[1], *a[2:3])
    elif cmd == "add-design" and len(a) >= 5:
        add_design(*a[1:7])
    elif cmd == "official-design" and len(a) >= 5:
        official_design(*a[1:6])
    elif cmd == "review-design" and len(a) >= 2:
        review(a[1], *(a[2:3] or [SRC]), kind="designs")
    elif cmd == "remove-design" and len(a) >= 2:
        remove(a[1], *(a[2:3] or [SRC]), kind="designs")
    elif cmd == "sign":
        sign(*a[1:3])
    else:
        print(__doc__)
