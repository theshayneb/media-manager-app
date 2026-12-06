"""OneDrive on the PC through Microsoft Graph (no Qt), for a video's share link (Photos › QR code for print).
Sign-in with a code, as the phone app does (the same Microsoft app ID); the sign-in is kept in
%APPDATA%\\MediaManager\\onedrive.dat, protected by Windows for this user only (never in the settings backup)."""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

LOGIN = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPE = "Files.ReadWrite offline_access"
CLIENT_ID = "c60ead67-b4a5-44fb-b719-dc1363bc4c66"  # the user's own Microsoft app (as the phone app's)


class GraphError(OSError):
    def __init__(self, code: int, body: str) -> None:
        super().__init__(f"OneDrive said {code}: {body[:200]}")
        self.code, self.body = code, body


@dataclass
class DeviceCode:
    user_code: str
    url: str
    device_code: str
    interval: int
    expires: float


# ------------------------------------------------------------------ keeping the sign-in (Windows protects it)
def _protect(data: bytes) -> bytes:
    if os.name != "nt":
        return data
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    src = Blob(len(data), ctypes.create_string_buffer(data, len(data)))
    out = Blob()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("Couldn't protect the sign-in")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def _unprotect(data: bytes) -> bytes:
    if os.name != "nt":
        return data
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    src = Blob(len(data), ctypes.create_string_buffer(data, len(data)))
    out = Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("Couldn't read the sign-in")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


class OneDrive:
    def __init__(self, folder: Path, client_id: str = CLIENT_ID) -> None:
        self.file = folder / "onedrive.dat"
        self.client_id = client_id
        self._tokens: dict = {}
        try:
            self._tokens = json.loads(_unprotect(base64.b64decode(self.file.read_bytes())))
        except (OSError, ValueError):
            self._tokens = {}

    @property
    def signed_in(self) -> bool:
        return bool(self._tokens.get("refresh"))

    def _save(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_bytes(base64.b64encode(_protect(json.dumps(self._tokens).encode())))

    def sign_out(self) -> None:
        self._tokens = {}
        try:
            self.file.unlink()
        except OSError:
            pass

    # -- sign-in --
    def start_sign_in(self) -> DeviceCode:
        o = _post_form(f"{LOGIN}/devicecode", {"client_id": self.client_id, "scope": SCOPE})
        return DeviceCode(o["user_code"], o["verification_uri"], o["device_code"], int(o.get("interval", 5)),
                          time.time() + int(o.get("expires_in", 900)))

    def finish_sign_in(self, code: DeviceCode) -> bool:
        """True once signed in; False while the code hasn't been entered yet."""
        try:
            o = _post_form(f"{LOGIN}/token", {"grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                                              "client_id": self.client_id, "device_code": code.device_code})
        except GraphError as e:
            if "authorization_pending" in e.body or "slow_down" in e.body:
                return False
            raise
        self._store(o)
        return True

    def _store(self, o: dict) -> None:
        self._tokens = {"access": o["access_token"], "refresh": o.get("refresh_token", self._tokens.get("refresh")),
                        "expires": time.time() + int(o.get("expires_in", 3600)) - 120}
        self._save()

    def _token(self) -> str:
        if self._tokens.get("access") and time.time() < self._tokens.get("expires", 0):
            return self._tokens["access"]
        if not self._tokens.get("refresh"):
            raise GraphError(401, "Not signed in to OneDrive")
        self._store(_post_form(f"{LOGIN}/token", {"grant_type": "refresh_token", "client_id": self.client_id,
                                                  "refresh_token": self._tokens["refresh"], "scope": SCOPE}))
        return self._tokens["access"]

    # -- the video's link --
    def share_link(self, onedrive_path: str) -> str:
        """A link anyone can open to watch the file (no Microsoft account needed), that stays the same: OneDrive
        keeps one per file, and it follows the file when it's renamed or moved within OneDrive."""
        quoted = "/".join(urllib.parse.quote(p) for p in onedrive_path.replace("\\", "/").split("/") if p)
        item = self._request("GET", f"{GRAPH}/me/drive/root:/{quoted}?select=id,name")
        link = self._request("POST", f"{GRAPH}/me/drive/items/{item['id']}/createLink",
                             {"type": "view", "scope": "anonymous"})
        return link["link"]["webUrl"]

    def _request(self, method: str, url: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"Authorization": f"Bearer {self._token()}",
                                              **({"Content-Type": "application/json"} if data else {})})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            raise GraphError(e.code, e.read().decode("utf-8", "replace")) from e


def _post_form(url: str, form: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise GraphError(e.code, e.read().decode("utf-8", "replace")) from e
