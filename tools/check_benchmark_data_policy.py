"""Reject original FCS data in Git and release inputs; standard library only."""
import argparse
import hashlib
import io
import json
import pathlib
import re
import subprocess
import sys
import tarfile
import zipfile

# The existing, original synthetic parser fixture is the sole tracked exception.
# Its exact content is pinned; renaming/replacing it cannot whitelist scientific data.
SYNTHETIC_PATH = "backend/fcs-fast/fixtures/export_test.fcs"
SYNTHETIC_SHA256 = "df3ff3866b7801a67db688c4f1cdb96c630037b0950e00207111d337d69cb380"


# Vendor containers that hold raw events or per-event images without an .fcs name.
RAW_VENDOR = re.compile(r"\.(?:lmd|mqd|acs|c6|rif|cif|daf|xit|xitc|nfa|ncf)$", re.I)


def reject_vendor_raw(name, header):
    if RAW_VENDOR.search(name) or header.startswith(b"MQD"):
        raise ValueError(f"Raw vendor cytometry data cannot be committed or released: {name}")


def inspect(name, stream, *, depth=0):
    if depth > 4:
        raise ValueError(f"Archive nesting exceeds audit limit: {name}")
    if re.search(r"\.fcs(?:$|[./\\])", name, re.I):
        raise ValueError(f"FCS data cannot be committed or released: {name}")
    start = stream.read(6)
    stream.seek(0)
    reject_vendor_raw(name, start)
    if re.match(rb"FCS\d\.\d", start):
        raise ValueError(f"Disguised FCS content cannot be committed or released: {name}")
    if name.lower().endswith((".7z", ".rar", ".xz", ".bz2", ".zst")) or start.startswith((b"7z\xbc\xaf\x27\x1c", b"Rar!")):
        raise ValueError(f"Unsupported archive cannot certify absence of raw FCS: {name}")
    if start.startswith(b"PK") or name.lower().endswith(".zip"):
        with zipfile.ZipFile(stream) as archive:
            for entry in archive.infolist():
                if entry.is_dir():
                    continue
                if entry.filename.startswith(("/", "\\")) or ".." in pathlib.PurePosixPath(entry.filename).parts or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError(f"Unsafe archive entry: {name}/{entry.filename}")
                with archive.open(entry) as member:
                    header = member.read(6)
                    reject_vendor_raw(f"{name}/{entry.filename}", header)
                    if re.search(r"\.fcs$", entry.filename, re.I) or re.match(rb"FCS\d\.\d", header):
                        raise ValueError(f"FCS inside archive cannot be committed or released: {name}/{entry.filename}")
                    if header.startswith((b"PK", b"\x1f\x8b")) or entry.filename.lower().endswith((".zip", ".tar", ".tgz", ".tar.gz")):
                        if entry.file_size > 64 * 1024**2:
                            raise ValueError(f"Nested archive too large to audit: {name}/{entry.filename}")
                        inspect(f"{name}/{entry.filename}", io.BytesIO(header + member.read()), depth=depth+1)
    elif start.startswith(b"\x1f\x8b") or name.lower().endswith((".tar", ".tgz", ".tar.gz")):
        with tarfile.open(fileobj=stream, mode="r:*") as archive:
            for entry in archive:
                if entry.issym() or entry.islnk():
                    raise ValueError(f"Symlink in release archive: {name}/{entry.name}")
                if entry.isfile():
                    with archive.extractfile(entry) as member:
                        header = member.read(6)
                        reject_vendor_raw(f"{name}/{entry.name}", header)
                        if re.search(r"\.fcs$", entry.name, re.I) or re.match(rb"FCS\d\.\d", header):
                            raise ValueError(f"FCS inside archive cannot be committed or released: {name}/{entry.name}")
                        if header.startswith((b"PK", b"\x1f\x8b")) or entry.name.lower().endswith((".zip", ".tar", ".tgz", ".tar.gz")):
                            if entry.size > 64 * 1024**2:
                                raise ValueError("Nested archive too large to audit")
                            inspect(f"{name}/{entry.name}", io.BytesIO(header + member.read()), depth=depth+1)


def git_files(root, staged, references_only):
    command = ["git", "-C", str(root)]
    selected = set(subprocess.check_output(command + ["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"]).split(b"\0")) if staged else None
    entries = subprocess.check_output(command + ["ls-files", "--stage", "-z"]).split(b"\0")
    # One Git process: inspect exact staged blobs without thousands of subprocesses.
    process = subprocess.Popen(command + ["cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        for entry in entries:
            if not entry:
                continue
            metadata, raw = entry.split(b"\t", 1)
            if selected is not None and raw not in selected:
                continue
            mode, oid, stage = metadata.split()
            if stage != b"0":
                raise ValueError("Unmerged Git index cannot certify raw-data policy")
            if mode == b"160000":
                continue
            process.stdin.write(oid+b"\n")
            process.stdin.flush()
            header = process.stdout.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                raise ValueError("Cannot inspect staged Git blob")
            data = process.stdout.read(int(header[2]))
            process.stdout.read(1)
            name = raw.decode("utf-8")
            if not references_only and name == SYNTHETIC_PATH and hashlib.sha256(data).hexdigest() == SYNTHETIC_SHA256:
                continue
            inspect(name, io.BytesIO(data))
    finally:
        process.stdin.close()
        process.stdout.close()
        process.wait()


def release_files(directory, reference_manifest=None):
    allowed = None
    if reference_manifest:
        manifest = json.loads(pathlib.Path(reference_manifest).read_text(encoding="utf-8"))
        allowed = {artifact["name"]: artifact["sha256"] for artifact in manifest["artifacts"]}
        allowed.update({"autospill_manifest.json": None, "SHA256SUMS.txt": None})
        for artifact in manifest["artifacts"]:
            if any(not file["path"].lower().endswith(".mtx") or file["role"] != "published reference matrix" for file in artifact["files"]):
                raise ValueError("Reference release manifest contains nonmatrix/raw files")
    for filename in pathlib.Path(directory).rglob("*"):
        if filename.is_symlink():
            raise ValueError(f"Symlink release input: {filename}")
        if not filename.is_file():
            continue
        relative = filename.relative_to(directory).as_posix()
        if allowed is not None:
            if relative not in allowed:
                raise ValueError(f"Unlisted reference release asset: {relative}")
            expected = allowed[relative]
            if expected and hashlib.sha256(filename.read_bytes()).hexdigest() != expected:
                raise ValueError(f"Reference release checksum mismatch: {relative}")
        with filename.open("rb") as stream:
            inspect(relative, stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--staged", action="store_true")
    parser.add_argument("--tracked", action="store_true")
    parser.add_argument("--references-only", action="store_true")
    parser.add_argument("--release-assets")
    parser.add_argument("--reference-manifest")
    args = parser.parse_args()
    try:
        if args.release_assets:
            release_files(args.release_assets, args.reference_manifest)
        else:
            git_files(pathlib.Path(args.repo), args.staged, args.references_only)
    except (ValueError, OSError, zipfile.BadZipFile, tarfile.TarError, subprocess.CalledProcessError) as error:
        print(f"Raw-data policy rejected input: {error}", file=sys.stderr)
        return 1
    print("Raw-data policy passed: no original FCS in audited inputs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
