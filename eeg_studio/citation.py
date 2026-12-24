"""'How to cite' text (1.14.0). Qt-free. Reads CITATION.cff and about.json when found; never invents a DOI or ORCID."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, Optional

AUTHOR = "Mohammad T. Alipour"


def _find(name: str) -> Optional[Path]:
    here = Path(__file__).resolve()
    for up in range(1, 6):
        try:
            p = here.parents[up] / name
        except IndexError:
            break
        if p.is_file():
            return p
    return None


def _cff_value(text: str, key: str) -> str:
    # the key may be indented (an author's orcid sits under "authors:" as "    orcid: ...")
    m = re.search(rf'^[ \t]*(?:-[ \t]*)?{key}:\s*"?([^"\n]+?)"?\s*$', text, re.M)
    return m.group(1).strip() if m else ""


def info(version: str) -> Dict[str, str]:
    d = {"author": AUTHOR, "version": version, "year": "", "doi": "", "orcid": "", "url": "", "title": "EEG Studio"}
    p = _find("CITATION.cff")
    if p:
        try:
            t = p.read_text(encoding="utf-8-sig")
            d["year"] = _cff_value(t, "date-released")[:4]
            d["doi"] = _cff_value(t, "doi")
            d["orcid"] = _cff_value(t, "orcid")
            d["url"] = _cff_value(t, "repository-code")
        except Exception:  # noqa: BLE001
            pass
    p = _find("about.json")
    if p:
        try:
            x = json.loads(p.read_text(encoding="utf-8-sig"))
            dev = x.get("developer", {}) or {}
            for k in ("doi", "orcid", "url"):
                d[k] = d[k] or str(x.get(k) or dev.get(k) or "")
        except Exception:  # noqa: BLE001
            pass
    return d


def apa(d: Dict[str, str]) -> str:
    fam, giv = d["author"].rsplit(" ", 1)[1], d["author"].rsplit(" ", 1)[0]
    initials = " ".join(w[0] + "." for w in giv.split())
    year = d["year"] or "n.d."
    tail = f" https://doi.org/{d['doi']}" if d["doi"] else (f" {d['url']}" if d["url"] else "")
    return f"{fam}, {initials} ({year}). {d['title']} (Version {d['version']}) [Computer software].{tail}"


def bibtex(d: Dict[str, str]) -> str:
    fam = d["author"].rsplit(" ", 1)[1]
    key = f"{fam.lower()}{d['year'] or 'nd'}eegstudio"
    lines = [f"@software{{{key},", f"  author  = {{{fam}, {d['author'].rsplit(' ', 1)[0]}}},",
             f"  title   = {{{d['title']}}},", f"  version = {{{d['version']}}},"]
    if d["year"]:
        lines.append(f"  year    = {{{d['year']}}},")
    if d["doi"]:
        lines.append(f"  doi     = {{{d['doi']}}},")
    if d["url"]:
        lines.append(f"  url     = {{{d['url']}}},")
    lines[-1] = lines[-1].rstrip(",")
    lines.append("}")
    return "\n".join(lines)


def terms_text() -> str:
    """Terms of use (TERMS.txt of the package); empty when the file is not found."""
    p = _find("TERMS.txt")
    try:
        return p.read_text(encoding="utf-8-sig").strip() if p else ""
    except Exception:  # noqa: BLE001
        return ""


def full_text(version: str) -> str:
    d = info(version)
    missing = [k.upper() for k in ("doi", "orcid") if not d[k]]
    out = [f"Software: {d['title']}  |  Version: {d['version']}", f"Author: {d['author']}",
           f"ORCID: {d['orcid'] or '(not set)'}", f"DOI: {d['doi'] or '(not set)'}", "", "APA:", apa(d), "", "BibTeX:", bibtex(d)]
    if missing:
        out += ["", f"Note: {', '.join(missing)} not found in CITATION.cff or about.json. Add `doi:` and `orcid:` lines to CITATION.cff "
                    "(or fields to about.json) and they appear here."]
    return "\n".join(out)
