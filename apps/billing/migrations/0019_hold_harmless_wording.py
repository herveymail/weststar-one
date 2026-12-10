"""Bring the narrower hold-harmless wording to the places a code update alone does not reach: an MSA wording saved in
Settings, and agreements that are built but not signed yet. Signed agreements are records and are left exactly as signed."""
import re

from django.db import migrations

OLD_1 = re.compile(r"- To the fullest extent the law allows, you will hold (?P<n>.+?) harmless from any claim arising out of a data breach "
                   r"or other security incident involving your systems or data\.")
OLD_2 = re.compile(r"- You will hold (?P<n>.+?) harmless from a claim arising out of a data breach, hacking or other security incident to the extent "
                   r"it was caused by any of the following:.*?- This does not apply to the extent an incident was caused by us\.", re.S)
OLD_3 = ("We do not guarantee that your systems will be free of viruses, ransomware, intrusion, data loss or downtime, and we are not liable for a "
         "security incident unless it was directly caused by our gross negligence or willful misconduct.")
NEW_3 = ("We do not guarantee that your systems will be free of viruses, ransomware, intrusion, data loss or downtime. We are not liable for a "
         "security incident that happens even though we did what this Agreement requires.")
OLD_4 = re.compile(r"You agree to follow (.+?)'s cybersecurity recommendations\.")


def _block(m):
    n = m.group("n")
    n = "{company}" if n.startswith("{company") else n
    return (f"- You will hold {n} harmless from a claim arising out of a data breach, hacking or other security incident to the extent it was caused by any of the following:\n"
            "- (a) misuse of your systems by you, your staff or anyone you gave access to, such as opening a harmful link or attachment, sharing a password, or installing software we did not approve;\n"
            "- (b) a security fix, upgrade or change that we recommended in writing and that you declined, delayed or did not allow us to carry out; or\n"
            f"- (c) not following {n}'s cybersecurity policy or recommendations.\n"
            f"- This protection does not cover our own work. {n} remains responsible for doing the services properly, and the paragraph above does not apply "
            "to the extent an incident was caused by our mistake or by our not doing what this Agreement requires.")


def fix(text: str) -> str:
    if not text or "harmless" not in text:
        return text
    out = OLD_2.sub(_block, OLD_1.sub(_block, text))
    out = out.replace(OLD_3, NEW_3)
    return OLD_4.sub(r"You agree to follow \1's cybersecurity policy and recommendations.", out)


def forwards(apps, schema_editor):
    Setting = apps.get_model("core", "Setting")
    for s in Setting.objects.filter(key="legal.msa"):
        new = fix(s.value)
        if new != s.value:
            s.value = new
            s.save(update_fields=["value"])
    Contract = apps.get_model("billing", "Contract")
    for c in Contract.objects.filter(status__in=["Draft", "Sent"], signatures__isnull=True, terms__contains="harmless").distinct():
        new = fix(c.terms)
        if new != c.terms:
            c.terms = new
            c.save(update_fields=["terms"])


class Migration(migrations.Migration):
    dependencies = [("billing", "0018_wisp_kind"), ("core", "0001_initial")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
