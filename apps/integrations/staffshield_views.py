"""StaffShield screens in Weststar ONE: Settings › Integrations › StaffShield, a client's Training tab actions, and the
StaffShield button (/staffshield/), which signs the person straight in."""
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.audit import audit
from apps.core.models import Setting
from apps.core.permissions import can
from apps.crm.models import Client

from . import staffshield as ss
from .models import StaffShieldLink


def can_manage_clients(user) -> bool:
    """Adding a client is a paid add-on: billing editors and admins."""
    return can(user, "billing", "edit") or can(user, "admin", "manage")


def settings_page(request):
    """Settings › Integrations › StaffShield (admins; settings_page already checked can(admin))."""
    manage = can(request.user, "admin", "manage")
    if request.method == "POST":
        if not manage:
            raise PermissionDenied
        act = request.POST.get("action")
        try:
            if act == "connect":
                c = ss.parse_code(request.POST.get("code", ""))
                name = ss.test(c)
                ss.save_connection(c, request.user)
                audit(request, "staffshield_connected", "settings", "staffshield", c["url"], area="admin")
                r = ss.auto_link(request.user)
                messages.success(request, f"Connected to StaffShield{f' ({name})' if name else ''}."
                                 + (f" Linked {len(r['linked'])} client(s) that were already there and sent their names over." if r["linked"] else ""))
                for p in r["problems"][:5]:
                    messages.error(request, p)
                return redirect("/settings/staffshield/?match=1#match")
            elif act == "billing":
                raw = request.POST.get("seat_price", "").strip().lstrip("$") or "0"
                try:
                    price = Decimal(raw).quantize(Decimal("0.01"))
                    if price < 0:
                        raise InvalidOperation
                except InvalidOperation:
                    messages.error(request, "Price per trainee must be a dollar amount, like 3.00.")
                    return redirect("/settings/staffshield/")
                Setting.put("staffshield.seat_price", str(price), user=request.user)
                Setting.put("staffshield.billing", "true" if request.POST.get("billing") == "on" else "false", user=request.user)
                Setting.put("staffshield.line_text", request.POST.get("line_text", "").strip()[:200], user=request.user)
                audit(request, "settings", "settings", "staffshield", f"StaffShield billing: ${price} per trainee", area="admin")
                messages.success(request, "Billing settings saved.")
            elif act == "sync":
                StaffShieldLink.objects.update(dirty=True)
                Setting.put("staffshield.last_sync", "")
                r = ss.sync()
                messages.success(request, f"Synced: {r.get('linked', 0)} client(s) already in StaffShield linked, {r.get('pushed', 0)} sent, totals refreshed for {r.get('totals') or 0}.")
                if Setting.get("staffshield.last_error", ""):
                    messages.error(request, Setting.get("staffshield.last_error", ""))
                return redirect("/settings/staffshield/?match=1#match")
            elif act == "link":
                done, problems = 0, []
                ids = [k[5:] for k in request.POST if k.startswith("pick_") and request.POST.get(k) == "on"]
                for sid in ids:
                    cid = request.POST.get(f"client_{sid}", "")
                    cl = Client.objects.filter(pk=cid).first() if cid.isdigit() and sid.isdigit() else None
                    if not cl:
                        continue
                    try:
                        ss.link_existing(cl, int(sid), request.user)
                        done += 1
                    except ss.StaffShieldError as e:
                        problems.append(f"{cl.name}: {e}")
                if done:
                    ss.pull_totals()
                    audit(request, "staffshield_linked", "settings", "staffshield", f"{done} existing StaffShield client(s) linked", area="admin")
                    messages.success(request, f"Linked {done} client{'s' if done != 1 else ''}. Their training history is kept, Weststar ONE's details were sent over, and their seats are billed from now on.")
                for p in problems[:5]:
                    messages.error(request, p)
                if not done and not problems:
                    messages.info(request, "Tick the clients to link first.")
                return redirect("/settings/staffshield/?match=1#match")
            elif act == "disconnect":
                Setting.put("staffshield.connection", "", user=request.user)
                audit(request, "staffshield_disconnected", "settings", "staffshield", "", area="admin")
                messages.success(request, "Disconnected. Clients and totals stay here; nothing syncs until you connect again.")
        except ss.StaffShieldError as e:
            messages.error(request, str(e))
        return redirect("/settings/staffshield/")
    c = ss.cfg()
    match_rows, match_error = None, ""
    if ss.configured():
        try:
            match_rows = ss.suggest()
        except ss.StaffShieldError as e:
            match_error = str(e)
    links = StaffShieldLink.objects.filter(enabled=True).select_related("client").order_by("client__name")
    seats = sum(lk.seats for lk in links)
    return render(request, "integrations/staffshield_settings.html", {
        "configured": ss.configured(), "url": c["url"], "key_id": c["key_id"], "manage": manage, "links": links, "seats": seats,
        "price": ss.seat_price(), "billing": Setting.get("staffshield.billing", "true") == "true", "line_text": Setting.get("staffshield.line_text", ""),
        "default_line": "StaffShield security awareness training", "monthly": (ss.seat_price() * seats).quantize(Decimal("0.01")),
        "last_sync": Setting.get("staffshield.last_sync", ""), "last_error": Setting.get("staffshield.last_error", ""),
        "match_rows": match_rows, "match_error": match_error,
        "all_clients": Client.objects.filter(archived_at__isnull=True).exclude(status="Former").only("id", "name").order_by("name") if match_rows else []})


def training_context(request, client) -> dict:
    """For the client's Training tab."""
    link = StaffShieldLink.objects.filter(client=client).first()
    price = ss.price_for(link)
    return {"ss_configured": ss.configured(), "ss_link": link, "ss_can_manage": can_manage_clients(request.user),
            "ss_can_open": ss.role_for(request.user) is not None, "ss_price": price,
            "ss_monthly": (price * link.seats).quantize(Decimal("0.01")) if link else None, "ss_active": ss.wanted_active(client),
            "ss_pct": round(link.completed / link.learners * 100) if link and link.learners else 0}


@login_required
def trainees(request, pk):
    """Pick a client's contacts and send them to StaffShield as people to train."""
    from apps.crm.models import Contact
    client = get_object_or_404(Client, pk=pk)
    if not can_manage_clients(request.user) and ss.role_for(request.user) is None:
        raise PermissionDenied
    link = StaffShieldLink.objects.filter(client=client, enabled=True, ss_client_id__isnull=False).first()
    back = f"/clients/{client.pk}/?tab=Training"
    if link is None or not ss.configured():
        messages.error(request, f"Add {client.name} to StaffShield first.")
        return redirect(back)
    contacts = [c for c in Contact.objects.filter(client=client, archived_at__isnull=True).order_by("name") if (c.email or "").strip()]
    try:
        rosters = ss.open_enrollments(link)
        course_list = [] if rosters and request.method == "GET" else ss.courses()
    except ss.StaffShieldError as e:
        messages.error(request, str(e))
        return redirect(back)
    if request.method == "POST":
        picked = {int(x) for x in request.POST.getlist("contact") if x.isdigit()}
        people = [{"name": c.name or c.email, "email": c.email.strip()} for c in contacts if c.pk in picked]
        roster = request.POST.get("roster", "")
        try:
            out = ss.add_trainees(link, people, send_emails=bool(request.POST.get("send_emails")),
                                  enrollment_id=int(roster) if roster.isdigit() and int(roster) in {r["id"] for r in rosters} else None,
                                  course_keys=[k for k in request.POST.getlist("course") if k in {c["key"] for c in course_list}],
                                  due_date=request.POST.get("due_date", "").strip())
        except ss.StaffShieldError as e:
            messages.error(request, str(e))
            return redirect(f"/clients/{client.pk}/staffshield/people/")
        audit(request, "staffshield_trainees", "clients", client.pk, f"{out['added']} contact(s) added to StaffShield training for {client.name}", area="clients")
        msg = f"{out['added']} added to StaffShield training" + (f", {out['already']} already on it" if out["already"] else "")
        if out["invalid"]:
            msg += f"; {len(out['invalid'])} could not be added (check their email addresses)"
        messages.success(request, msg + ". Each one is a billed trainee from the next invoice.")
        return redirect(back)
    return render(request, "integrations/staffshield_people.html", {"c": client, "contacts": contacts, "rosters": rosters, "courses": course_list,
                                                                    "price": ss.price_for(link), "seats": link.seats})


@login_required
@require_POST
def client_action(request, pk):
    client = get_object_or_404(Client, pk=pk)
    if not can_manage_clients(request.user):
        raise PermissionDenied
    act = request.POST.get("action")
    back = redirect(f"/clients/{client.pk}/?tab=Training")
    try:
        if act == "add":
            if not ss.wanted_active(client):
                messages.error(request, "Only active clients can be added to StaffShield.")
                return back
            ss.add(client, request.user)
            audit(request, "staffshield_added", "client", client.pk, client.name, area="clients")
            messages.success(request, f"{client.name} is in StaffShield. Enroll them there: use Open in StaffShield.")
        elif act == "remove":
            ss.remove(client)
            audit(request, "staffshield_removed", "client", client.pk, client.name, area="clients")
            messages.success(request, f"{client.name} was removed from StaffShield and won't be billed for it. Their training history is kept there.")
        elif act == "refresh":
            link = StaffShieldLink.objects.filter(client=client).first()
            if link:
                link.dirty = True
                link.save(update_fields=["dirty"])
                ss.push(link)
            ss.pull_totals()
            messages.success(request, "Refreshed from StaffShield.")
    except ss.StaffShieldError as e:
        messages.error(request, str(e))
    return back


@login_required
def go(request):
    """The StaffShield button: a one-time sign-in link, valid for a minute."""
    client = None
    cid = request.GET.get("client", "")
    if cid.isdigit():
        client = Client.objects.filter(pk=cid).first()   # narrowed to the person's clients for limited logins
    try:
        url = ss.sign_in_url(request.user, client)
    except ss.StaffShieldError as e:
        messages.error(request, str(e))
        return redirect(request.META.get("HTTP_REFERER") or "/")
    audit(request, "staffshield_sign_in", "user", request.user.pk, client.name if client else "", area="tools")
    resp = redirect(url)
    resp["Referrer-Policy"] = "no-referrer"
    return resp
