"""Eingereichtes Design pruefen (laeuft in GitHub Actions im Katalog-Repo, geht aber auch lokal).

  python check_design.py --issue-env --out <ordner>            Link aus dem Formular (Umgebung ISSUE_BODY, SUBMITTER)
  python check_design.py --url <link> --submitter <login> --out <ordner>
  python check_design.py --file <datei.scdesign> --out <ordner> eigene Datei, ohne Download
  Optionen: --catalog <catalog-src.json>, --render (Bilder im Browser ohne Netz - nie zusammen mit Schluesseln)

Ergebnis in <ordner>: result.json, comment.md, bei Erfolg design.scdesign und mit --render preview.jpg (Katalog)
sowie games.jpg und settings.jpg (nur zum Ansehen vor der Freigabe). Exit-Code 0 = bestanden, 1 = abgelehnt.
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
from urllib.parse import unquote, urlparse

import check_submission as S  # setzt auch den Pfad zu backend/
from backend import design_catalog, plugin_blocklist, plugins, themes

Rejected, _safe = S.Rejected, S._safe
_RELEASE = re.compile(r"^/[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}/releases/download/[^/]{1,100}/[^/]{1,150}\.(?:scdesign|css)$", re.I)
_ATTACHED = re.compile(r"^/user-attachments/files/\d{1,12}/[^/]{1,150}\.txt$", re.I)  # ins Formular gezogene Datei
CODES = {
    "big": "The file is larger than 512 KB.",
    "text": "The file is not a text file (UTF-8).",
    "noinfo": "The info block /* @design … */ at the top of the file is missing.",
    "remote": "The design loads something from outside (a web address or @import), or hides it with escape characters. Please embed pictures as data: addresses.",
    "noscope": "The rules don't belong to this design: they have to start with :root[data-theme=\"<id>\"], with the ID from the info block.",
}
FIELDS = {
    "info": CODES["noinfo"],
    "id": "Please add an \"id:\" line to the info block (lowercase letters, digits and -, at most 30 characters).",
    "version": "Please add a \"version:\" line to the info block, for example 1.0.0.",
    "author": "Please add an \"author:\" line to the info block (your name or nickname, at most 60 characters).",
    "name": "Please add a \"name:\" line to the info block (at most 40 characters).",
    "description": "The description is too long (at most 200 characters).",
    "min-launcher": "\"min-launcher:\" must be a version number like 1.2.0.",
}


def url_from_issue(body):
    """Erster GitHub-Link unter "Design file" - so steht eine ins Formular gezogene Datei im Text."""
    m = re.search(r"###\s*Design file\s*\n(.*?)(?:\n###\s|\Z)", body or "", re.I | re.S)
    link = re.search(r"https://github\.com/[^\s)<>\"'\]]+", m.group(1)) if m else None
    return link.group(0) if link else ""


def check_url(url):
    u = urlparse(url)
    if u.scheme != "https" or u.hostname != "github.com" or u.port or u.username or u.query \
            or not (_ATTACHED.match(u.path) or _RELEASE.match(u.path)):
        raise Rejected("No design file found. Drag the file into the field \"Design file\". GitHub only accepts it with the ending .txt: "
                       "use \"Download and open the form\" in the design tool, or rename ocean.scdesign to ocean.scdesign.txt. "
                       "A link to a .scdesign file in a GitHub release works too.")


def notes(text):
    """Dinge, die ein Mensch ansehen sollte, bevor das Design in den Katalog kommt."""
    out = []
    plain = themes._visible(text) or ""
    said = [x for x in (m.strip() for m in re.findall(r"content\s*:\s*([^;}]+)", plain)) if len(re.findall(r"[^\W\d_]", x)) > 5
            and not re.match(r"(none|normal|inherit|initial|unset|attr\(|var\(|counter|data:)", x, re.I)]
    if said:
        out.append("Shows its own text: " + " | ".join(sorted(set(said))[:5]))
    hidden = re.findall(r"([^{};]+)\{[^{}]*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?\s*[;}!])", plain)
    hidden = [s.strip() for s in hidden if not re.search(r"::?(before|after)|:not\(|@", s)
              and re.search(r"\.(btn|toast|panel|note|state|nav|bad-text|overlay|plugin-tag|badge)\b|#(ask|toast|acc)", s)]
    if hidden:
        out.append("Hides parts of the launcher: " + " | ".join(x[-120:] for x in hidden[:4]))
    pics = len(re.findall(r"data:\s*image/", text, re.I))
    if pics:
        out.append(f"Contains {pics} embedded picture(s) – please check the rights.")
    return out


def pictures(text, theme_id, out):
    """Bilder im Browser erzeugen (render_design.mjs). Rueckgabe: Kontrastwerte."""
    e = themes._entry(theme_id, themes._parse_info(text), True)
    job = os.path.join(out, "auftrag.json")
    with open(job, "w", encoding="utf-8") as f:
        json.dump({"info": {k: e[k] for k in ("id", "name", "base", "light", "extras")}, "css": text}, f)
    try:
        r = subprocess.run(["node", os.path.join(S.HERE, "render_design.mjs"), job, out], capture_output=True, encoding="utf-8", timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Rejected(f"The pictures of the design could not be made ({type(e).__name__}). Please try again later.") from None
    finally:
        os.remove(job)
    if r.returncode:
        print(r.stderr[-1500:], file=sys.stderr)
        raise Rejected("The pictures of the design could not be made. Please try again later.")
    return json.loads(r.stdout.strip().splitlines()[-1])["contrast"]


def check(out, url=None, file=None, submitter="", catalog_src=None, render=False):
    os.makedirs(out, exist_ok=True)
    res = {"ok": False, "kind": "design", "url": url, "submitter": submitter, "errors": [], "warnings": [], "checked": int(time.time())}
    work = tempfile.mkdtemp(prefix="sc-design-")
    path = os.path.join(work, "design.scdesign")
    try:
        if file:
            shutil.copyfile(file, path)
        else:
            check_url(url)
            S.download(url, path, themes.MAX_BYTES, "512 KB")
            res["name"] = unquote(url.rsplit("/", 1)[1])[:150]
        with open(path, "rb") as f:
            res["sha256"] = hashlib.sha256(f.read()).hexdigest()
        res["size"] = os.path.getsize(path)
        text, err = themes._read(path)
        if err:
            raise Rejected(CODES.get(err, "The file could not be read."))
        try:
            d = themes.details(text)
        except ValueError as e:
            raise Rejected(FIELDS.get(str(e), f"The line \"{e}:\" in the info block is too long.")) from None
        err = themes.check(text, d["id"])
        if err:
            raise Rejected(CODES.get(err, "The file could not be read."))
        if d["id"] in {t["id"] for t in themes.available() if not t["user"]}:
            raise Rejected(f"The ID \"{d['id']}\" belongs to a design that ships with the launcher. Please choose a different one.")
        res["manifest"] = design_catalog.entry_fields(d)
        plugin_blocklist.CACHE = os.path.join(work, "blocklist.json")
        plugin_blocklist.refresh(force=True)
        reason = plugin_blocklist.match("design:" + d["id"], d["version"], res["sha256"])
        if reason:
            raise Rejected(f"This design is blocked: {reason}")
        src = catalog_src or ("catalog-src.json" if os.path.isfile("catalog-src.json") else None)
        if src and os.path.isfile(src):
            with open(src, encoding="utf-8") as f:
                old = next((e for e in json.load(f).get("designs", []) if e.get("id") == d["id"]), None)
            if old:
                if (old.get("submitter") or "").lower() != (submitter or "").lower():
                    raise Rejected(f"The ID \"{d['id']}\" already belongs to another design in the catalog. Please choose a different name.")
                if plugins._ver_tuple(d["version"]) <= plugins._ver_tuple(old["version"]):
                    raise Rejected(f"The catalog already has version {old['version']}. Please raise the version number.")
                res["update"] = old["version"]
        res["clamav"] = S.clamav(work)
        res["warnings"] += notes(text)
        if render:
            res["contrast"] = pictures(text, d["id"], out)
            low = [f"{k} ({v})" for k, v in res["contrast"].items() if v < 4.5]
            if low:
                res["warnings"].append("Hard to read (contrast below 4.5): " + ", ".join(low))
        shutil.copyfile(path, os.path.join(out, "design.scdesign"))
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


def comment(res):
    if not res["ok"]:
        return ("### ❌ Check failed\n\n" + "\n".join(f"- {_safe(e)}" for e in res["errors"])
                + "\n\nPlease fix this and edit this issue (or open a new one) – the check runs again automatically.\n")
    m = res["manifest"]
    lines = ["### ✅ All automatic checks passed\n",
             f"**{_safe(m['name'])}** {_safe(m['version'])} by {_safe(m['author'])} · `{m['id']}` · {max(1, round(res['size'] / 1024))} KB · "
             + ("light" if m["light"] else "dark") + (f" · update from {_safe(res['update'])}" if res.get("update") else ""),
             *([_safe(m["description"])] if m["description"] else []),
             *[f"Text in {lang}: " + " – ".join(_safe(v) for v in x.values()) for lang, x in sorted(m["i18n"].items())],
             "", f"**Virus scan:** {'clean (ClamAV)' if res.get('clamav') == 'clean' else 'not available'}",
             f"**SHA-256:** `{res['sha256']}`"]
    if res["warnings"]:
        lines += ["", "**For the reviewer:**"] + [f"- {_safe(w)}" for w in res["warnings"]]
    if os.environ.get("RUN_URL"):
        lines += ["", f"[Pictures of the design]({os.environ['RUN_URL']}) (at the bottom of that page under *Artifacts*)"]
    lines += ["", "Siccora Studio will look at the design and add it to the catalog. The exact file checked here is the one that will be published."]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--file")
    ap.add_argument("--submitter", default=os.environ.get("SUBMITTER", ""))
    ap.add_argument("--issue-env", action="store_true")
    ap.add_argument("--catalog")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    url = url_from_issue(os.environ.get("ISSUE_BODY", "")) if a.issue_env else (a.url or "")
    res = check(a.out, url, a.file, a.submitter, a.catalog, a.render)
    print(json.dumps({k: res.get(k) for k in ("ok", "errors", "warnings")}, ensure_ascii=False))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
