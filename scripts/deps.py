#!/usr/bin/env python3
"""Mod dependencies for the mod build: a native mod's sunrise-mod.toml [dependencies] names other mods it
compiles against (Sunrise's modding book, "Dependencies between mods"; e.g. the Sunrise Creatures series
uses the `creature` library mod). The build sandbox has no network, so this runs before it and puts the
needed dependency packages in MODS/deps/ as <id>-<version>.smod, fetched from the catalogs and checked
against their SHA-256. android_native_sdk.py stages them as Cargo path crates for the mod.

    python3 scripts/deps.py fetch MODS
"""
import hashlib
import pathlib
import sys
import tomllib
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import registry_v2  # noqa: E402
import store  # noqa: E402

MANIFESTS = ("sunrise-mod.toml", "horizon-mod.toml")


def version_key(text):
    """A semver's order (pre-releases before their release), the same as registry_v2's."""
    core, _, pre = str(text).partition("-")
    numbers = tuple(int(n) if n.isdigit() else 0 for n in core.split("+")[0].split("."))
    return numbers, not pre, pre


def satisfies(version, req):
    """Whether `version` meets a dependency's `req` (`^x.y.z`, `>=x.y`, an exact version, or any)."""
    req = str(req or "*").strip()
    if not req or req == "*":
        return True
    if req.startswith("^"):
        base = req[1:]
        if version_key(version) < version_key(base):
            return False
        if not base.partition("-")[2] and version.partition("-")[2]:
            return False
        b = version_key(base)[0]
        v = version_key(version)[0]
        if b[0] > 0:
            return v[0] == b[0]
        if len(b) > 1 and b[1] > 0:
            return v[0] == 0 and v[1] == b[1]
        return v[:3] == b[:3]
    if req.startswith(">="):
        return version_key(version) >= version_key(req[2:])
    return version_key(version) == version_key(req)


def requirements(manifest):
    """The mod dependencies a build needs: [dependencies] entries that are not optional."""
    out = {}
    for name, spec in (manifest.get("dependencies") or {}).items():
        if isinstance(spec, dict):
            if spec.get("optional"):
                continue
            req = spec.get("version", "*")
        else:
            req = spec
        out[str(name)] = str(req)
    return out


def catalog():
    """Every project of both catalogs, by in-game id: its releases with their .smod url and SHA-256."""
    projects = {}
    horizon = store.fetch_json(store.CATALOG) or {}
    sunrise = registry_v2.fetch_catalog(lambda url: store.fetch(url, 64 << 20)) or {}
    for project in [*horizon.get("projects", []), *sunrise.get("projects", [])]:
        mod = project.get("id")
        if not mod:
            continue
        versions = []
        for release in project.get("versions", []):
            file = release.get("file") or {}
            sha = str(file.get("sha256", ""))
            url = str(file.get("url", ""))
            if not store.SHA256.fullmatch(sha) or not url.startswith("https://"):
                continue
            versions.append({"version": str(release.get("version", "")), "url": url, "sha256": sha,
                             "size": int(file.get("size", 0))})
        projects[mod] = versions
    return projects


def manifest_of(path):
    try:
        with zipfile.ZipFile(path) as archive:
            for name in MANIFESTS:
                if name in archive.namelist():
                    return tomllib.loads(archive.read(name).decode("utf-8"))
    except (OSError, ValueError, zipfile.BadZipFile):
        return None
    return None


def fetch(mods):
    """Fetch every dependency (and its dependencies) of the packages in MODS into MODS/deps."""
    mods = pathlib.Path(mods)
    deps_dir = mods / "deps"
    deps_dir.mkdir(parents=True, exist_ok=True)
    projects = catalog()
    wanted = {}
    scanned = set()

    def scan(path):
        manifest = manifest_of(path)
        if not manifest or not manifest.get("id"):
            return
        key = str(path.resolve())
        if key in scanned:
            return
        scanned.add(key)
        for dep, req in requirements(manifest).items():
            if dep == manifest.get("id"):
                continue
            wanted.setdefault(dep, set()).add(req)

    for path in sorted(mods.iterdir()):
        if path.is_file() and path.suffix in (".hmod", ".smod"):
            scan(path)
    fetched = {}
    while True:
        pending = [dep for dep in wanted if dep not in fetched]
        if not pending:
            break
        progressed = False
        for dep in sorted(pending):
            versions = projects.get(dep) or []
            chosen = None
            for release in sorted(versions, key=lambda r: version_key(r["version"]), reverse=True):
                if all(satisfies(release["version"], req) for req in wanted[dep]):
                    chosen = release
                    break
            if chosen is None:
                fetched[dep] = None
                continue
            target = deps_dir / f"{dep}-{chosen['version']}.smod"
            if not target.is_file():
                body = store.fetch(chosen["url"])
                if body is None or hashlib.sha256(body).hexdigest() != chosen["sha256"]:
                    print(f"{dep} {chosen['version']}: not the catalog's file, left out", flush=True)
                    fetched[dep] = None
                    continue
                target.write_bytes(body)
                print(f"dependency {dep} {chosen['version']} fetched", flush=True)
            fetched[dep] = target
            for old in deps_dir.glob(f"{dep}-*.smod"):
                if old != target:
                    old.unlink(missing_ok=True)
            scan(target)
            progressed = True
        if not progressed:
            break
    missing = sorted(dep for dep, got in fetched.items() if got is None)
    if missing:
        print(f"dependencies not in the catalogs: {', '.join(missing)}", flush=True)


def main(argv):
    if len(argv) != 3 or argv[1] != "fetch":
        sys.exit(__doc__)
    fetch(argv[2])


if __name__ == "__main__":
    main(sys.argv)
