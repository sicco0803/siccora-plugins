"""Eingereichtes Plugin pruefen (laeuft in GitHub Actions im Katalog-Repo, geht aber auch lokal).

  python check_submission.py --url <https://github.com/.../releases/download/.../x.scplugin> --submitter <login> --out <ordner>
  python check_submission.py --issue-env --out <ordner>        Link aus dem Einreichungsformular (Umgebung ISSUE_BODY,
                                                               Einreicher aus SUBMITTER)
  Optionen: --catalog <catalog-src.json> (Standard: catalog-src.json, falls vorhanden)
            --trial      Probelauf im abgeschotteten Browser (fuehrt Plugin-Code aus - nie zusammen mit Schluesseln)

Ergebnis in <ordner>: result.json, comment.md (Antwort fuer das Formular) und bei Erfolg plugin.scplugin.
Nichts aus dem Plugin wird ausgefuehrt, ausser beim Probelauf (--trial) in einem Browser ohne Netz.
Exit-Code 0 = bestanden, 1 = abgelehnt.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
APP = HERE if os.path.isdir(os.path.join(HERE, "backend")) else os.path.join(HERE, "..", "app")
sys.path.insert(0, APP)
from backend import i18n, plugin_blocklist, plugin_catalog, plugins  # noqa: E402

import requests  # noqa: E402

i18n.set_lang("en")
# Einreichungen kommen aus GitHub-Releases der Entwickler
_RELEASE = re.compile(r"^/[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}/releases/download/[^/]{1,100}/[^/]{1,150}\.scplugin$")
TRIAL_SECONDS = 8


class Rejected(Exception):
    pass


def url_from_issue(body):
    """Link aus dem Formular: erste Zeile unter der Ueberschrift "Download link"."""
    m = re.search(r"###\s*Download link\s*\n+\s*(\S+)", body or "", re.I)
    return m.group(1).strip("<>") if m else ""


def check_url(url):
    u = urlparse(url)
    if u.scheme != "https" or u.hostname != "github.com" or u.port or u.username or not _RELEASE.match(u.path) or u.query:
        raise Rejected("The download link must point to a .scplugin file in a GitHub release, e.g. "
                       "https://github.com/you/your-plugin/releases/download/v1.0.0/your-plugin-1.0.0.scplugin")


def download(url, dest, limit=plugins.MAX_PACKAGE, limit_text=f"{plugins.MAX_PACKAGE // 1048576} MB"):
    try:
        with requests.get(url, headers={"User-Agent": "SiccoraPluginCheck"}, timeout=60, stream=True) as r:
            if not all(plugin_catalog._download_ok(h.url) for h in r.history) or not plugin_catalog._download_ok(r.url):
                raise Rejected("The download was redirected to a server outside GitHub.")
            if r.status_code != 200:
                raise Rejected(f"The file could not be downloaded (HTTP {r.status_code}). Is the release public?")
            got = 0
            with open(dest, "wb") as f:
                for chunk in r.iter_content(65536):
                    got += len(chunk)
                    if got > limit:
                        raise Rejected(f"The file is larger than {limit_text}.")
                    f.write(chunk)
    except requests.RequestException as e:
        raise Rejected(f"The file could not be downloaded: {type(e).__name__}") from None


def clamav(folder):
    """Virenscan mit ClamAV, falls installiert. Rueckgabe: "clean", "skipped" - Fund = Rejected."""
    exe = shutil.which("clamscan")
    if not exe:
        return "skipped"
    r = subprocess.run([exe, "-r", "--no-summary", "--infected", folder], capture_output=True, text=True, timeout=600)
    if r.returncode == 1:
        raise Rejected("The virus scanner (ClamAV) found malware: " + r.stdout.strip().replace(folder, "")[:300])
    if r.returncode != 0:
        raise Rejected("The virus scan could not be completed. Please try again later.")
    return "clean"


def trial(folder, entry, network):
    """Plugin im Browser ohne Netz oeffnen: Fehler und Netzzugriffe protokollieren (nur Hinweise)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"ran": False}
    attempts, errors = set(), []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        def route(r):
            u = urlparse(r.request.url)
            if u.scheme in ("file", "data", "blob", "about"):
                return r.continue_()
            if u.hostname:
                attempts.add(u.hostname.lower())
            return r.abort()
        page.route("**/*", route)
        page.on("pageerror", lambda e: errors.append(str(e)[:200]))
        page.on("console", lambda m: m.type == "error" and errors.append(m.text[:200]))
        try:
            page.goto("file://" + os.path.join(folder, entry).replace("\\", "/"), timeout=15000)
            page.wait_for_timeout(TRIAL_SECONDS * 1000)
        except Exception as e:  # noqa: BLE001 - Probelauf darf nie die Pruefung abbrechen
            errors.append(f"{type(e).__name__}: {str(e)[:150]}")
        browser.close()
    allowed = {h.lower() for h in network}
    return {"ran": True, "foreignHosts": sorted(h for h in attempts if h not in allowed)[:10],
            "errors": errors[:5]}


def check(url, submitter, out, catalog_src=None, do_trial=False):
    os.makedirs(out, exist_ok=True)
    res = {"ok": False, "url": url, "submitter": submitter, "errors": [], "warnings": [], "checked": int(time.time())}
    work = tempfile.mkdtemp(prefix="sc-submit-")
    pkg = os.path.join(work, "plugin.scplugin")
    unpacked = os.path.join(work, "unpacked")
    try:
        check_url(url)
        download(url, pkg)
        with open(pkg, "rb") as f:
            res["sha256"] = hashlib.sha256(f.read()).hexdigest()
        res["size"] = os.path.getsize(pkg)
        os.makedirs(unpacked)
        try:
            plugins._extract(pkg, unpacked)
            m = plugins._check_folder(unpacked, None)
        except plugins.PluginError as e:
            raise Rejected(str(e)) from None
        if m["tier"] == "official":
            raise Rejected("Official Siccora plugins are not submitted through this form.")
        res["manifest"] = {k: m[k] for k in ("id", "name", "version", "author", "description", "homepage",
                                            "minLauncher", "permissions", "i18n")}
        new = sorted(set(m["i18n"]) & {"zh", "ja", "ko"})
        if new and (not m["minLauncher"] or plugins._ver_tuple3(m["minLauncher"]) < (1, 3, 4)):  # aeltere Launcher lehnen das Paket ab
            raise Rejected(f"plugin.json: \"i18n\" contains {', '.join(new)}. Launchers before 1.3.4 refuse such a plugin. "
                           "Please set \"minLauncher\": \"1.3.4\" or remove these languages.")
        res["warnings"] += m["warnings"]
        plugin_blocklist.CACHE = os.path.join(work, "blocklist.json")
        plugin_blocklist.refresh(force=True)
        reason = plugin_blocklist.match(m["id"], m["version"], plugins.content_hash(unpacked))
        if reason:
            raise Rejected(f"This plugin is blocked: {reason}")
        # Gegen den Katalog: nur hoehere Versionen, und eine ID gehoert dem, der sie zuerst eingereicht hat
        src = catalog_src or ("catalog-src.json" if os.path.isfile("catalog-src.json") else None)
        if src and os.path.isfile(src):
            with open(src, encoding="utf-8") as f:
                old = next((e for e in json.load(f).get("plugins", []) if e.get("id") == m["id"]), None)
            if old:
                if (old.get("submitter") or "").lower() != (submitter or "").lower():
                    raise Rejected(f"The ID \"{m['id']}\" already belongs to another plugin in the catalog. Please choose a different ID.")
                if plugins._ver_tuple(m["version"]) <= plugins._ver_tuple(old["version"]):
                    raise Rejected(f"The catalog already has version {old['version']}. Please raise the version number.")
                res["update"] = old["version"]
        res["clamav"] = clamav(unpacked)
        if do_trial:
            t = trial(unpacked, m["entry"], m["permissions"]["network"])
            res["trial"] = t
            if t.get("foreignHosts"):
                res["warnings"].append("Trial run: tried to reach addresses that are not declared under \"network\": "
                                       + ", ".join(t["foreignHosts"]) + ". These calls are blocked in the launcher.")
        shutil.copyfile(pkg, os.path.join(out, "plugin.scplugin"))
        res["ok"] = True
    except Rejected as e:
        res["errors"].append(str(e))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "comment.md"), "w", encoding="utf-8") as f:
        f.write(comment(res))
    return res


def _safe(text):
    """Text aus dem Plugin fuer die Antwort entschaerfen (keine Erwaehnungen, kein Markdown-Ausbruch)."""
    text = re.sub(r"[`<>\[\]|*_#\\]", "", str(text))
    return text.replace("@", "@​").replace("\n", " ")[:300]


def comment(res):
    if not res["ok"]:
        return ("### ❌ Check failed\n\n" + "\n".join(f"- {_safe(e)}" for e in res["errors"])
                + "\n\nPlease fix this and edit this issue (or open a new one) – the check runs again automatically.\n")
    m = res["manifest"]
    p = m["permissions"]
    rights = [f"talk to {h}" for h in p["network"]] + [f"ask for “{s['label']}” (sent only to {', '.join(s['domains'])})" for s in p["secrets"]]
    rights += ["store its own settings"] * bool(p["storage"]) + ["show short notices"] * bool(p["notify"])
    if p.get("folder"):
        rights.append(f"{'read and write' if p['folder']['access'] == 'readwrite' else 'read'} files in a folder the user picks ({', '.join(p['folder']['types'])})")
    lines = [f"### ✅ All automatic checks passed\n",
             f"**{_safe(m['name'])}** {_safe(m['version'])} by {_safe(m['author'])} · `{m['id']}` · {max(1, round(res['size'] / 1024))} KB"
             + (f" · update from {_safe(res['update'])}" if res.get("update") else ""),
             *[f"Text in {lang}: " + " – ".join(_safe(v) for v in (x.get("name"), x.get("description"), *x.get("labels", {}).values()) if v)
               for lang, x in sorted((m.get("i18n") or {}).items())],
             "", "**Permissions:** " + ("; ".join(_safe(r) for r in rights) or "none"),
             f"**Virus scan:** {'clean (ClamAV)' if res.get('clamav') == 'clean' else 'not available'}",
             f"**SHA-256:** `{res['sha256']}`"]
    if res.get("trial", {}).get("ran"):
        errs = res["trial"].get("errors") or []
        lines.append(f"**Trial run (no network):** {'no errors' if not errs else f'{len(errs)} error message(s) – usually harmless outside the launcher'}")
    if res["warnings"]:
        lines += ["", "**Notes** (users see these when installing):"] + [f"- {_safe(w)}" for w in res["warnings"]]
    lines += ["", "Siccora Studio will add the plugin to the catalog shortly. The exact file checked here is the one that will be published."]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--submitter", default=os.environ.get("SUBMITTER", ""))
    ap.add_argument("--issue-env", action="store_true")
    ap.add_argument("--catalog")
    ap.add_argument("--trial", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    url = url_from_issue(os.environ.get("ISSUE_BODY", "")) if a.issue_env else (a.url or "")
    res = check(url, a.submitter, a.out, a.catalog, a.trial)
    print(json.dumps({k: res.get(k) for k in ("ok", "errors", "warnings")}, ensure_ascii=False))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
