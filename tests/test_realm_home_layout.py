import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src/elbysodic/web"


def test_realm_home_hero_title_and_actions_stay_clear_of_media() -> None:
    css = (WEB / "static/elbysodic-theme/99-ribbon.css").read_text()
    component = (WEB / "views/realm.plume").read_text()
    assert ".rb-realm .rb-intro h1 {max-inline-size:100%;overflow-wrap:anywhere}" in css
    assert ".rb-realm .rb-actions {gap:.4rem;flex-wrap:wrap}" in css
    title = component.index('<h1 id="realm-gateway-title">')
    actions = component.index('class="rb-actions"')
    media = component.index('class="rb-art')
    assert title < actions < media
    assert "realm-about" in component
    assert "role.href" in component


def test_ribbon_icon_references_resolve_to_unique_symbols() -> None:
    sprite = (WEB / "static/icons/sidebar.svg").read_text()
    symbols = re.findall(r'<symbol id="elbysodic-icon-([a-z-]+)"', sprite)
    assert len(symbols) == len(set(symbols))
    required = {"desk", "home", "wanted", "search", "menu", "notifications", "bookmark"}
    for view in [*(WEB / "views").glob("*.plume"), *(WEB / "pages").rglob("*.html")]:
        source = view.read_text()
        required.update(re.findall(r'#elbysodic-icon-([a-z-]+)"', source))
        required.update(re.findall(r'icon\("([a-z-]+)"', source))
    assert required <= set(symbols)
