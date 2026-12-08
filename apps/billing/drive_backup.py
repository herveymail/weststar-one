"""A copy of every signed agreement in Google Drive (Settings › Google Drive backup).

The PDF saved is the same one the client can download: the agreement, both signatures and the electronic signature
record (who, when, IP address, device, fingerprint). Files go in <backup folder>/<client name>/."""
from django.utils import timezone

from apps.core import gdrive
from apps.core.models import Setting

from .models import Contract


def enabled() -> bool:
    return gdrive.connected() and Setting.get("drive.contracts_enabled", "true") != "false"


def waiting():
    """Signed agreements that aren't in Drive yet (or were signed again since)."""
    return Contract.objects.filter(signatures__isnull=False, archived_at__isnull=True, drive_saved_at__isnull=True).distinct()


def filename(c) -> str:
    sig = c.signatures.order_by("-created_at").first()
    when = timezone.localtime(sig.created_at).strftime("%Y-%m-%d") if sig else timezone.localdate().isoformat()
    return f"{c.number or 'Agreement'} - {c.name} - signed {when}.pdf"


def save(c) -> str:
    """Upload this agreement's signed PDF. Returns the link to it in Drive; raises gdrive.DriveError with a plain message."""
    from .contract_views import pdf_bytes
    try:
        f = gdrive.save_file(filename(c), pdf_bytes(c), subfolder=c.client.name, replace=c.drive_file_id)
    except gdrive.DriveError as e:
        Contract.objects.filter(pk=c.pk).update(drive_error=str(e)[:300])
        raise
    Contract.objects.filter(pk=c.pk).update(drive_file_id=f.get("id", ""), drive_link=f.get("webViewLink", "")[:300], drive_saved_at=timezone.now(), drive_error="")
    return f.get("webViewLink", "")


def run(limit: int = 20) -> str:
    """The scheduled job: save what's waiting. A Drive problem stops the run (it would hit every file) and is shown in Settings."""
    if not enabled():
        return "off"
    done = 0
    for c in waiting().select_related("client")[:limit]:
        try:
            save(c)
            done += 1
        except gdrive.DriveError as e:
            Setting.put("drive.last_error", f"{timezone.localtime():%b %-d, %-I:%M %p}: {e}"[:300])
            return f"{done} saved, then stopped: {e}"
    if done:
        Setting.put("drive.last_error", "")
        Setting.put("drive.last_saved", f"{timezone.localtime():%b %-d, %Y %-I:%M %p}")
    return f"{done} saved"
