# Kopie aus dem Launcher (packaging/export_catalog_repo.py) - hier nicht bearbeiten.
"""Plugin-Katalog ("Entdecken") - signierte Liste geprueften Plugins, Installation mit einem Klick.

Die Liste liegt oeffentlich (zuerst auf GitHub, spaeter evtl. auf einem eigenen Server - der Launcher
liest immer dasselbe Format). Sie ist mit dem Katalog-Schluessel signiert; eine Liste ohne gueltige
Signatur wird nie angezeigt. Datei catalog.json:

  {"v": 1, "key": "<Kennung>", "sig": "<Base64>", "payload": "<JSON-Text, siehe unten>"}

  payload = {"v": 1, "generated": <Unix-Zeit>, "plugins": [
     {"id", "name", "version", "author", "description", "homepage", "minLauncher",   (wie plugin.json)
      "permissions": {...},                     genau die Rechte aus plugin.json
      "url": "https://github.com/...",          Download der .scplugin-Datei
      "size": <Bytes>, "sha256": "<Pruefsumme der Datei>",
      "review": "auto" | "siccora",             Pruefstufe
      "reviewSig": "<Base64>",                  nur bei "siccora": Signatur mit Mikes Schluessel
      "updated": <Unix-Zeit>}]}

Zwei Pruefstufen:
- "automatisch geprueft": hat alle automatischen Pruefungen bestanden (Katalog-Schluessel)
- "von Siccora geprueft": zusaetzlich von Siccora Studio selbst angesehen. Das bestaetigt eine zweite
  Signatur mit dem Schluessel, der nur offline auf Mikes PC liegt - wer nur den Katalog-Schluessel
  hat, kann diese Stufe nicht vergeben.

Beim Installieren wird die Datei geladen und muss exakt zur Liste passen (Groesse, Pruefsumme, ID,
Version, Rechte). Danach laeuft dieselbe Pruefung wie bei jeder anderen Plugin-Datei.
"""
import base64
import hashlib
import json
import os
import secrets as _secrets
import threading
import time
from urllib.parse import urlparse

import requests

from . import ed25519, plugins
from .epic import read_json, write_json
from .i18n import tr

URL = "https://raw.githubusercontent.com/sicco0803/siccora-plugins/main/catalog.json"
CACHE = os.path.join(plugins.ROOT, "catalog.json")
MAX_AGE = 3600
MAX_LIST = 2 * 1024 * 1024
MAX_ENTRIES = 1000
# Downloads nur von hier (GitHub-Releases und ihre Speicher-Server)
DOWNLOAD_HOSTS = {"github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com",
                  "raw.githubusercontent.com"}
_lock = threading.Lock()


class CatalogUnavailable(plugins.PluginError):
    pass


def catalog_message(payload):
    return b"siccora-catalog-v1\n" + payload


def review_message(pid, version, sha256):
    return f"siccora-reviewed-v1\n{pid}\n{version}\n{sha256.lower()}".encode()


def _keys():
    from .plugin_keys import CATALOG_KEYS
    return CATALOG_KEYS


def _verify_envelope(env):
    """Signierte Liste pruefen. Gibt die rohen payload-Bytes zurueck oder wirft PluginError."""
    bad = plugins.PluginError(tr("Die Plugin-Liste ist nicht korrekt signiert und wird nicht angezeigt."))
    try:
        pub = _keys().get(env.get("key"))
        payload = env["payload"].encode("utf-8")
        if env.get("v") != 1 or not pub or len(payload) > MAX_LIST:
            raise bad
        if not ed25519.verify(bytes.fromhex(pub), catalog_message(payload), base64.b64decode(env.get("sig", ""), validate=True)):
            raise bad
    except (KeyError, TypeError, ValueError, AttributeError):
        raise bad from None
    return payload


def _reviewed(e):
    """Stimmt die zweite Signatur fuer "von Siccora geprueft"?"""
    from .plugin_keys import TRUSTED
    try:
        sig = base64.b64decode(e.get("reviewSig") or "", validate=True)
    except (ValueError, TypeError):
        return False
    msg = review_message(e["id"], e["version"], e["sha256"])
    return any(ed25519.verify(bytes.fromhex(pub), msg, sig) for pub in TRUSTED.values())


def _download_ok(url):
    try:
        u = urlparse(url)
    except ValueError:
        return False
    return u.scheme == "https" and (u.hostname or "").lower() in DOWNLOAD_HOSTS and not u.username and not u.port


def _clean_entry(e, launcher_version):
    """Eintrag pruefen wie ein plugin.json. Ungueltige Eintraege fallen einfach weg."""
    if not isinstance(e, dict):
        return None
    try:
        man = {k: e[k] for k in ("id", "name", "version", "author", "description", "homepage", "minLauncher",
                                 "permissions") if e.get(k) not in (None, "")}
        m = plugins.validate_manifest(man, None, official=True)  # echte Grenze prueft das Paket selbst
        url, size, digest = e.get("url"), e.get("size"), str(e.get("sha256") or "").lower()
        if not (isinstance(url, str) and _download_ok(url) and isinstance(size, int) and 0 < size <= plugins.MAX_PACKAGE
                and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)):
            return None
    except (plugins.PluginError, KeyError, TypeError):
        return None
    review = "siccora" if e.get("review") == "siccora" else "auto"
    out = {**{k: m[k] for k in ("id", "name", "version", "author", "description", "homepage", "minLauncher",
                               "permissions")},
           "url": url, "size": size, "sha256": digest, "review": review,
           "updated": e.get("updated") if isinstance(e.get("updated"), int) else 0}
    if review == "siccora" and not _reviewed({**out, "reviewSig": e.get("reviewSig")}):
        out["review"] = "auto"  # Stufe behauptet, aber nicht von Siccora bestaetigt
    out["compatible"] = not (m["minLauncher"] and launcher_version
                             and plugins._ver_tuple3(launcher_version) < plugins._ver_tuple3(m["minLauncher"]))
    return out


def _parse(payload, launcher_version):
    data = json.loads(payload.decode("utf-8"))
    if not isinstance(data, dict) or data.get("v") != 1:
        raise plugins.PluginError(tr("Die Plugin-Liste hat ein unbekanntes Format."))
    seen, out = set(), []
    for e in (data.get("plugins") or [])[:MAX_ENTRIES]:
        c = _clean_entry(e, launcher_version)
        if c and c["id"] not in seen:
            seen.add(c["id"])
            out.append(c)
    return {"generated": data.get("generated") if isinstance(data.get("generated"), int) else 0, "plugins": out}


def _cached(launcher_version):
    env = read_json(CACHE, {}).get("data")
    if not env:
        return None
    try:
        return _parse(_verify_envelope(env), launcher_version)
    except (plugins.PluginError, ValueError):
        return None


def refresh(launcher_version, force=False):
    """Liste holen (hoechstens stuendlich, ausser force). Rueckgabe: "ok", "offline" oder "missing"."""
    if not _keys():
        raise CatalogUnavailable(tr("Der Plugin-Katalog ist noch nicht verfügbar."))
    with _lock:
        cached = read_json(CACHE, {})
        if not force and time.time() - cached.get("fetched", 0) < MAX_AGE and cached.get("data"):
            return "ok"
        try:
            r = requests.get(URL, headers={"User-Agent": "SiccoraLauncher"}, timeout=15)
        except requests.RequestException:
            return "offline"
        if r.status_code == 404:
            return "missing"
        if not r.ok or len(r.content) > MAX_LIST + 4096:
            return "offline"
        try:
            env = r.json()
            payload = _verify_envelope(env)
            fresh = _parse(payload, launcher_version)
        except ValueError:
            raise plugins.PluginError(tr("Die Plugin-Liste ist beschädigt.")) from None
        old = _cached(launcher_version)
        # Nie auf eine aeltere Liste zurueckfallen (sonst koennte jemand eine alte Liste mit
        # inzwischen entfernten Plugins wieder einspielen)
        if old and fresh["generated"] < old["generated"]:
            return "ok"
        os.makedirs(plugins.ROOT, exist_ok=True)
        write_json(CACHE, {"fetched": time.time(), "data": env})
        return "ok"


def listing(launcher_version, force=False):
    """Katalog fuer die Ansicht: jeder Eintrag mit Zustand (available / installed / update / blocked)."""
    try:
        status = refresh(launcher_version, force)
    except CatalogUnavailable:
        return {"status": "unavailable", "items": []}
    data = _cached(launcher_version)
    if not data:
        return {"status": "missing" if status == "missing" else "offline", "items": []}
    from . import plugin_blocklist
    blocked = plugin_blocklist.entries()
    reg = plugins._registry()["plugins"]
    items = []
    for e in data["plugins"]:
        mine = reg.get(e["id"])
        state = "available"
        if plugin_blocklist.match(e["id"], e["version"], None, blocked):
            state = "blocked"
        elif mine and mine.get("source") == "dev":
            state = "dev"
        elif mine:
            state = "update" if plugins._ver_tuple(e["version"]) > plugins._ver_tuple(mine.get("version", "0")) else "installed"
        items.append({**{k: e[k] for k in ("id", "name", "version", "author", "description", "homepage", "permissions",
                                           "size", "review", "compatible", "minLauncher", "updated")},
                      "state": state, "installedVersion": mine.get("version") if mine else None})
    items.sort(key=lambda x: (x["state"] not in ("update",), x["name"].lower()))
    return {"status": "ok" if status != "offline" else "stale", "generated": data["generated"], "items": items}


def _download(url, size, digest, dest):
    """Datei laden, hoechstens size Bytes, nur von erlaubten Servern, Pruefsumme muss passen."""
    try:
        with requests.get(url, headers={"User-Agent": "SiccoraLauncher"}, timeout=30, stream=True) as r:
            hops = [h.url for h in r.history] + [r.url]
            if not all(_download_ok(u) for u in hops):
                raise plugins.PluginError(tr("Der Download wurde umgeleitet und abgebrochen."))
            r.raise_for_status()
            h, got = hashlib.sha256(), 0
            with open(dest, "wb") as f:
                for chunk in r.iter_content(65536):
                    got += len(chunk)
                    if got > size:
                        raise plugins.PluginError(tr("Die heruntergeladene Datei passt nicht zur Plugin-Liste."))
                    h.update(chunk)
                    f.write(chunk)
    except requests.RequestException:
        raise plugins.PluginError(tr("Das Plugin konnte nicht geladen werden. Besteht eine Internetverbindung?")) from None
    if got != size or h.hexdigest() != digest:
        raise plugins.PluginError(tr("Die heruntergeladene Datei passt nicht zur Plugin-Liste."))


def prepare(pid, launcher_version):
    """Plugin aus dem Katalog laden und pruefen. Danach wie bei einer Datei: Bestaetigung + plugins.install."""
    data = _cached(launcher_version)
    e = next((x for x in (data or {}).get("plugins", []) if x["id"] == pid), None)
    if not e:
        raise plugins.PluginError(tr("Dieses Plugin ist nicht mehr im Katalog."))
    if not e["compatible"]:
        raise plugins.PluginError(tr("Dieses Plugin braucht mindestens Launcher-Version {v}.", v=e["minLauncher"]))
    os.makedirs(plugins.STAGING, exist_ok=True)
    tmp = os.path.join(plugins.STAGING, f"dl-{_secrets.token_hex(8)}{plugins.EXT}")
    try:
        _download(e["url"], e["size"], e["sha256"], tmp)
        r = plugins.inspect(tmp, launcher_version)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    m = r["manifest"]
    if (m["id"], m["version"], m["permissions"]) != (e["id"], e["version"], e["permissions"]):
        plugins.discard(r["token"])
        raise plugins.PluginError(tr("Die heruntergeladene Datei passt nicht zur Plugin-Liste."))
    plugins.remember_review(r["token"], e["review"])
    return {**r, "review": e["review"]}
