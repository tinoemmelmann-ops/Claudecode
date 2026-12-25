#!/usr/bin/env python3
"""Sortiert einen entpackten Google-Takeout-Export nach Aufnahmedatum.

Aufruf:  python3 sortiere_fotos.py <Takeout-Ordner> <Zielordner>
Es wird nur kopiert, die Originale bleiben unveraendert.
"""
import filecmp
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

MEDIA = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".gif", ".webp", ".tif",
         ".tiff", ".bmp", ".dng", ".cr2", ".nef", ".arw", ".mp4", ".mov",
         ".m4v", ".avi", ".3gp", ".mkv", ".mp"}
EDITED = ("-bearbeitet", "-edited")


def norm(s):
    return unicodedata.normalize("NFC", s).lower()


def read_sidecars(folder):
    """Dateiname -> Aufnahmezeit, aus den JSON-Dateien eines Ordners."""
    times = {}
    for j in folder.glob("*.json"):
        try:
            data = json.loads(j.read_text(encoding="utf-8"))
            stamp = int(data["photoTakenTime"]["timestamp"])
            title = Path(data["title"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        dup = re.search(r"\((\d+)\)\.json$", j.name)
        suffix = "(%s)" % dup.group(1) if dup else ""
        times[norm(title.stem + suffix + title.suffix)] = datetime.fromtimestamp(stamp)
    return times


def from_sidecar(f, times):
    stem, ext = norm(f.stem), norm(f.suffix)
    for e in EDITED:
        if stem.endswith(e):
            stem = stem[:-len(e)]
    if stem + ext in times:
        return times[stem + ext]
    # Takeout kuerzt lange Dateinamen
    if len(stem) >= 40:
        hits = {t for n, t in times.items()
                if n.endswith(ext) and Path(n).stem.startswith(stem)}
        if len(hits) == 1:
            return hits.pop()
    # Live Photos: Video ohne eigene JSON nimmt die Zeit vom Foto
    if ext in (".mov", ".mp4", ".mp"):
        hits = {t for n, t in times.items() if Path(n).stem == stem}
        if len(hits) == 1:
            return hits.pop()
    return None


def from_exif(f):
    """Aufnahmedatum aus dem Bild selbst (sips gibt es nur auf dem Mac)."""
    try:
        out = subprocess.run(["sips", "-g", "creation", str(f)],
                             capture_output=True, text=True).stdout
        m = re.search(r"creation: (\d{4}:\d\d:\d\d \d\d:\d\d:\d\d)", out)
        return datetime.strptime(m.group(1), "%Y:%m:%d %H:%M:%S") if m else None
    except (OSError, ValueError):
        return None


def copy_unique(src, folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / (name + src.suffix.lower())
    n = 2
    while target.exists():
        if filecmp.cmp(src, target, shallow=False):
            return False  # identisches Duplikat
        target = folder / ("%s_%d%s" % (name, n, src.suffix.lower()))
        n += 1
    shutil.copy2(src, target)
    return True


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    source, dest = (Path(a).expanduser().resolve() for a in sys.argv[1:])
    if not source.is_dir():
        sys.exit("Ordner nicht gefunden: %s" % source)
    if dest == source or source in dest.parents:
        sys.exit("Der Zielordner darf nicht im Takeout-Ordner liegen.")

    cache = {}
    done = dups = undated = 0
    for f in sorted(source.rglob("*")):
        if not f.is_file() or f.name.startswith(".") or f.suffix.lower() not in MEDIA:
            continue
        if f.parent not in cache:
            cache[f.parent] = read_sidecars(f.parent)
        when = from_sidecar(f, cache[f.parent]) or from_exif(f)
        if when:
            folder = dest / when.strftime("%Y") / when.strftime("%m")
            name = when.strftime("%Y-%m-%d_%H-%M-%S")
        else:
            folder, name = dest / "ohne_datum", f.stem
        if copy_unique(f, folder, name):
            done += 1
            undated += when is None
        else:
            dups += 1
    print("%d kopiert (davon %d ohne Datum), %d Duplikate uebersprungen."
          % (done, undated, dups))


if __name__ == "__main__":
    main()
