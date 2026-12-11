"""Take the "redo at no charge" sentences back out of an MSA wording saved in Settings and of agreements that are built
but not signed yet (they were added on Dec 10, 2026 and removed the same day). Signed agreements are left as signed."""
from django.db import migrations

GONE = ("\n- If our work does not meet that standard, tell us within 30 days of the work and we will do it again at no charge.",
        " This does not apply to an incident caused by our mistake.")


def fix(text: str) -> str:
    for g in GONE:
        text = (text or "").replace(g, "")
    return text


def forwards(apps, schema_editor):
    Setting = apps.get_model("core", "Setting")
    for s in Setting.objects.filter(key="legal.msa"):
        if fix(s.value) != s.value:
            s.value = fix(s.value)
            s.save(update_fields=["value"])
    Contract = apps.get_model("billing", "Contract")
    for c in Contract.objects.filter(status__in=["Draft", "Sent"], signatures__isnull=True, terms__contains="at no charge").distinct():
        if fix(c.terms) != c.terms:
            c.terms = fix(c.terms)
            c.save(update_fields=["terms"])


class Migration(migrations.Migration):
    dependencies = [("billing", "0019_hold_harmless_wording")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
