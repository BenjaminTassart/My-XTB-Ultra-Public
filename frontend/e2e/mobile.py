"""Après npm run build, exécuter avec Playwright Python et Chromium."""
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright


def api(route):
    path = urlparse(route.request.url).path
    if path == "/api/auth/check":
        return route.fulfill(status=401, json={})
    if path == "/api/catalog":
        return route.fulfill(json={"items": [
            {"name": "Rubis", "symbol": "RUI.PA", "kind": "Action", "place": "Paris"},
            {"name": "LVMH", "symbol": "MC.PA", "kind": "Action", "place": "Paris"},
            {"name": "iShares MSCI World", "symbol": "WPEA.PA", "kind": "ETF",
             "place": "Paris", "isin": "IE0002XZSHO1"}]})
    if path == "/api/stock/RUI.PA":
        return route.fulfill(json={"symbol": "RUI.PA", "currency": "EUR", "price": 24, "indicators": []})
    if path == "/api/history/RUI.PA":
        return route.fulfill(json={"symbol": "RUI.PA", "source": "alphavantage", "points": [
            ["2025-01-02", 20, 20, 20, 20, 30], ["2025-01-03", 24, 24, 24, 24, 30],
        ]})
    if path == "/api/stock/MC.PA":
        return route.fulfill(json={"symbol": "MC.PA", "name": "Exemple", "currency": "EUR",
                                   "price": 11, "quote_source": "alphavantage",
                                   "indicators": [], "warnings": []})
    if path == "/api/history/MC.PA":
        return route.fulfill(json={"symbol": "MC.PA", "source": "alphavantage", "points": [
            ["2025-01-02", 10, 12, 9, 10, 20], ["2025-01-03", 10, 12, 9, 11, 20],
        ]})
    if path.startswith("/api/stock/"):
        return route.fulfill(status=404, json={"detail": "Titre introuvable"})
    route.fulfill(json={"items": [], "sectors": [], "providers": [], "ok": True,
                        "total": 0, "loaded": 0, "universe_size": 55})


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 740}, service_workers="block")
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/api/**", api)
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.get_by_label("Saisis ton code").fill("test")
    page.get_by_role("button", name="Entrer").click()
    for tab in ["Accueil", "Paramètres", "Recherche"]:
        page.locator("nav").get_by_text(tab).click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (tab, width)
    page.get_by_label("Symbole boursier").fill("EXAMPLE")
    trigger = page.get_by_role("button", name="Voir", exact=True)
    trigger.focus()
    page.keyboard.press("Enter")
    dialog = page.get_by_role("dialog", name="Fiche EXAMPLE")
    dialog.get_by_role("alert").wait_for()
    assert dialog.get_by_label("Fermer").evaluate("el => el === document.activeElement")
    for key in ["Tab", "Shift+Tab"]:
        page.keyboard.press(key)
        assert not page.evaluate("!!document.activeElement.closest('nav,main')")
    page.keyboard.press("Escape")
    dialog.wait_for(state="detached")
    assert trigger.evaluate("el => el === document.activeElement")
    history = []
    page.on("request", lambda r: history.append(r.url) if "/api/history/" in r.url else None)
    page.get_by_label("Symbole boursier").fill("MC.PA")
    trigger.click()
    load = page.get_by_role("button", name="Charger le graphique")
    load.wait_for()
    assert not history
    load.click()
    page.get_by_text("2 séances ·", exact=False).wait_for()
    assert len(history) == 1
    assert page.get_by_role("button", name="5A", exact=True).count() == 0
    assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth"), width
    page.get_by_label("Fermer").click()
    page.get_by_label("Symbole boursier").fill("LVMH")
    page.get_by_role("button", name="Comparer MC.PA").click()
    page.get_by_label("Symbole boursier").fill("IE0002XZSHO1")
    page.get_by_role("button", name="Comparer WPEA.PA").click()
    page.get_by_role("button", name="Comparer", exact=True).click()
    page.get_by_role("table").get_by_text("MC.PA").wait_for()
    page.get_by_text("WPEA.PA · Titre introuvable").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.get_by_role("button", name="Retirer WPEA.PA").click()
    page.get_by_label("Symbole boursier").fill("Rubis")
    page.get_by_role("button", name="Comparer RUI.PA").click()
    page.get_by_role("button", name="Comparer", exact=True).click()
    page.get_by_role("button", name="Comparer les historiques").click()
    page.get_by_text("RUI.PA · +20,00 %", exact=True).wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.get_by_role("button", name="Retirer MC.PA").click()
    assert not page.get_by_role("table").count()
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    dist = Path(__file__).resolve().parents[1] / "dist"
    handler = partial(SimpleHTTPRequestHandler, directory=str(dist))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        for width in (320, 390, 1280):
            check(browser, width)
        browser.close()
        server.shutdown()
