"""List, fetch and inspect third-party benchmark files. Standard library only.

Nothing here redistributes data: files go from the original host to a local,
git-ignored cache, and every download is checked against the pinned catalogue.
"""
import argparse
import array
import collections
import hashlib
import io
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from xml.parsers import expat

ROOT = pathlib.Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog" / "sources.json"
CACHE = ROOT / "benchmark-cache"
AGENT = {"User-Agent": "openflow-benchmark-data/1"}
RIGHTS = {"open-data-licence", "repository-licence"}
HASH_LENGTH = {"md5": 32, "sha256": 64}


# --- catalogue -------------------------------------------------------------

def load_catalog(path=CATALOG):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))["datasets"]


def validate(datasets):
    """Return a list of problems; empty means the catalogue is usable."""
    problems, ids = [], set()
    for data in datasets:
        name = data.get("id", "<no id>")
        if name in ids or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
            problems.append(f"{name}: duplicate or malformed id")
        ids.add(name)
        for key in ("title", "vendor", "instrument", "licence", "rights", "landing", "files"):
            if not data.get(key):
                problems.append(f"{name}: missing {key}")
        if data.get("rights") not in RIGHTS:
            problems.append(f"{name}: unknown rights value")
        names = set()
        for item in data.get("files", []):
            label = f"{name}/{item.get('name')}"
            if not item.get("name") or pathlib.PurePath(item["name"]).name != item["name"] or "\\" in item["name"] or item["name"] in names:
                problems.append(f"{label}: unsafe or duplicate file name")
            names.add(item.get("name"))
            if not str(item.get("url", "")).startswith("https://"):
                problems.append(f"{label}: URL must be https")
            if not isinstance(item.get("bytes"), int) or item["bytes"] <= 0:
                problems.append(f"{label}: missing byte size")
            if not item.get("format"):
                problems.append(f"{label}: missing format")
            hashes = {k: v for k, v in item.items() if k in HASH_LENGTH}
            if not hashes or any(not re.fullmatch(f"[0-9a-f]{{{HASH_LENGTH[k]}}}", v) for k, v in hashes.items()):
                problems.append(f"{label}: missing or malformed checksum")
    return problems


def select(datasets, ids=(), formats=(), vendors=(), open_only=False, min_events=0):
    """Yield (dataset, file) pairs matching every given filter."""
    unknown = set(ids) - {d["id"] for d in datasets}
    if unknown:
        raise ValueError(f"Unknown dataset id: {', '.join(sorted(unknown))}")
    formats = {f.lower().lstrip(".") for f in formats}
    for data in datasets:
        if ids and data["id"] not in ids:
            continue
        if vendors and not any(v.lower() in data["vendor"].lower() for v in vendors):
            continue
        if open_only and data["rights"] != "open-data-licence":
            continue
        for item in data["files"]:
            if (not formats or item["format"] in formats) and item.get("events", 0) >= min_events:
                yield data, item


# --- download --------------------------------------------------------------

def open_url(url, headers=None, attempts=5):
    for attempt in range(attempts):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={**AGENT, **(headers or {})}), timeout=60)
        except urllib.error.HTTPError as error:
            if error.code not in (429, 502, 503, 504) or attempt == attempts - 1:
                raise
        except urllib.error.URLError:
            if attempt == attempts - 1:
                raise
        time.sleep(3 * (attempt + 1))


def matches(path, item):
    if path.stat().st_size != item["bytes"]:
        return False
    for algorithm in HASH_LENGTH:
        if algorithm in item:
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, algorithm).hexdigest() != item[algorithm]:
                    return False
    return True


def fetch(data, item, cache=CACHE):
    """Download one file into the cache; return (path, was_downloaded)."""
    target = pathlib.Path(cache) / data["id"] / item["name"]
    if target.exists():
        if matches(target, item):
            return target, False
        raise ValueError(f"Cached file does not match the catalogue, delete it to refetch: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    try:
        with open_url(item["url"]) as response, partial.open("wb") as output:
            size = 0
            while block := response.read(1 << 20):
                size += len(block)
                if size > item["bytes"]:
                    raise ValueError(f"Source is larger than the catalogue says: {item['url']}")
                output.write(block)
        if not matches(partial, item):
            raise ValueError(f"Size or checksum mismatch: {item['url']}")
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)
    return target, True


class RangeFile(io.RawIOBase):
    """Seekable read-only view of a URL, so a ZIP can be read in part."""
    BLOCK = 1 << 18

    def __init__(self, url, size):
        self.url, self.size, self.position = url, size, 0
        self.blocks = collections.OrderedDict()

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        self.position = {0: 0, 1: self.position, 2: self.size}[whence] + offset
        return self.position

    def _block(self, number):
        if number not in self.blocks:
            start = number * self.BLOCK
            end = min(start + self.BLOCK, self.size) - 1
            try:
                with open_url(self.url, {"Range": f"bytes={start}-{end}"}) as response:
                    if response.status != 206:
                        raise ValueError(f"Host ignores range requests, fetch the whole file instead: {self.url}")
                    self.blocks[number] = response.read()
            except OSError as error:  # zipfile would report this as "not a zip file"
                raise ValueError(f"Remote read failed: {error}: {self.url}") from error
            if len(self.blocks[number]) != end - start + 1:
                raise ValueError(f"Short range response: {self.url}")
            while len(self.blocks) > 32:
                self.blocks.popitem(last=False)
        self.blocks.move_to_end(number)
        return self.blocks[number]

    def readinto(self, buffer):
        if self.position >= self.size or not len(buffer):
            return 0
        number, offset = divmod(self.position, self.BLOCK)
        chunk = self._block(number)[offset:offset + len(buffer)]
        buffer[:len(chunk)] = chunk
        self.position += len(chunk)
        return len(chunk)


# --- minimal FCS reader (only what event/image linkage needs) ---------------

def fcs_columns(raw, wanted):
    """Return (keywords, {column: values}); None for columns if not plain float32."""
    offsets = [int(raw[a:a + 8].strip() or 0) for a in (10, 18, 26, 34)]
    text = raw[offsets[0]:offsets[1] + 1].decode("latin-1")
    parts = text[1:].replace(text[0] * 2, "\0").split(text[0])
    keys = {k.strip().upper(): v.replace("\0", text[0]).strip() for k, v in zip(parts[::2], parts[1::2])}
    start = offsets[2] or int(keys.get("$BEGINDATA", 0))
    count, total = int(keys["$PAR"]), int(keys["$TOT"])
    names = [keys.get(f"$P{i + 1}N", "") for i in range(count)]
    if keys.get("$DATATYPE") != "F" or not set(wanted) <= set(names):
        return keys, None
    values = array.array("f")
    values.frombytes(raw[start:start + 4 * count * total])
    if len(values) != count * total:
        raise ValueError("FCS data segment is truncated")
    if (keys["$BYTEORD"] == "1,2,3,4") != (sys.byteorder == "little"):
        values.byteswap()
    return keys, {name: values[names.index(name)::count] for name in wanted}


# --- ACS containers ---------------------------------------------------------

KINDS = (
    ("toc", r"(^|/)toc\d*\.xml$"),
    ("fcs", r"\.(fcs|lmd)$"),
    ("workspace", r"\.(wsp|wspt|jo)$"),
    ("image", r"\.(tiff?|png|jpe?g|bmp|gif)$"),
    ("masks", r"[_.]masks\.zip$"),
    ("gating", r"(_gates|gate_ml[^/]*|^gating/[^/]*)\.xml$"),
    ("table", r"\.(csv|tsv|txt)$"),
)


def toc_names(raw):
    """Return (member names, is well formed) for an ACS table of contents.

    FlowJo writes truncated tables in the wild, so keep what was readable.
    """
    found = []
    parser = expat.ParserCreate(namespace_separator=" ")

    def refuse(*_):
        raise ValueError("ACS table of contents must not contain a DOCTYPE")

    def start(tag, attributes):
        if tag.split(" ")[-1] == "file":
            for key, value in attributes.items():
                if key.split(" ")[-1] == "URI":
                    found.append(urllib.parse.unquote(re.sub(r"^(file|dir)://", "", value)).lstrip("/"))

    parser.StartDoctypeDeclHandler = refuse
    parser.StartElementHandler = start
    try:
        parser.Parse(raw, True)
    except expat.ExpatError:
        return found, False
    return found, True


def classify(archive, info):
    for kind, pattern in KINDS:
        if re.search(pattern, info.filename, re.I):
            return kind
    with archive.open(info) as stream:  # Cytobank stores FCS with no extension.
        return "fcs" if re.match(rb"FCS\d\.\d", stream.read(6)) else "attachment"


def read_acs(stream):
    """Describe an ACS container and link its images to FCS events.

    Linkage is reported only when it is proven: every numbered image must be an
    event that one, and only one, FCS member flags as imaged. Flagged events may
    lack an image, because real exports sometimes stop before the last ones.
    """
    archive = zipfile.ZipFile(stream)
    members = collections.defaultdict(list)
    for info in archive.infolist():
        if not info.is_dir() and "__MACOSX/" not in info.filename:
            members[classify(archive, info)].append(info)
    report = {"members": {kind: len(items) for kind, items in sorted(members.items())}}
    present = {i.filename for items in members.values() for i in items}
    tables = [toc_names(archive.read(i)) for i in members["toc"]]
    listed = {name for names, _ in tables for name in names}
    remote = {n for n in listed if re.match(r"\w+:/", n)}
    contents = present - {i.filename for i in members["toc"]}
    report["toc"] = {"wellFormed": bool(tables) and all(ok for _, ok in tables), "listed": len(listed), "missingFromArchive": sorted(listed - remote - present)[:20],
                     "notListed": sorted(contents - listed)[:20]}
    images = {}
    for info in members["image"]:
        if number := re.fullmatch(r"(?:.*/)?(\d+)\.\w+", info.filename):
            images[int(number[1])] = info
    report["images"] = {"count": len(members["image"]), "linked": False}
    linked = []
    if images and len(images) == len(members["image"]):
        for info in members["fcs"]:
            keys, columns = fcs_columns(archive.read(info), ("Event", "ImageFlag"))
            flagged = {int(e) for e, f in zip(columns["Event"], columns["ImageFlag"]) if f} if columns else set()
            if flagged >= set(images):
                linked.append((info, keys, columns, flagged))
    if len(linked) == 1:
        info, keys, columns, flagged = linked[0]
        rows = {int(e): row for row, e in enumerate(columns["Event"])}
        report["images"].update(linked=True, fcs=info.filename, instrument=keys.get("$CYT"), events=int(keys["$TOT"]),
                                flaggedWithoutImage=sorted(flagged - set(images)),
                                rule="image N is the event whose Event value is N")
        return archive, report, {"fcs": info, "images": images, "rows": rows, "masks": members["masks"]}
    return archive, report, None


def sample_acs(archive, link, count, output):
    """Write the FCS plus `count` evenly spaced images (and masks) with an index."""
    output = pathlib.Path(output)
    output.mkdir(parents=True, exist_ok=True)
    numbers = sorted(link["images"])
    count = min(count, len(numbers))
    chosen = [numbers[i * len(numbers) // count] for i in range(count)]
    fcs_name = pathlib.PurePosixPath(link["fcs"].filename).name
    (output / fcs_name).write_bytes(archive.read(link["fcs"]))  # zipfile verifies CRC-32
    masks = None
    if len(link["masks"]) == 1 and link["masks"][0].compress_type == zipfile.ZIP_STORED:
        masks = zipfile.ZipFile(archive.open(link["masks"][0]))
    index = []
    for number in chosen:
        info = link["images"][number]
        entry = {"event": number, "row": link["rows"][number], "image": f"{number}{pathlib.PurePosixPath(info.filename).suffix}"}
        (output / entry["image"]).write_bytes(archive.read(info))
        if masks and f"{number}.json" in masks.namelist():
            entry["mask"] = f"{number}.mask.json"
            (output / entry["mask"]).write_bytes(masks.read(f"{number}.json"))
        index.append(entry)
    (output / "index.json").write_text(json.dumps({"fcs": fcs_name, "images": index}, indent=1) + "\n", encoding="utf-8")
    return index


def open_acs(source, name=None):
    """Open a local path, or a catalogue id whose ACS is read remotely in part."""
    if pathlib.Path(source).is_file():
        return open(source, "rb")
    files = [(d, f) for d, f in select(load_catalog(), ids=[source], formats=["acs"]) if name in (None, f["name"])]
    if len(files) != 1:
        raise ValueError(f"Pick one with --file: {[f['name'] for _, f in files]}")
    data, item = files[0]
    cached = CACHE / data["id"] / item["name"]
    return cached.open("rb") if cached.exists() else io.BufferedReader(RangeFile(item["url"], item["bytes"]), RangeFile.BLOCK)


# --- command line -----------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate", help="check the catalogue (offline)")
    for name in ("list", "fetch"):
        sub = commands.add_parser(name)
        sub.add_argument("ids", nargs="*")
        sub.add_argument("--format", action="append", default=[])
        sub.add_argument("--vendor", action="append", default=[])
        sub.add_argument("--min-events", type=int, default=0, help="only files with a recorded event count of at least this")
        sub.add_argument("--open-only", action="store_true", help="only data whose depositor applied an open licence to it")
        if name == "fetch":
            sub.add_argument("--all", action="store_true")
            sub.add_argument("--max-mb", type=float, default=50, help="skip larger files (default 50)")
    acs = commands.add_parser("acs", help="describe an ACS; optionally extract a small image sample")
    acs.add_argument("source", help="local .acs path or catalogue id (read remotely, without a full download)")
    acs.add_argument("--file")
    acs.add_argument("--sample", type=int, default=0, metavar="N")
    acs.add_argument("--out")
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            datasets = load_catalog()
            if problems := validate(datasets):
                raise ValueError("; ".join(problems))
            print(f"Catalogue valid: {len(datasets)} datasets, {sum(len(d['files']) for d in datasets)} files")
        elif args.command == "acs":
            if args.sample < 0 or args.sample and not args.out:
                raise ValueError("--sample needs a positive count and --out")
            with open_acs(args.source, args.file) as stream:
                archive, report, link = read_acs(stream)
                print(json.dumps(report, indent=1))
                if args.sample:
                    if not link:
                        raise ValueError("No proven image-to-event link, so nothing was sampled")
                    print(f"Wrote {len(sample_acs(archive, link, args.sample, args.out))} images to {args.out}")
        else:
            chosen = list(select(load_catalog(), args.ids, args.format, args.vendor, args.open_only, args.min_events))
            if args.command == "list":
                for data, item in chosen:
                    print(f"{data['id']:34} {item['format']:5} {item['bytes'] / 1e6:8.1f} MB  {data['licence']:13} {data['instrument']} | {item['name']}")
            else:
                if not (args.all or args.ids or args.format or args.vendor or args.min_events):
                    raise ValueError("Name a dataset id, --format, --vendor, --min-events or --all")
                failed = 0
                for data, item in chosen:
                    label = f"{data['id']}/{item['name']}"
                    if item["bytes"] > args.max_mb * 1e6:
                        print(f"skip   {label} ({item['bytes'] / 1e6:.0f} MB, over --max-mb)")
                        continue
                    try:
                        _, new = fetch(data, item)
                        print(f"{'fetch ' if new else 'cached'} {label}")
                    except (ValueError, OSError) as error:
                        failed += 1
                        print(f"FAILED {label}: {error}", file=sys.stderr)
                return 1 if failed else 0
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
