"""Project the published suite into a standalone repository, keeping code identical except relative paths."""
from pathlib import Path
import subprocess, sys, json, hashlib, re

source, dest, app = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
if app not in ("wheels", "body", "tunnel"):
    raise SystemExit("Unknown app")
commit = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
app_html = (source / app / "index.html").read_bytes()
if b"../shared/bridge.js" not in app_html or b"../shared/photo.js" not in app_html:
    raise SystemExit("Shared app dependencies changed; review release projection.")
app_html = app_html.replace(b"../shared/", b"./shared/")
if not (b"<!doctype html>" in app_html[:100].lower() and b"</html>" in app_html[-200:].lower()):
    raise SystemExit("Invalid app entry point")
# Fail the release rather than deploy a syntactically broken bundled app.
for match in re.finditer(rb"<script([^>]*)>(.*?)</script>", app_html, re.S|re.I):
    attrs, code = match.groups()
    if b"src=" in attrs or not code.strip():
        continue
    module = b'type="module"' in attrs or b"type='module'" in attrs
    command = ["node", "--check"] + (["--input-type=module"] if module else []) + ["-"]
    subprocess.run(command, input=code, check=True)
expected = {"index.html": app_html}
for p in (source / "shared").rglob("*"):
    if p.is_file() and p.name != "shell.js":
        data = p.read_bytes()
        if p.suffix == ".js":
            data = data.replace(b"../shared/", b"./shared/")
        expected[str(p.relative_to(source))] = data
for required in ("shared/bridge.js", "shared/photo.js", "shared/photo-studio.hdr", "shared/photo-studio-LICENSE.txt"):
    if required not in expected:
        raise SystemExit("Missing " + required)
# Refuse to overwrite independent edits made directly to a mirror.
manifest = dest / "offset-release.json"
if manifest.exists():
    previous = json.loads(manifest.read_text())
    for name, digest in previous.get("files", {}).items():
        p = dest / name
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"Standalone source diverged: {name}. Reconcile it with the canonical project before synchronization.")
for f,data in expected.items():
    p=dest/f
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(data)
# Keep previous mirrored assets from lingering; do not delete unknown local files.
manifest = dest / "offset-release.json"
if manifest.exists():
    previous=json.loads(manifest.read_text())
    for name in set(previous.get("files",{}))-set(expected):
        p=dest/name
        if name.startswith("shared/") and ".." not in Path(name).parts and p.is_file():
            p.unlink()
manifest.write_text(json.dumps({"source":"Wastetoken/Offset-Works","commit":commit,"app":app,"files":{name:hashlib.sha256(data).hexdigest() for name,data in sorted(expected.items())}},indent=2)+"\n")
print("Synced",app,commit,len(expected),"files")
