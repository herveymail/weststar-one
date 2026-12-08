"""Ocean glass is the system look: new staff get it with the icon menu, and can still switch in Profile."""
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


def test_new_staff_get_ocean_glass_with_the_icon_menu(client, me):
    assert (me.ui_style, me.menu_style) == ("ocean", "icons")
    html = client.get("/").content.decode()
    assert 'data-style="ocean"' in html and 'data-look="ocean"' in html and 'data-mode="dark"' in html
    assert "core/ocean.css" in html and 'class="rail"' in html


def test_picking_a_colour_theme_moves_to_classic_and_reset_comes_back(client, me):
    client.post("/profile/", {"look": "forest"})
    me.refresh_from_db()
    assert (me.look, me.ui_style) == ("forest", "classic")
    assert 'data-look="forest"' in client.get("/").content.decode()
    client.post("/profile/", {"reset_look": "1"})
    assert User.objects.get(pk=me.pk).ui_style == "ocean"


@pytest.mark.django_db
def test_help_desk_board_and_its_own_look(client):
    """The help desk opens as a board in the light "desk" look; other pages keep the user's style. Dropping a card saves the status."""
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
