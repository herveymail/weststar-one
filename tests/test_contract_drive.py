"""Signing records the IP address and device everywhere it should, and signed agreements are copied to Google Drive."""
import json

import pytest

from apps.billing.models import Contract, contract_link
from apps.core import gdrive
from apps.core.models import AuditLog, Setting
from apps.crm.models import Client
from apps.portal.models import ContractSignature


def _sent(name="Drive Co", number="CT-77"):
    cl = Client.objects.create(name=name)
    return Contract.objects.create(client=cl, name=f"MSA — {name}", number=number, type="MSA", status="Sent", terms="## Terms\\nBe nice.")


@pytest.mark.django_db
def test_signing_logs_ip_and_device(client):
    c = _sent()
    url = "/" + contract_link(c).split("//", 1)[1].split("/", 1)[1]
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    r = client.post(url, {"name": "Dana Whitfield", "title": "Owner", "agree": "1"}, REMOTE_ADDR="203.0.113.77", HTTP_USER_AGENT=ua)
    assert r.status_code == 302
    sig = ContractSignature.objects.get(contract=c)
    assert sig.ip == "203.0.113.77" and sig.user_agent == ua and sig.device == "Chrome on Windows"
    log = AuditLog.objects.get(action="contract_signed")
    assert log.ip == "203.0.113.77" and "203.0.113.77" in log.summary  # the audit log has it too, not only the signature
    page = client.get(url).content.decode()
    assert "203.0.113.77" in page and "Chrome on Windows" in page


class FakeDrive:
    """Stands in for Google: records what was asked and answers like the Drive API."""
    def __init__(self):
        self.calls, self.folders, self.files = [], {}, {}

    def __call__(self, url, body=None, content_type="application/json", method=None):
        self.calls.append((method or ("POST" if body is not None else "GET"), url))
        if "/upload/" in url:
            if method == "PATCH":
                fid = url.split("/files/")[1].split("?")[0]
                if fid not in self.files:
                    raise gdrive.DriveError("NOT_FOUND")
                self.files[fid] = body
                return {"id": fid, "webViewLink": f"https://drive.example/{fid}"}
            fid = f"file{len(self.files) + 1}"
            self.files[fid] = body
            return {"id": fid, "webViewLink": f"https://drive.example/{fid}"}
        if body is None:  # folder lookup
            import urllib.parse
            q = urllib.parse.parse_qs(url.split("?", 1)[1])["q"][0]
            name = q.split("name = '")[1].split("' and")[0]
            return {"files": [{"id": self.folders[name]}] if name in self.folders else []}
        meta = json.loads(body)
        self.folders[meta["name"]] = f"folder{len(self.folders) + 1}"
        return {"id": self.folders[meta["name"]]}


@pytest.mark.django_db
def test_signed_contracts_are_copied_to_drive(client, monkeypatch):
    from apps.billing import drive_backup

    from .helpers import make_user, signed_in
    Setting.put("security.require_mfa", "nobody")
    fake = FakeDrive()
    monkeypatch.setattr(gdrive, "_call", fake)
    c, unsigned = _sent(), _sent("Not Yet Co", "CT-78")
    ContractSignature.objects.create(contract=c, signed_name="Dana Whitfield", content_hash="x" * 64, ip="203.0.113.77")
    assert drive_backup.run() == "off"  # nothing happens until Drive is connected
    Setting.put("drive.refresh_token", "tok", secret=True)
    Setting.put("drive.address", "casey@example.com")
    assert list(drive_backup.waiting()) == [c]
    assert drive_backup.run() == "1 saved"
    c.refresh_from_db()
    unsigned.refresh_from_db()
    assert c.drive_file_id == "file1" and c.drive_link.endswith("/file1") and c.drive_saved_at and not unsigned.drive_saved_at
    assert set(fake.folders) == {"Weststar ONE - Signed contracts", "Drive Co"}
    body = fake.files["file1"]
    assert b"%PDF" in body and b"CT-77 - MSA" in body and b"signed 20" in body
    assert drive_backup.run() == "0 saved" and len(fake.files) == 1  # never twice
    # staff page: the record and the Drive link; saving again replaces the same file
    signed_in(client, make_user("drive@example.com", role="admin"))
    page = client.get(f"/billing/contract/{c.pk}/").content.decode()
    assert "Signature record" in page and "203.0.113.77" in page and "drive.example/file1" in page
    client.post(f"/billing/contract/{c.pk}/drive/")
    assert len(fake.files) == 1 and any(m == "PATCH" for m, _u in fake.calls)
    # a Drive problem is kept and shown, and the job stops instead of hammering Google
    Contract.objects.filter(pk=c.pk).update(drive_saved_at=None)

    def broken(*a, **k):
        raise gdrive.DriveError("That Google Drive is full.")
    monkeypatch.setattr(gdrive, "_call", broken)
    assert "stopped" in drive_backup.run()
    assert "full" in Setting.get("drive.last_error", "")
    page = client.get("/settings/gdrive/").content.decode()
    assert "Connected: casey@example.com" in page and "full" in page and "waiting to be copied" in page


@pytest.mark.django_db
def test_drive_connect_uses_the_mailbox_return_address(client):
    from .helpers import make_user, signed_in
    Setting.put("security.require_mfa", "nobody")
    Setting.put("google.client_id", "cid")
    Setting.put("google.client_secret", "sec", secret=True)
    signed_in(client, make_user("drive2@example.com", role="admin"))
    r = client.post("/settings/gdrive/connect/")
    assert r.status_code == 302 and "accounts.google.com" in r["Location"] and "drive.file" in r["Location"] and "state=drive-" in r["Location"]
    assert "settings%2Femail%2Fgoogle%2Fcallback" in r["Location"]
    r = client.get("/settings/email/google/callback/?state=drive-wrong&code=x")  # a stale/forged return is refused and lands back on the Drive page
    assert r.status_code == 302 and r["Location"] == "/settings/gdrive/"
    assert not gdrive.connected()
