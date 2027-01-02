"""Publishing through the Instagram API with Instagram Login (graph.instagram.com).

Images must be at a public URL, so they are pushed to a `media` branch of this
GitHub repo (which must be public) and served from raw.githubusercontent.com.
Reels are sent straight to Instagram with a resumable upload, falling back to
the same public-URL route.
"""
from __future__ import annotations

import base64
import os
import time
from pathlib import Path

import requests

GH = "https://api.github.com"


class PublishError(RuntimeError):
    """`code`: what Instagram answered, as numbers only. Its own words may quote the key or the account, and logs of this repo are public."""
    def __init__(self, text="", code=""):
        super().__init__(text)
        self.code = code


MEANS = {190: "the key IG_ACCESS_TOKEN is no longer valid", 10: "a permission is missing", 100: "the account, the post or a field is not known to this key",
         1: "a fault at Instagram", 2: "a fault at Instagram", **dict.fromkeys((4, 17, 32, 613), "too many requests"), **dict.fromkeys(range(200, 300), "a permission is missing")}


def numbers(status, error):
    """The status and codes of a refused call, with what the code stands for."""
    got = {k: error[k] for k in ("code", "error_subcode") if isinstance(error, dict) and type(error.get(k)) is int}
    return ", ".join([f"status {status}", *(f"{k.removeprefix('error_')} {v}" for k, v in got.items())]) + (f" ({MEANS[got['code']]})" if got.get("code") in MEANS else "")


def reason(e):
    """What went wrong, safe for a public log."""
    return f"{type(e).__name__}, {e.code}" if isinstance(e, PublishError) and e.code else type(e).__name__


class Instagram:
    def __init__(self, user_id: str, token: str, version: str):
        self.uid, self.token, self.ver = user_id, token, version
        # Instagram-login tokens start with "IGAA"; Facebook-login tokens with "EAA".
        host = "graph.facebook.com" if token.startswith("EAA") else "graph.instagram.com"
        self.base = f"https://{host}/{version}"

    def _call(self, method, path, **params):
        params["access_token"] = self.token
        r = requests.request(method, f"{self.base}/{path}", params=params, timeout=60)
        data = r.json() if r.content else {}
        if r.status_code >= 400 or "error" in data:
            raise PublishError(f"{method} {path}: {data.get('error', r.text)}", numbers(r.status_code, data.get("error")))
        return data

    def _wait(self, cid, timeout=600):
        end = time.time() + timeout
        while time.time() < end:
            st = self._call("GET", cid, fields="status_code,status")
            code = st.get("status_code")
            if code == "FINISHED":
                return
            if code in ("ERROR", "EXPIRED"):
                raise PublishError(f"container {cid}: {st}")
            time.sleep(8)
        raise PublishError(f"container {cid} not ready after {timeout}s")

    def _publish(self, cid) -> str:
        self._wait(cid)
        return self._call("POST", f"{self.uid}/media_publish", creation_id=cid)["id"]

    def post_image(self, image_url: str, caption: str) -> str:
        cid = self._call("POST", f"{self.uid}/media", image_url=image_url, caption=caption)["id"]
        return self._publish(cid)

    def post_carousel(self, urls: list[str], caption: str) -> str:
        """2 to 10 slides at public URLs; .mp4 files become video slides."""
        if not 2 <= len(urls) <= 10:
            raise PublishError(f"a carousel needs 2 to 10 slides, got {len(urls)}")
        kids = []
        for u in urls:
            kind = {"media_type": "VIDEO", "video_url": u} if u.endswith(".mp4") else {"image_url": u}
            kids.append(self._call("POST", f"{self.uid}/media", is_carousel_item="true", **kind)["id"])
        for k in kids:
            self._wait(k)
        cid = self._call("POST", f"{self.uid}/media", media_type="CAROUSEL", children=",".join(kids),
                         caption=caption)["id"]
        return self._publish(cid)

    def post_reel(self, video: Path, caption: str, thumb_ms: int, fallback_url=None) -> str:
        try:
            cid = self._call("POST", f"{self.uid}/media", media_type="REELS", upload_type="resumable",
                             caption=caption, share_to_feed="true", thumb_offset=str(thumb_ms))["id"]
            data = video.read_bytes()
            r = requests.post(f"https://rupload.facebook.com/ig-api-upload/{self.ver}/{cid}",
                              headers={"Authorization": f"OAuth {self.token}", "offset": "0",
                                       "file_size": str(len(data))}, data=data, timeout=300)
            if r.status_code >= 400:
                raise PublishError(f"upload: {r.text}")
            return self._publish(cid)
        except PublishError as e:
            if not fallback_url:
                raise
            print(f"resumable upload failed ({e}); trying video_url")
            cid = self._call("POST", f"{self.uid}/media", media_type="REELS", video_url=fallback_url(),
                             caption=caption, share_to_feed="true", thumb_offset=str(thumb_ms))["id"]
            return self._publish(cid)


def host_on_github(path: Path, name: str, repo: str | None = None, token: str | None = None) -> str:
    """Commit a file to the `media` branch and return its raw URL."""
    repo = repo or os.environ["GITHUB_REPOSITORY"]
    token = token or os.environ["GITHUB_TOKEN"]
    h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    r = requests.get(f"{GH}/repos/{repo}/git/ref/heads/media", headers=h, timeout=30)
    if r.status_code == 404:
        default = requests.get(f"{GH}/repos/{repo}", headers=h, timeout=30).json()["default_branch"]
        sha = requests.get(f"{GH}/repos/{repo}/git/ref/heads/{default}", headers=h, timeout=30).json()["object"]["sha"]
        requests.post(f"{GH}/repos/{repo}/git/refs", headers=h, json={"ref": "refs/heads/media", "sha": sha},
                      timeout=30).raise_for_status()
    body = {"message": f"media {name}", "branch": "media",
            "content": base64.b64encode(path.read_bytes()).decode()}
    r = requests.put(f"{GH}/repos/{repo}/contents/media/{name}", headers=h, json=body, timeout=120)
    if r.status_code >= 400:
        raise PublishError(f"github upload: {r.text}")
    url = f"https://raw.githubusercontent.com/{repo}/media/media/{name}"
    for _ in range(10):  # wait until the raw URL serves the file
        if requests.head(url, timeout=30).status_code == 200:
            break
        time.sleep(3)
    return url
