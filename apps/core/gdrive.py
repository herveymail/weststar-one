"""Copies of signed agreements in a Google Drive (a backup the company holds outside this system).

Settings › Google Drive backup › "Connect Google Drive": an admin signs in once with the Google account whose Drive
should hold the copies (OAuth, the same Google Cloud client as staff sign-in). The refresh token is stored encrypted.
We only ask for the `drive.file` permission: this app can see and change the files and folders IT created — nothing else in the Drive.
"""
import base64
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from django.core.cache import cache

from .models import Setting

SCOPE = "openid email https://www.googleapis.com/auth/drive.file"
FILES = "https://www.googleapis.com/drive/v3/files"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id,webViewLink"
FOLDER = "application/vnd.google-apps.folder"


class DriveError(Exception):
    """Message is safe to show."""


def redirect_uri() -> str:
    from . import gmail
    return gmail.redirect_uri()  # the same return address as the Google mailbox, so there is nothing new to add in Google Cloud


def connected() -> bool:
    return bool(Setting.get("drive.refresh_token", ""))


def address() -> str:
    return Setting.get("drive.address", "")


def start(session, hint: str = "") -> str:
    from apps.accounts.google import AUTH_URL, config
    c = config()
    if not (c["client_id"] and c["client_secret"]):
        raise DriveError("Fill in the Google client ID and secret in Settings › Sign-in & 2FA first (the same ones staff sign-in uses).")
    state, verifier = "drive-" + secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    session["gdrive_oauth"] = {"state": state, "verifier": verifier, "at": time.time()}
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    params = {"client_id": c["client_id"], "redirect_uri": redirect_uri(), "response_type": "code", "scope": SCOPE, "state": state,
              "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent select_account",
              "include_granted_scopes": "false"}
    if hint:
        params["login_hint"] = hint
    return AUTH_URL + "?" + urllib.parse.urlencode(params)


def is_ours(params) -> bool:
    """Is this return from Google for the Drive connection (and not the mailbox)?"""
    return str(params.get("state", "")).startswith("drive-")


def finish(session, params) -> str:
    from apps.accounts.google import TOKEN_URL, _claims, config
    saved = session.pop("gdrive_oauth", None)
    if params.get("error"):
        raise DriveError("Google sign-in was cancelled.")
    if not saved or not secrets.compare_digest(str(params.get("state", "")), saved["state"]) or time.time() - saved["at"] > 600:
        raise DriveError("That link expired. Click Connect again.")
    c = config()
    tok = _token(TOKEN_URL, {"code": params.get("code", ""), "client_id": c["client_id"], "client_secret": c["client_secret"],
                             "redirect_uri": redirect_uri(), "grant_type": "authorization_code", "code_verifier": saved["verifier"]})
    if "drive.file" not in tok.get("scope", ""):
        raise DriveError("Google didn't give Drive access. Click Connect again and tick the box that lets Weststar ONE save files to Drive.")
    if not tok.get("refresh_token"):
        raise DriveError("Google didn't send a long-term token. Remove this app's access in Google Account › Security › Third-party access, then connect again.")
    email = str(_claims(tok.get("id_token", "")).get("email", "")).lower()
    Setting.put("drive.refresh_token", tok["refresh_token"], secret=True)
    Setting.put("drive.address", email)
    Setting.objects.filter(key__startswith="drive.folder_id").delete()  # a different Drive: make the folders again there
    cache.set("gdrive_access_token", tok.get("access_token", ""), max(60, int(tok.get("expires_in", 3600)) - 300))
    return email


def disconnect():
    Setting.objects.filter(key__in=["drive.refresh_token", "drive.address"]).delete()
    Setting.objects.filter(key__startswith="drive.folder_id").delete()
    cache.delete("gdrive_access_token")


def _token(url, data) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 — fixed https Google URL
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read() or b"{}")
        except ValueError:
            err = {}
        if err.get("error") == "invalid_grant":
            raise DriveError("Google Drive access was removed or expired. Reconnect it in Settings › Google Drive backup.") from e
        raise DriveError(f"Google said: {err.get('error_description') or err.get('error') or e.code}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise DriveError(f"Couldn't reach Google: {e}") from e


def access_token() -> str:
    tok = cache.get("gdrive_access_token")
    if tok:
        return tok
    if not connected():
        raise DriveError("Google Drive isn't connected yet (Settings › Google Drive backup).")
    from apps.accounts.google import TOKEN_URL, config
    c = config()
    t = _token(TOKEN_URL, {"client_id": c["client_id"], "client_secret": c["client_secret"], "grant_type": "refresh_token",
                           "refresh_token": Setting.get("drive.refresh_token", "")})
    cache.set("gdrive_access_token", t["access_token"], max(60, int(t.get("expires_in", 3600)) - 300))
    return t["access_token"]


def _call(url, body: bytes | None = None, content_type="application/json", method=None) -> dict:
    req = urllib.request.Request(url, data=body, method=method, headers={"Authorization": f"Bearer {access_token()}", **({"Content-Type": content_type} if body is not None else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 — fixed https Google URL
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read() or b"{}").get("error", {}).get("message", "")
        except ValueError:
            msg = ""
        if e.code == 401:
            cache.delete("gdrive_access_token")
        if e.code == 403 and ("has not been used" in msg or "disabled" in msg):
            raise DriveError("Turn on the Google Drive API for your Google Cloud project (APIs & Services › Library › Google Drive API › Enable), wait a minute, then try again.") from e
        if e.code == 403 and "storage" in msg.lower():
            raise DriveError("That Google Drive is full.") from e
        if e.code == 404:
            raise DriveError("NOT_FOUND") from e
        raise DriveError(f"Google Drive said: {msg or e.code}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise DriveError(f"Couldn't reach Google Drive: {e}") from e


def _clean(name: str) -> str:
    return " ".join(str(name).replace("/", "-").replace("\\", "-").split())[:120] or "Untitled"


def _folder(name: str, parent: str = "") -> str:
    """The id of the folder with this name (inside parent), made if it isn't there. Only folders this app made are visible to it."""
    name = _clean(name)
    q = f"name = '{name.replace(chr(92), '').replace(chr(39), chr(92) + chr(39))}' and mimeType = '{FOLDER}' and trashed = false" + (f" and '{parent}' in parents" if parent else " and 'root' in parents")
    found = _call(FILES + "?" + urllib.parse.urlencode({"q": q, "fields": "files(id)", "pageSize": 1})).get("files", [])
    if found:
        return found[0]["id"]
    meta = {"name": name, "mimeType": FOLDER, **({"parents": [parent]} if parent else {})}
    return _call(FILES + "?fields=id", json.dumps(meta).encode())["id"]


def root_folder() -> str:
    name = Setting.get("drive.folder", "") or "Weststar ONE - Signed contracts"
    key = "drive.folder_id." + hashlib.sha256(name.encode()).hexdigest()[:12]
    fid = Setting.get(key, "")
    if not fid:
        fid = _folder(name)
        Setting.put(key, fid)
    return fid


def save_file(filename: str, data: bytes, subfolder: str = "", mime="application/pdf", replace: str = "") -> dict:
    """Put one file in the backup folder (inside `subfolder`, e.g. the client's name). `replace` is the id of an earlier copy to overwrite.
    Returns {"id", "webViewLink"}."""
    if replace:
        try:
            url = f"https://www.googleapis.com/upload/drive/v3/files/{urllib.parse.quote(replace)}?uploadType=media&fields=id,webViewLink"
            return _call(url, data, mime, method="PATCH")
        except DriveError as e:
            if str(e) != "NOT_FOUND":
                raise
    try:
        parent = root_folder()
        if subfolder:
            parent = _folder(subfolder, parent)
    except DriveError as e:
        if str(e) != "NOT_FOUND":
            raise
        Setting.objects.filter(key__startswith="drive.folder_id").delete()  # the folder was deleted in Drive: make it again
        parent = root_folder()
        if subfolder:
            parent = _folder(subfolder, parent)
    boundary = "ws" + uuid.uuid4().hex
    meta = json.dumps({"name": _clean(filename), "parents": [parent]}).encode()
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode() + meta +
            f"\r\n--{boundary}\r\nContent-Type: {mime}\r\n\r\n".encode() + data + f"\r\n--{boundary}--".encode())
    return _call(UPLOAD, body, f"multipart/related; boundary={boundary}")
