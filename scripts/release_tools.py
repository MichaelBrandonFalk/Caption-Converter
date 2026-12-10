"""Caption Converter's package metadata and verified Sweet Suite publication."""
from __future__ import annotations

import argparse
import hashlib
import io
import tarfile
import json
import os
from pathlib import Path
import plistlib
import re
import struct
import subprocess
import urllib.parse
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
APP_ID = "subtitle-converter"
APP_NAME = "Caption Converter"
# Preserve the exact ID shipped in the existing PyInstaller app, even though it
# predates reverse-DNS naming. The legacy Platypus app used a different ID.
MAC_BUNDLE_ID = "Caption Converter"
REPOSITORY = "MichaelBrandonFalk/Caption-Converter"
VERSION_RE = re.compile(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)")
ARTIFACTS = {
    "macos": ("Caption-Converter-macos-arm64.zip", "arm64", "zip"),
    "windows": ("Caption-Converter-windows-x64.zip", "x64", "zip"),
    "linux": ("Caption-Converter-linux-mint-amd64.deb", "x64", "deb"),
}


def validate_version(value):
    if not isinstance(value, str) or not VERSION_RE.fullmatch(value) or value == "0.0.0":
        raise ValueError(f"Expected a real MAJOR.MINOR.PATCH version, got {value!r}")
    return value


def version():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version = "([^"]+)"$', text, re.M)
    if not match:
        raise ValueError("Missing canonical project version")
    value = validate_version(match[1])
    if os.environ.get("GITHUB_REF_TYPE") == "tag":
        if os.environ.get("GITHUB_REF_NAME") != f"v{value}":
            raise ValueError("Release tag must equal v + the canonical pyproject.toml version")
    return value


def sidecar(value):
    return {"appId": APP_ID, "version": validate_version(value), "name": APP_NAME}


def write_metadata():
    value = version()
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    (build / "app-version.json").write_text(json.dumps(sidecar(value), indent=2) + "\n", encoding="utf-8")
    numeric = tuple(map(int, value.split("."))) + (0,)
    strings = {
        "CompanyName": "Brandon Falk", "FileDescription": APP_NAME,
        "FileVersion": value, "InternalName": "CaptionConverter",
        "OriginalFilename": "Caption Converter.exe", "ProductName": APP_NAME,
        "ProductVersion": value,
    }
    entries = ",\n".join(f"StringStruct({key!r}, {text!r})" for key, text in strings.items())
    resource = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numeric!r}, prodvers={numeric!r}, mask=0x3f,
    flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [{entries}])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
"""
    (build / "windows-version.txt").write_text(resource, encoding="utf-8")


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else _hash_stream(stream)


def _hash_stream(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
    return digest.hexdigest()


def reused_downloads():
    records = json.loads((ROOT / "packaging/reused-downloads.json").read_text())
    # Reuse is explicit: an empty plan builds all supported platforms.
    if not isinstance(records, list):
        raise ValueError("Reuse plan must be a list")
    if not records:
        return []
    validate_manifest({"schemaVersion": 1, "appId": APP_ID, "name": "Subtitle Converter", "downloads": records})
    if any(item["os"] != "linux" for item in records):
        raise ValueError("Only the already-versioned Linux package is currently reusable")
    return records


def public_url(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "github.com" or parsed.query or parsed.fragment:
        raise ValueError("Downloads must be direct public HTTPS GitHub release URLs")
    prefix = f"/{REPOSITORY}/releases/download/"
    if not parsed.path.startswith(prefix) or len(parsed.path[len(prefix):].split("/")) != 2:
        raise ValueError("Expected immutable tagged release asset URL for this app")


def validate_manifest(manifest):
    if manifest.get("schemaVersion") != 1 or manifest.get("appId") != APP_ID or manifest.get("name") != "Subtitle Converter":
        raise ValueError("Wrong Sweet Suite schema or catalog identity")
    if not isinstance(manifest.get("downloads"), list) or not manifest["downloads"]:
        raise ValueError("Manifest needs verified downloads")
    seen = set()
    for record in manifest["downloads"]:
        validate_version(record.get("version"))
        if record.get("os") not in ARTIFACTS or record.get("arch") not in {"arm64", "x64", "universal"}:
            raise ValueError("Unknown OS or architecture")
        if record.get("format") not in {"zip", "dmg", "exe", "deb", "appimage", "tar.gz"}:
            raise ValueError("Unknown package format")
        if not re.fullmatch(r"[0-9a-f]{64}", record.get("sha256", "")):
            raise ValueError("Missing SHA-256")
        public_url(record["url"])
        if not urllib.parse.urlsplit(record["url"]).path.endswith("." + record["format"]):
            raise ValueError("Download URL extension does not match format")
        key = (record["os"], record["arch"], record["format"], record.get("variant", ""))
        if key in seen:
            raise ValueError("Duplicate platform/architecture/format/edition")
        seen.add(key)


def check_public_file(record, destination=None):
    public_url(record["url"])
    request = urllib.request.Request(record["url"], headers={"User-Agent": "Caption-Converter-release-verifier"})
    with urllib.request.urlopen(request, timeout=60) as response:
        if response.status != 200:
            raise ValueError("Public installer is not available")
        digest = hashlib.sha256()
        output = Path(destination).open("wb") if destination else None
        try:
            for chunk in iter(lambda: response.read(1024 * 1024), b""):
                digest.update(chunk)
                if output:
                    output.write(chunk)
        finally:
            if output:
                output.close()
    if digest.hexdigest() != record["sha256"]:
        raise ValueError(f"Published installer checksum mismatch: {record['url']}")


def assert_sidecar(raw, expected):
    if json.loads(raw) != sidecar(expected):
        raise ValueError("Portable app-version.json does not match release")


def assert_icon(data, filename):
    if data != (ROOT / "packaging/icons" / filename).read_bytes():
        raise ValueError("Packaged fruit logo differs from approved icon: " + filename)


def ico_payloads(data):
    reserved, kind, count = struct.unpack_from("<HHH", data)
    if reserved != 0 or kind != 1 or count < 1:
        raise ValueError("Invalid ICO")
    payloads = set()
    for i in range(count):
        size, offset = struct.unpack_from("<II", data, 6 + i * 16 + 8)
        payloads.add(data[offset:offset + size])
    return payloads


def verify_package(path, target_os, expected):
    expected = validate_version(expected)
    path = Path(path)
    if target_os == "macos":
        with zipfile.ZipFile(path) as archive:
            prefix = "Caption Converter.app/Contents/"
            info = plistlib.loads(archive.read(prefix + "Info.plist"))
            if (info.get("CFBundleIdentifier"), info.get("CFBundleShortVersionString"), info.get("CFBundleVersion")) != (MAC_BUNDLE_ID, expected, expected):
                raise ValueError("Mac bundle identifier/version mismatch")
            raw = archive.read(prefix + "MacOS/Caption Converter")
            if raw[:4] != b"\xcf\xfa\xed\xfe" or struct.unpack_from("<I", raw, 4)[0] != 0x0100000C:
                raise ValueError("Expected a native arm64 Mach-O executable")
            assert_sidecar(archive.read(prefix + "Resources/app-version.json"), expected)
            if info.get("CFBundleIconFile") != "app_icon.icns":
                raise ValueError("Mac bundle does not select the fruit icon")
            assert_icon(archive.read(prefix + "Resources/app_icon.icns"), "app_icon.icns")
            assert_icon(archive.read(prefix + "Resources/caption_converter/resources/app_icon.png"), "app_icon_256.png")
    elif target_os == "windows":
        import pefile  # Provided by PyInstaller on the Windows build runner.
        with zipfile.ZipFile(path) as archive:
            assert_sidecar(archive.read("app-version.json"), expected)
            assert_icon(archive.read("app_icon.png"), "app_icon_256.png")
            image = pefile.PE(data=archive.read("Caption Converter.exe"))
            if image.FILE_HEADER.Machine != 0x8664:
                raise ValueError("Expected Windows x64 executable")
            embedded_icons = set()
            for resource in image.DIRECTORY_ENTRY_RESOURCE.entries:
                if resource.id == 3:  # RT_ICON, actual embedded Windows icon images.
                    for entry in resource.directory.entries:
                        for language in entry.directory.entries:
                            data = language.data.struct
                            embedded_icons.add(image.get_data(data.OffsetToData, data.Size))
            expected_icons = ico_payloads((ROOT / "packaging/icons/app_icon.ico").read_bytes())
            if embedded_icons != expected_icons:
                raise ValueError("Windows executable does not embed the approved fruit icon")
            fixed = image.VS_FIXEDFILEINFO[0]
            fields = tuple(map(int, expected.split("."))) + (0,)
            for ms, ls in [(fixed.ProductVersionMS, fixed.ProductVersionLS), (fixed.FileVersionMS, fixed.FileVersionLS)]:
                if (ms >> 16, ms & 65535, ls >> 16, ls & 65535) != fields:
                    raise ValueError("Executable fixed version mismatch")
            strings = {}
            for group in image.FileInfo:
                for entry in group:
                    for table in getattr(entry, "StringTable", []):
                        strings.update(table.entries)
            if strings.get(b"ProductVersion") != expected.encode() or strings.get(b"ProductName") != APP_NAME.encode():
                raise ValueError("Executable ProductVersion/ProductName mismatch")
    elif target_os == "linux":
        fields = subprocess.check_output(["dpkg-deb", "-f", str(path), "Package", "Version", "Architecture"], text=True)
        metadata = dict(line.split(": ", 1) for line in fields.strip().splitlines())
        if metadata != {"Package": "caption-converter", "Version": expected, "Architecture": "amd64"}:
            raise ValueError(f"DEB package identity/version mismatch: {metadata}")
        raw = subprocess.check_output(["dpkg-deb", "--fsys-tarfile", str(path)])
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
            for size in [16, 32, 48, 64, 128, 256, 512]:
                name = f"./usr/share/icons/hicolor/{size}x{size}/apps/caption-converter.png"
                assert_icon(archive.extractfile(name).read(), f"app_icon_{size}.png")
            assert_icon(archive.extractfile("./opt/caption-converter/_internal/caption_converter/resources/app_icon.png").read(), "app_icon_256.png")
            desktop = archive.extractfile("./usr/share/applications/caption-converter.desktop").read().decode()
            if "\nIcon=caption-converter\n" not in desktop or "\nStartupWMClass=CaptionConverter\n" not in desktop:
                raise ValueError("Linux desktop launcher does not select the fruit icon")
    else:
        raise ValueError("Unsupported package OS")
    print(f"Verified {target_os} {expected}: {path.name}")


def gh(*args):
    return subprocess.run(["gh", *args], text=True, capture_output=True)


def verify_build(run_id):
    """Only promote completed builds of the exact immutable release tree."""
    if not run_id.isdigit():
        raise ValueError("Expected numeric build run ID")
    result = gh("api", f"repos/{REPOSITORY}/actions/runs/{run_id}")
    if result.returncode:
        raise RuntimeError(result.stderr)
    run = json.loads(result.stdout)
    if (run.get("status"), run.get("conclusion"), run.get("path")) != (
        "completed", "success", ".github/workflows/windows-release.yml"
    ):
        raise ValueError("Only successful release-asset workflow runs can be promoted")
    source_sha = run["head_sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", source_sha):
        raise ValueError("Invalid build source revision")
    trees = [subprocess.check_output(["git", "rev-parse", ref + "^{tree}"], text=True).strip()
             for ref in [source_sha, "v" + version()]]
    if trees[0] != trees[1]:
        raise ValueError("Build source tree differs from release tag")
    result = gh("run", "view", run_id, "--repo", REPOSITORY, "--json", "jobs")
    if result.returncode:
        raise RuntimeError(result.stderr)
    passed = {job["name"] for job in json.loads(result.stdout)["jobs"] if job["conclusion"] == "success"}
    required = {"check-source / test", "build-macos", "build-windows", "build-linux",
                "verify-linux (ubuntu-22.04)", "verify-linux (ubuntu-24.04)"}
    if not required.issubset(passed):
        raise ValueError("Build is missing required platform verifications")
    print(f"Verified build {run_id}: source tree matches v{version()}, all platform checks passed")


def publish_assets(directory, tag):
    if tag != f"v{version()}":
        raise ValueError("Release tag/version mismatch")
    paths = [Path(directory) / item[0] for item in ARTIFACTS.values()]
    result = gh("release", "view", tag, "--repo", REPOSITORY, "--json", "assets")
    if result.returncode:
        if "release not found" not in result.stderr.lower():
            raise RuntimeError(result.stderr)
        result = gh("release", "create", tag, "--repo", REPOSITORY, "--verify-tag", "--title", f"Caption Converter {tag}", "--generate-notes", *map(str, paths))
        if result.returncode:
            raise RuntimeError(result.stderr)
    else:
        assets = {item["name"]: item for item in json.loads(result.stdout)["assets"]}
        for path in paths:
            if path.name in assets:
                if assets[path.name].get("digest") != "sha256:" + sha256(path):
                    raise ValueError("Refusing to overwrite an existing published installer: " + path.name)
            else:
                result = gh("release", "upload", tag, str(path), "--repo", REPOSITORY)
                if result.returncode:
                    raise RuntimeError(result.stderr)


def manifest_for(directory, tag, check_urls=True):
    if tag != f"v{version()}":
        raise ValueError("Release tag/version mismatch")
    records = {record["os"]: record for record in reused_downloads()}
    for target_os, (filename, arch, extension) in ARTIFACTS.items():
        path = Path(directory) / filename
        digest = sha256(path)
        if target_os in records:
            if records[target_os]["sha256"] != digest:
                raise ValueError("Reused installer bytes changed")
        else:
            records[target_os] = {
                "version": version(), "os": target_os, "arch": arch, "format": extension,
                "url": f"https://github.com/{REPOSITORY}/releases/download/{tag}/{filename}", "sha256": digest,
            }
        if check_urls:
            check_public_file(records[target_os])
    manifest = {"schemaVersion": 1, "appId": APP_ID, "name": "Subtitle Converter", "downloads": [records[key] for key in ARTIFACTS]}
    validate_manifest(manifest)
    return manifest


def save_manifest(manifest, destination):
    validate_manifest(manifest)
    path = Path(destination)
    if path.exists():
        existing = json.loads(path.read_text())
        validate_manifest(existing)
        old = {(r["os"], r["arch"], r["format"], r.get("variant", "")): r for r in existing["downloads"]}
        for record in manifest["downloads"]:
            prior = old.get((record["os"], record["arch"], record["format"], record.get("variant", "")))
            if prior:
                numbers = lambda value: tuple(map(int, value.split(".")))
                if numbers(prior["version"]) > numbers(record["version"]):
                    raise ValueError("Refusing to replace a newer platform release")
                if prior["version"] == record["version"] and prior["sha256"] != record["sha256"]:
                    raise ValueError("Refusing changed bytes for an already published version")
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["version", "metadata", "reuse-linux", "fetch-linux", "verify", "publish-assets", "manifest", "validate", "verify-build"])
    parser.add_argument("--file", type=Path)
    parser.add_argument("--os", choices=list(ARTIFACTS))
    parser.add_argument("--version")
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--tag")
    parser.add_argument("--run-id")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.command == "version":
        print(version())
    elif args.command == "metadata":
        write_metadata()
    elif args.command == "reuse-linux":
        print("true" if reused_downloads() else "false")
    elif args.command == "fetch-linux":
        record, = reused_downloads()
        check_public_file(record, args.file)
    elif args.command == "verify":
        expected = args.version or next((r["version"] for r in reused_downloads() if r["os"] == args.os), version())
        verify_package(args.file, args.os, expected)
    elif args.command == "verify-build":
        verify_build(args.run_id)
    elif args.command == "publish-assets":
        publish_assets(args.directory, args.tag)
    elif args.command == "manifest":
        save_manifest(manifest_for(args.directory, args.tag), args.output)
    elif args.command == "validate":
        validate_manifest(json.loads(args.file.read_text()))


if __name__ == "__main__":
    main()
