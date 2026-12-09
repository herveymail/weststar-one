"""One look for everyone: dark workspace with the navy side menu that opens by section. No style, theme or menu choices."""
import pytest

from apps.accounts.models import User
from apps.core.models import Setting

from .helpers import make_user, signed_in

pytestmark = pytest.mark.django_db


@pytest.fixture
def me(client):
    Setting.put("security.require_mfa", "nobody")
    u = make_user(role="admin", email="look@example.com")
    signed_in(client, u)
    return u


def test_everyone_gets_the_one_look_with_the_folding_side_menu(client, me):
    html = client.get("/").content.decode()
    assert 'data-look="one"' in html and 'data-mode="dark"' in html and 'data-style="one"' in html
    assert "core/one.css" in html and 'class="side one-nav"' in html and '<details class="nav-fold"' in html
    for gone in ("ocean.css", "themes.css", "ui-styles.css", "paper.css", 'class="rail"', "tb-mode"):
        assert gone not in html, gone
    billing = client.get("/billing/").content.decode()
    assert '<details class="nav-fold" open>' in billing  # the section you are in is open


def test_no_look_settings_left(client, me):
    page = client.get("/profile/").content.decode()
    for gone in ("ui_style", "menu_style", "reset_look", 'name="look"', "Theme"):
        assert gone not in page, gone
    client.post("/profile/", {"look": "forest"})  # an old form post changes nothing and does not error
    assert 'data-look="one"' in client.get("/").content.decode()
    assert client.get("/settings/appearance/").status_code == 404
    assert not hasattr(User, "ui_style")


@pytest.mark.django_db
def test_help_desk_board_and_its_own_look(client):
    """The help desk opens as a board with the help desk layout sheet; other pages do not load it. Dropping a card saves the status."""
    from apps.core.models import Setting
    from apps.crm.models import Client
    from apps.helpdesk.models import Ticket

    from .helpers import make_user, signed_in
    Setting.put("security.require_mfa", "nobody")
    u = make_user("board@example.com", role="admin")
    signed_in(client, u)
    assert u.tickets_ui == "board"
    c = Client.objects.create(name="Kanban Co")
    a = Ticket.objects.create(number="T-1", subject="Printer jam", client=c, status="New", priority="High")
    Ticket.objects.create(number="T-2", subject="Vendor line", client=c, status="Waiting on vendor", priority="Low")
    Ticket.objects.create(number="T-3", subject="Old one", client=c, status="Resolved")
    page = client.get("/tickets/").content.decode()
    assert 'data-style="desk"' in page and "helpdesk/desk.css" in page and "helpdesk/board.js" in page
    for bit in ('data-status="New"', 'data-status="Open"', 'data-status="Waiting on client"', 'data-status="Scheduled"', "Printer jam", "Vendor line", "Old one", "kb-card p-high", 'draggable="true"'):
        assert bit in page, bit
    assert page.index('aria-label="Waiting"') < page.index("Vendor line") < page.index('aria-label="Scheduled"')  # the card sits in its column
    assert 'data-style="desk"' not in client.get("/clients/").content.decode()  # only the help desk
    # what the drop sends
    r = client.post(f"/tickets/{a.pk}/update/", {"status": "Open"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 204 and r["HX-Refresh"] == "true"
    a.refresh_from_db()
    assert a.status == "Open"
    # a search, or asking for the list, shows rows instead of the board
    assert "hd-row" in client.get("/tickets/?q=printer").content.decode()
    assert "hd-row" in client.get("/tickets/?list=1").content.decode()
    client.post("/tickets/ui/", {"ui": "classic"})
    assert "hd-row" in client.get("/tickets/").content.decode()
    client.post("/tickets/ui/", {"ui": "board"})
    assert "kb-card" in client.get("/tickets/?client=%d" % c.pk).content.decode()
    assert 'data-style="desk"' in client.get(f"/tickets/{a.pk}/").content.decode()
