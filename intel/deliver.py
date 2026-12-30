"""Hand a finished piece to the owner instead of posting it: a zip in this repo's Releases and an ntfy alert with the link."""
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path

import imageio_ffmpeg
import requests

GH = "https://api.github.com"
TAG = "posts"


def pack(folder, name, out):
    """Caption plus slides, or the reel with and without sound. Returns the zip's path."""
    path, reel = Path(out) / f"{name}.zip", folder / "reel.mp4"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:  # pictures and video are compressed already
        z.write(folder / "caption.txt", "caption.txt")
        for s in sorted(folder.glob("slide-*.jpg")):
            z.write(s, s.name)
        if reel.exists():
            silent = Path(out) / "silent.mp4"
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(reel), "-c:v", "copy", "-an",
                            "-movflags", "+faststart", str(silent)], check=True)
            z.write(silent, "reel-no-sound.mp4")
            z.write(reel, "reel-with-sound.mp4")
    return path


def upload(path):
    """Put the zip in the `posts` release and return its public download link."""
    repo, h = os.environ["GITHUB_REPOSITORY"], {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}
    r = requests.get(f"{GH}/repos/{repo}/releases/tags/{TAG}", headers=h, timeout=30)
    if r.status_code == 404:
        r = requests.post(f"{GH}/repos/{repo}/releases", headers=h, timeout=30, json={
            "tag_name": TAG, "name": "Posts to download", "body": "Finished pieces: pictures or reel, and the caption."})
    r.raise_for_status()
    rel = r.json()
    for a in rel["assets"]:
        if a["name"] == path.name:  # an earlier try of the same piece
            requests.delete(f"{GH}/repos/{repo}/releases/assets/{a['id']}", headers=h, timeout=30).raise_for_status()
    r = requests.post(rel["upload_url"].split("{")[0], params={"name": path.name}, data=path.read_bytes(), timeout=180,
                      headers=h | {"Content-Type": "application/zip"})
    r.raise_for_status()
    return r.json()["browser_download_url"]


def alert(kind, caption, url, urgent=False):
    """Unlike the other alerts this one must arrive, so a failure is an error."""
    head = "Tap to download the zip. " + ("Use reel-no-sound.mp4 to add your own music. " if kind == "reel" else "") + "Caption:\n\n"
    body = (head + caption).encode("utf8")[:3900].decode("utf8", "ignore")
    r = requests.post(f"{os.environ.get('NTFY_SERVER', 'https://ntfy.sh').rstrip('/')}/{os.environ['NTFY_TOPIC']}", data=body.encode("utf8"),
                      headers={"Title": f"Something stands out: {kind} ready to post" if urgent else f"New {kind} ready to post",
                               "Tags": "rotating_light" if urgent else "package", "Priority": "high" if urgent else "default", "Click": url,
                               "Actions": f"view, Download zip, {url}"}, timeout=20)
    r.raise_for_status()


def deliver(folder, name, urgent=False):
    kind, cap = "reel" if (folder / "reel.mp4").exists() else "carousel", (folder / "caption.txt").read_text("utf8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        url = upload(pack(folder, name, tmp))
    alert(kind, cap, url, urgent)
    return {"zip": url, "kind": kind, "first": cap.splitlines()[0]}
