"""Who we deal with at a client — the one place that answers it.

Main contact: one person per client. Contracts and quotes go to them, and they are who signs.
Billing contacts: whoever is ticked "Gets invoices". When nobody is ticked, invoices go to the main contact.
Everything that emails a client about money or agreements asks here, so changing it on the client's page changes it everywhere."""
from .models import Contact


def _live(client):
    return Contact._base_manager.filter(client=client, archived_at__isnull=True)


def main_contact(client):
    return _live(client).filter(is_primary=True).order_by("pk").first()


def billing_contacts(client) -> list:
    """The people invoices are addressed to: those ticked, else the main contact."""
    ticked = list(_live(client).filter(is_billing=True).order_by("name"))
    if ticked:
        return ticked
    main = main_contact(client)
    return [main] if main else []


def billing_person(client):
    """One name for 'Attn:' and 'Hi …,' on invoices."""
    people = billing_contacts(client)
    return people[0] if people else None


def billing_emails(client) -> list[str]:
    to = [p.email for p in billing_contacts(client) if p.email]
    if not to:
        main = main_contact(client)
        to = [main.email] if main and main.email else []
    if not to and client.email:
        to = [client.email]
    if not to:  # nothing chosen yet: fall back to how it worked before
        from apps.portal.models import PortalUser
        to = [u.email for u in PortalUser.objects.filter(client=client, is_active=True) if u.can("billing")]
    return list(dict.fromkeys(to))[:5]


def main_emails(client) -> list[str]:
    """Where contracts and quotes go."""
    main = main_contact(client)
    return [main.email] if main and main.email else billing_emails(client)


def set_main(client, contact):
    """Make this person the main contact (None clears it). Only ever one per client."""
    _live(client).filter(is_primary=True).exclude(pk=getattr(contact, "pk", None)).update(is_primary=False)
    if contact and not contact.is_primary:
        Contact._base_manager.filter(pk=contact.pk, client=client).update(is_primary=True)
        contact.is_primary = True


def set_billing(client, ids):
    ids = {int(i) for i in ids if str(i).isdigit()}
    _live(client).exclude(pk__in=ids).filter(is_billing=True).update(is_billing=False)
    _live(client).filter(pk__in=ids, is_billing=False).update(is_billing=True)


def problems(client) -> list[str]:
    """Plain-words warnings for the client page."""
    out, main = [], main_contact(client)
    if not main:
        out.append("No main contact chosen yet, so contracts and quotes have nobody to go to.")
    elif not main.email:
        out.append(f"{main.name} has no email address, so contracts and quotes can't be emailed to them.")
    for p in _live(client).filter(is_billing=True, email=""):
        out.append(f"{p.name} is set to get invoices but has no email address.")
    if not billing_emails(client):
        out.append("There is no email address to send invoices to.")
    return out
