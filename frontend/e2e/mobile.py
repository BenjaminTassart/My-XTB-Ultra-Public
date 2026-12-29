"""Après npm run build, exécuter avec Playwright Python et Chromium."""
import os
from datetime import date, datetime, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright


def app_page(browser, **options):
    """Tester les logos sans accès externe, y compris lorsque le fournisseur ne connaît pas le titre."""
    page = browser.new_page(**options)

    def logo(route):
        headers = {"Access-Control-Allow-Origin": "*"}
        if route.request.url.endswith("/RUI.PA.png"):
            return route.fulfill(status=404, headers=headers)
        return route.fulfill(path=Path(__file__).resolve().parents[1] / "public" / "icon-192.png", headers=headers)

    page.route("https://images.financialmodelingprep.com/**", logo)
    return page


def check_logo(parent, image):
    logo = parent.locator(f'.logo img[src$="/{image}.png"]')
    logo.scroll_into_view_if_needed()
    parent.locator(f'.logo-light img[src$="/{image}.png"], .logo-dark img[src$="/{image}.png"]').wait_for()
    assert logo.evaluate("""img => img.naturalWidth > 0 && getComputedStyle(img).opacity === '1'
        && img.parentNode.ariaHidden === 'true' && img.alt === ''
        && img.loading === 'lazy' && img.crossOrigin === 'anonymous' && img.referrerPolicy === 'no-referrer'""")


def api(route):
    path = urlparse(route.request.url).path
    if path == "/api/auth/check":
        return route.fulfill(status=401, json={})
    if path == "/api/push/config":
        return route.fulfill(json={"enabled": False, "publicKey": None})
    if path == "/api/screener":
        labels = [("Technology", "Technologie"), ("Communication Services", "Communication"),
                  ("Consumer Cyclical", "Consommation discrétionnaire"), ("Consumer Defensive", "Consommation courante"),
                  ("Healthcare", "Santé"), ("Financial Services", "Finance"), ("Industrials", "Industrie"),
                  ("Energy", "Énergie"), ("Basic Materials", "Matériaux"), ("Real Estate", "Immobilier"),
                  ("Utilities", "Services aux collectivités")]
        sector = parse_qs(urlparse(route.request.url).query).get("sector", [""])[0]
        items = [dict(symbol="AAPL", name="Apple", marketCap=3e12, country="US", sector="Technology", presets=["margin"], outdated=False),
                 dict(symbol="MSFT", name="Microsoft", marketCap=2e12, country="US", sector="Technology", presets=[], outdated=True)]
        return route.fulfill(json=dict(items=items if sector in ("", "Technology") else [],
                                       sectors=[dict(id=k, label=v) for k, v in labels],
                                       fresh=1, loaded=2, universe_size=55, daily_calls=5, daily_budget=40))
    if path == "/api/catalog":
        return route.fulfill(json={"items": [
            {"name": "Rubis", "symbol": "RUI.PA", "kind": "Action", "place": "Paris", "catalog_sector": "Energy"},
            {"name": "LVMH", "symbol": "MC.PA", "kind": "Action", "place": "Paris"},
            {"name": "iShares MSCI World", "symbol": "WPEA.PA", "kind": "ETF",
             "place": "Paris", "isin": "IE0002XZSHO1"}]})
    if path.startswith("/api/portfolio/holding/"):
        symbol = path.split("/")[-1]
        return route.fulfill(json={
            "symbol": symbol, "lots": [{"portfolio": "Principal", "quantity": 1}],
            "alerts": [dict(currency="EUR", threshold=650, direction="above")] if symbol == "MC.PA" else []})
    if path == "/api/results/MC.PA":
        rows = [dict(period=p, date=d, revenue=r, netIncome=n, currency="EUR", eps=e)
                for p, d, r, n, e in [
                    ("Q3", "2026-09-30", 12000000, 1800000, 1.25), ("Q2", "2026-06-30", 9000000, 900000, 1.10),
                    ("Q1", "2026-03-31", 8000000, None, None), ("Q4", "2025-12-31", 8500000, 1300000, 1.05),
                    ("Q3", "2025-09-30", 10000000, 1000000, 1.15), ("Q2", "2025-06-30", 8200000, 920000, .92),
                    ("Q1", "2025-03-31", 7200000, 510000, .51), ("Q4", "2024-12-31", 6600000, -330000, -.33)]]
        rows[0].update(yearAgoDate="2025-09-30", revenueYoY=20, netIncomeYoY=80, revenueGrowth=33.333)
        return route.fulfill(json={"source": "FMP", "earnings": [], "rows": rows})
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


def ranking(browser, width):
    page = app_page(browser, viewport={"width": width, "height": 740}, service_workers="block")
    page.set_default_timeout(5000)
    calls = []
    stock = dict(source="fmp", start=100, finish=103, change=.03)
    index = dict(source="fmp", start=100, finish=101, change=.01)
    result = dict(stock=stock, index=index, date="2026-12-24", relative=.02)
    row = dict(symbol="DEMO", name="Société fictive", sector="Industrials", price=99,
               date="2026-12-22", source="fmp", profiles={"trend": 72}, scores={"momentum": 75},
               facts={"return21": .1}, results={"1": result})
    batch = dict(day="2026-12-23", method="US-1", at=1798041600, items=[row], due=[1, 5])

    def fixture(route):
        if "/api/screener/ranking" in route.request.url:
            calls.append(route.request.url)
            return route.fulfill(json=dict(method="US-1", as_of="2027-01-04", universe=50, items=[row], past=[batch]))
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.get_by_label("Saisis ton code").fill("test")
    page.get_by_role("button", name="Entrer").click()
    page.locator("nav").get_by_text("Recherche").click()
    panel = page.locator(".ranking")
    assert not calls
    panel.get_by_text("Screener intelligent").press("Enter")
    panel.get_by_text("Société fictive", exact=False).first.click()
    panel.get_by_role("term").filter(has_text="Variation sur 21 séances").wait_for()
    profile = panel.get_by_role("combobox")
    profile.select_option("volume")
    panel.get_by_text("0 sur 50", exact=False).wait_for()
    profile.select_option("momentum")
    panel.get_by_text("75,0/100").wait_for()
    panel.get_by_text("2026-12-23 · US-1", exact=False).click()
    for label in ("2,00 pts", "Données incomplètes", "En attente"):
        panel.get_by_text(label, exact=False).last.wait_for()
    assert panel.evaluate("el => el.scrollWidth <= el.clientWidth"), width
    assert len(calls) == 1
    page.close()


def multi_analysis(browser, width):
    page = app_page(browser, viewport={"width": width, "height": 740}, service_workers="block")
    page.set_default_timeout(5000)
    requests, errors = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def fixture(route):
        path = urlparse(route.request.url).path
        if path == "/api/history/MC.PA":
            points = [[str(date(2025, 1, 1) + timedelta(days=i)), *([100 + i] * 4), 10] for i in range(90)]
            return route.fulfill(json=dict(symbol="MC.PA", source="fmp", points=points))
        if path == "/api/analysis/MC.PA":
            req = route.request.post_data_json
            requests.append(req)
            items = [dict(role="technical", source="fmp", date="2025-03-31", values={"rsi14": 100})]
            data = dict(items=items, model="gemini-test", configured=True, used=0, limit=2,
                        fingerprint="a"*64, analysis=None)
            if len(requests) == 2:
                return route.fulfill(status=502, json={"detail": "Modèle indisponible"})
            if len(requests) >= 4:
                data["analysis"] = dict(model="gemini-test", generated_at=1760000000, cached=len(requests) > 4,
                    sections=dict(technical="Le mouvement récent est positif.", counter="La série reste courte.",
                                  facts="La dynamique est positive.", hypotheses="La poursuite est incertaine.",
                                  uncertainties="Les comptes manquent."))
            return route.fulfill(json=data)
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.get_by_label("Saisis ton code").fill("test")
    page.get_by_role("button", name="Entrer").click()
    page.locator("nav").get_by_text("Recherche").click()
    page.get_by_label("Symbole boursier").fill("MC.PA")
    page.get_by_role("button", name="Voir", exact=True).click()
    page.get_by_role("button", name="Charger le graphique").click()
    page.get_by_role("slider", name="Graphique du cours de MC.PA").wait_for()
    assert not requests
    panel = page.locator(".multi-analysis")
    toggle = panel.get_by_text("Analyse IA multi-rôles", exact=True)
    toggle.press("Enter")
    panel.get_by_text("Technique · 1").click()
    panel.get_by_text("100,00", exact=True).wait_for()
    assert len(requests) == 1 and set(requests[0]) == {"technical"} and requests[0]["technical"]["rsi14"] == 100
    generate = panel.get_by_text("Générer avec Gemini")
    generate.click()
    panel.get_by_text("Modèle indisponible").wait_for()
    panel.get_by_text("Relire les sources").click()
    generate.click()
    panel.get_by_text("La série reste courte.").wait_for()
    assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth")
    toggle.press("Enter")
    generate.wait_for(state="detached")
    panel.get_by_text("La série reste courte.").wait_for(state="detached")
    toggle.press("Enter")
    panel.get_by_text("Analyse enregistrée", exact=False).wait_for()
    assert [r.get("generate", False) for r in requests] == [False, True, False, True, False]
    assert not errors, errors
    page.close()


def personal_iex(browser):
    page = app_page(browser, viewport={"width": 360, "height": 740}, service_workers="block")
    page.set_default_timeout(5000)
    page.add_init_script("""
        window.EventSource = class {
            constructor(url) { window.feed = this; this.url = url }
            close() { this.closed = true }
        }
    """)

    def fixture(route):
        path = urlparse(route.request.url).path
        if path == "/api/stock/AAPL":
            return route.fulfill(json=dict(symbol="AAPL", currency="USD", price=102, name="Exemple",
                                           indicators=[], iex_available=True, comparison_available=True,
                                           quote_source="fmp", market_time=datetime.now(timezone.utc).isoformat()))
        if path == "/api/stock/AAPL/peer":
            return route.fulfill(json=dict(status="ok", symbol="AAPL", price=104, currency="USD",
                                           source="twelvedata", market_time=datetime.now(timezone.utc).isoformat()))
        if path == "/api/history/AAPL":
            return route.fulfill(json=dict(symbol="AAPL", source="fmp", points=[
                ["2026-01-02", 98, 99, 97, 98, 10], ["2026-01-03", 101, 103, 100, 102, 10]]))
        if path == "/api/fx":
            return route.fulfill(json=dict(rate=.9, date="2026-01-03", stale=False))
        if path == "/api/portfolio/holding/AAPL":
            return route.fulfill(json=dict(symbol="AAPL", lots=[], alerts=[], markers=[]))
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.get_by_label("Saisis ton code").fill("test")
    page.get_by_role("button", name="Entrer").click()
    page.locator("nav").get_by_text("Recherche").click()
    page.get_by_label("Symbole boursier").fill("AAPL")
    page.get_by_role("button", name="Voir", exact=True).click()
    start = page.get_by_role("button", name="Suivre sur IEX pendant 5 min")
    start.wait_for()
    page.locator("summary").filter(has_text="Twelve Data / FMP").filter(has_text="Écart à vérifier").wait_for()
    assert page.evaluate("!window.feed")
    start.click()
    page.wait_for_function("window.feed?.url === '/api/iex/AAPL'")
    page.evaluate("""feed.onmessage({data: JSON.stringify({state:'trade', price:123.45, time:Date.now()/1000})})""")
    panel = page.locator('section[aria-label="Alpaca IEX"]')
    panel.locator("strong").wait_for()
    assert "123" in panel.inner_text()
    panel.locator("summary").filter(has_text="Alpaca IEX / FMP").wait_for()
    page.get_by_role("button", name="Arrêter le suivi IEX").click()
    page.wait_for_function("window.feed.closed")
    assert not panel.locator("strong").count()
    page.close()


def chart_alerts(browser, width):
    page = app_page(browser, viewport={"width": width, "height": 740}, has_touch=True, service_workers="block")
    page.set_default_timeout(5000)
    writes, checks, errors, history = [], [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    base = dict(currency="USD", direction="above", recurring=True, daily=False)
    alerts = [dict(base, id="a", threshold=100), dict(base, id="b", threshold=99, triggered_at=1),
              dict(base, id="c", threshold=101, triggered_at=1, recurring=False),
              dict(base, id="d", threshold=2, daily=True)]

    def fixture(route):
        req = route.request
        path = urlparse(req.url).path
        if path == "/api/stock/AAPL":
            return route.fulfill(json=dict(symbol="AAPL", currency="USD", price=102, name="Exemple", indicators=[]))
        if path == "/api/fx":
            return route.fulfill(json=dict(rate=.9, date="2026-01-03", stale=False))
        if path == "/api/history/AAPL":
            history.append(path)
            return route.fulfill(json=dict(symbol="AAPL", source="fmp", points=[
                ["2026-01-02", 98, 99, 97, 98, 10], ["2026-01-03", 101, 103, 100, 102, 10]]))
        if path == "/api/portfolio/holding/AAPL":
            return route.fulfill(json=dict(symbol="AAPL", lots=[], alerts=alerts, markers=[]))
        if path.startswith("/api/alerts") and req.method != "GET":
            if path not in ("/api/alerts/a/threshold", "/api/alerts"):
                checks.append(path)
                return route.fulfill(json={})
            data = req.post_data_json
            writes.append((req.method, path, data))
            if len(writes) == 1:
                return route.abort()
            if req.method == "PATCH":
                alerts[0]["threshold"] = data["threshold"]
            else:
                alerts.append(dict(data, id="new"))
            return route.fulfill(json={"id": "a" if req.method == "PATCH" else "new"})
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.get_by_label("Saisis ton code").fill("test")
    page.get_by_role("button", name="Entrer").click()
    page.locator("nav").get_by_text("Recherche").click()
    page.get_by_label("Symbole boursier").fill("AAPL")
    page.get_by_role("button", name="Voir", exact=True).click()
    line = page.locator(".alert-line.armed")
    line.wait_for(state="attached")
    assert line.evaluate("el => el.getTotalLength() > 0 && getComputedStyle(el).stroke !== 'none'")
    assert page.locator(".alert-line").count() == 3
    page.get_by_role("button", name="Graphique interactif", exact=True).tap()
    page.locator(".interactive-plot canvas").first.wait_for()
    panel = page.locator(".chart-alerts")
    move = panel.get_by_role("button", name="Déplacer")
    move.wait_for()
    assert move.count() == 1 and "Désactivée" in panel.inner_text() and "Déclenchée" in panel.inner_text()
    move.tap()
    field = panel.get_by_label("Seuil en USD")
    picker = page.locator(".threshold-picker")
    picker.tap(position={"x": 40, "y": 45})
    assert 100 < float(field.input_value()) < 104
    first = field.input_value()
    box = picker.bounding_box()
    page.mouse.move(box["x"] + 40, box["y"] + 45)
    page.mouse.down()
    page.mouse.move(box["x"] + 40, box["y"] + 125, steps=4)
    page.mouse.up()
    assert float(field.input_value()) < float(first)
    panel.get_by_text("Vérifier le seuil").click()
    page.get_by_role("dialog", name="Confirmer le déplacement").get_by_text("Annuler").click()
    panel.get_by_text("Annuler").click()
    assert not writes
    for attempt in range(2):
        move.click()
        field.fill("101.5")
        panel.get_by_text("Sur le graphique · 91,35 EUR").wait_for()
        panel.get_by_text("Vérifier le seuil").click()
        assert len(writes) == attempt
        page.get_by_text("Enregistrer le seuil").click()
        if not attempt:
            panel.get_by_text("Recharger les alertes", exact=True).click()
    panel.get_by_text("Seuil modifié.").wait_for()
    assert writes[-1] == ("PATCH", "/api/alerts/a/threshold", dict(base, previous=100, threshold=101.5, symbol="AAPL"))
    page.locator(".interactive-plot").press("End")
    panel.get_by_text("Alerte à la clôture sélectionnée").click()
    assert float(field.input_value()) == 102
    panel.get_by_text("Vérifier le seuil").click()
    page.get_by_text("Enregistrer le seuil").click()
    panel.get_by_text("Alerte créée.").wait_for()
    assert writes[-1] == ("POST", "/api/alerts", dict(base, threshold=102, recurring=False, symbol="AAPL"))
    assert len(history) == 1 and len(writes) == 3 and not checks and not errors, (checks, errors)
    assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.close()


def interactive_chart(browser, width, offline=False):
    page = app_page(browser, viewport={"width": width, "height": 740}, has_touch=True, service_workers="block")
    page.set_default_timeout(5000)
    calls, errors, library = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: library.append(r.url) if "lightweight-charts" in r.url else None)
    if offline:
        page.route("**/assets/lightweight-charts*.js", lambda r: r.abort())

    def fixture(route):
        if "/api/history/" in route.request.url:
            calls.append(route.request.url)
            points = [[str(date(2025, 1, 1) + timedelta(days=i)), 98+i, 102+i, 97+i, 100+i,
                       1000+i if i else None] for i in range(90)]
            return route.fulfill(json=dict(symbol="MC.PA", source="fmp", points=points))
        if "/api/portfolio/holding/" in route.request.url:
            return route.fulfill(json=dict(symbol="MC.PA", lots=[], alerts=[],
                markers=[dict(kind="BUY", day="2025-01-01"), dict(kind="DIVIDEND", day="2025-03-31")]))
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.get_by_label("Saisis ton code").fill("test")
    page.get_by_role("button", name="Entrer").click()
    page.locator("nav").get_by_text("Recherche").click()
    page.get_by_label("Symbole boursier").fill("MC.PA")
    page.get_by_role("button", name="Voir", exact=True).click()
    page.get_by_role("button", name="Charger le graphique").click()
    page.locator(".periods").get_by_text("Tout", exact=True).click()
    classic = page.get_by_role("slider", name="Graphique du cours de MC.PA")
    classic.press("End")
    assert "189,00" in classic.get_attribute("aria-valuetext") and not library
    page.get_by_role("button", name="Graphique interactif", exact=True).tap()
    if offline:
        page.get_by_text("Vue interactive indisponible", exact=False).wait_for()
        assert classic.is_visible() and len(calls) == 1
        page.close()
        return
    chart = page.locator(".interactive-plot")
    chart.locator("canvas").first.wait_for()
    detail = page.locator(".session-detail")
    chart.press("End")
    assert "C 189,00" in detail.inner_text(), detail.inner_text()
    detail.get_by_text("Dividende · 2025-03-31").wait_for()
    chart.press("Home")
    assert "Achat · 2025-01-01" in detail.inner_text() and "Volume · —" in detail.inner_text()
    chart.press("ArrowRight")
    assert "C 101,00" in detail.inner_text()
    page.get_by_text("Options du graphique").click()
    for label in ("Chandeliers", "Moyennes mobiles", "RSI 14"):
        page.get_by_role("button", name=label).click()
    chart.press("End")
    assert "MM50 164,50" in detail.inner_text(), (detail.inner_text(), errors)
    assert "RSI 14 · 100,0" in detail.inner_text()
    page.get_by_role("button", name="Zoom avant").tap()
    chart.tap(position={"x": 44, "y": 120})
    page.wait_for_function("document.querySelector('.interactive-plot').getAttribute('aria-valuenow') !== '90'")
    page.get_by_role("button", name="Zoom arrière").click()
    page.get_by_role("button", name="Recadrer").click()
    with page.expect_download() as download:
        page.get_by_role("button", name="PNG").click()
    assert download.value.path().read_bytes().startswith(b"\x89PNG")
    assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth"), width
    page.get_by_text("Revenir au graphique classique").click()
    assert classic.is_visible() and len(calls) == 1 and len(library) == 1 and not errors, errors
    page.close()


def backtesting(browser, width):
    page = app_page(browser, viewport={"width": width, "height": 740}, service_workers="block")
    page.set_default_timeout(5000)
    calls = []

    def fixture(route):
        if "/api/history/" in route.request.url:
            calls.append(route.request.url)
            points = [[str(date(2025, 1, 1) + timedelta(days=i)), *([100 + i] * 4), 10] for i in range(90)]
            return route.fulfill(json=dict(symbol="MC.PA", source="fmp", points=points))
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.get_by_label("Saisis ton code").fill("test")
    page.get_by_role("button", name="Entrer").click()
    page.locator("nav").get_by_text("Recherche").click()
    page.get_by_label("Symbole boursier").fill("MC.PA")
    page.get_by_role("button", name="Voir", exact=True).click()
    page.get_by_role("button", name="Charger le graphique").click()
    cone = page.locator(".probability-cone")
    cone.get_by_text("Cône de probabilité").press("Enter")
    cone.get_by_role("img").wait_for()
    assert cone.locator("dd").count() == 5
    for horizon in (5, 21, 63):
        cone.get_by_role("button", name=f"J+{horizon}", exact=True).click()
        cone.get_by_text(f"À {horizon} séances · EUR").wait_for()
        assert cone.locator("dd").nth(2).inner_text() == "189,00"
    cone.get_by_text("Vérification historique à 63 séances").click()
    cone.get_by_text("Aucune période complète", exact=False).wait_for()
    assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth"), width
    cone.get_by_text("Cône de probabilité").press("Enter")
    panel = page.locator(".backtest")
    panel.get_by_text("Backtesting de stratégies").press("Enter")
    panel.get_by_role("table").wait_for()
    panel.get_by_label("Période simulée").select_option("63")
    panel.get_by_text("Historique insuffisant", exact=False).wait_for()
    panel.get_by_role("combobox", name="Stratégie").select_option("momentum")
    panel.get_by_label("Capital virtuel").fill("1272")
    panel.get_by_label("Frais par ordre").fill("2")
    assert panel.locator("tbody tr").first.locator("td").first.inner_text().replace("\u202f", "") == "1890,00"
    panel.get_by_text("Journal · Momentum", exact=False).click()
    panel.get_by_text("Signal du 2025-01-27 · Variation", exact=False).wait_for()
    assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth"), width
    assert len(calls) == 1
    page.close()


def check(browser, width):
    page = app_page(browser, viewport={"width": width, "height": 740}, service_workers="block")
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
    page.get_by_label("Source et période du graphique").click()
    page.get_by_text("2 séances ·", exact=False).wait_for()
    page.keyboard.press("Escape")
    chart = page.get_by_role("slider", name="Graphique du cours de MC.PA")
    chart.press("Home")
    assert chart.get_attribute("aria-valuenow") == "1"
    chart.press("ArrowRight")
    assert chart.get_attribute("aria-valuenow") == "2"
    page.get_by_role("button", name="Séance précédente").click()
    assert chart.get_attribute("aria-valuenow") == "1"
    assert "Clôture" in page.locator(".session-value").inner_text()
    page.get_by_role("button", name="Séance suivante").click()
    assert chart.get_attribute("aria-valuenow") == "2"
    assert "2 séances" not in page.locator(".session-value").inner_text()
    page.get_by_role("button", name="Revenir à la variation sur la période").click()
    assert "2 séances" in page.locator(".session-value").inner_text()
    assert "12,00" in page.locator(".price-band").inner_text()
    page.get_by_text("Options du graphique").click()
    page.get_by_role("button", name="Chandeliers").click()
    page.get_by_text("Options du graphique").click()
    page.get_by_text("Analyse quantitative", exact=True).click()
    panel = page.locator(".quantitative")
    panel.get_by_text("Momentum des cours").wait_for()
    assert "2 clôtures" in panel.inner_text()
    page.get_by_text("Cône de probabilité").click()
    page.locator(".probability-cone").get_by_text("Il faut au moins 64", exact=False).wait_for()
    page.get_by_text("Cône de probabilité").click()
    assert panel.get_by_text("—", exact=True).count() == 12
    assert len(history) == 1
    assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth"), width
    page.get_by_text("Analyse quantitative", exact=True).click()
    results_calls = []
    page.on("request", lambda r: results_calls.append(r.url) if "/api/results/" in r.url else None)
    page.get_by_role("button", name="Résultats", exact=True).click()
    page.locator(".portfolio-item").first.get_by_text("Chiffre d’affaires", exact=True).wait_for()
    metric = page.get_by_label("Mesure affichée")
    metric.select_option("margin")
    bars = page.locator(".statement-bars button")
    assert bars.count() == 8 and bars.nth(5).is_disabled()
    assert "15,00 %" in page.locator(".statement-value").inner_text()
    assert "+5,00 pt" in page.locator(".portfolio-item").first.inner_text()
    bars.last.press("Home")
    assert "-5,00 %" in page.locator(".statement-value").inner_text()
    bars.first.press("End")
    bars.last.press("ArrowLeft")
    bars.nth(6).press("ArrowLeft")
    assert bars.nth(4).get_attribute("aria-pressed") == "true"
    metric.select_option("netIncome")
    bars.first.click()
    assert "31/12/2024" in page.locator(".statement-value").inner_text()
    assert len(results_calls) == 1
    assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth"), width
    page.get_by_role("button", name="Indicateurs", exact=True).click()
    page.get_by_text("Aucun indicateur", exact=False).wait_for()
    page.get_by_role("button", name="Aperçu", exact=True).click()
    assert chart.is_visible()
    assert len(history) == 1
    assert page.get_by_role("button", name="5A", exact=True).count() == 0
    assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth"), width
    page.get_by_label("Fermer").click()
    assert not page.get_by_role("button", name="Comparer MC.PA").count()
    page.get_by_role("button", name="Comparer", exact=True).click()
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


def visual(page, screen, theme):
    """Contrôler le rendu stabilisé et conserver les références sur demande."""
    page.evaluate("document.fonts.ready")
    page.mouse.move(0, 0)
    page.evaluate("window.scrollTo(0, 0)")
    key = f"{page.viewport_size['width']}-{theme}-{screen}"
    if folder := os.getenv("VISUAL_DIR"):
        Path(folder).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=Path(folder) / f"{key}.png", full_page=screen != "fiche",
                        animations="disabled")
    issues = page.evaluate("""() => {
        const errors = []
        const root = document.querySelector('dialog[open]') || document
        if (document.documentElement.scrollWidth > innerWidth) errors.push('page trop large')
        for (const e of root.querySelectorAll('.sheet, .card, .watch .row')) {
            if (e.scrollWidth > e.clientWidth + 1) errors.push(e.className + ' déborde')
        }
        for (const e of root.querySelectorAll('button, a[href], input, select, summary, textarea, [role=button]')) {
            if (!e.checkVisibility()) continue
            const {width, height} = e.getBoundingClientRect()
            if (width < 44 || height < 44)
                errors.push([e.ariaLabel || e.innerText.slice(0, 30) || e.tagName, width, height])
        }
        for (const e of root.querySelectorAll('.watch .big')) {
            if (e.offsetHeight > 1.6 * parseFloat(getComputedStyle(e).fontSize))
                errors.push('prix sur plusieurs lignes')
        }

        // Luminance relative WCAG sur les aplats des textes principaux.
        const rgb = color => color.match(/[0-9.]+/g).map(Number)
        const luminance = c => {
            const [r,g,b] = c.map(v => v/255 <= 0.04045 ? v/3294.6 : ((v/255+0.055)/1.055)**2.4)
            return 0.2126*r + 0.7152*g + 0.0722*b
        }
        for (const e of root.querySelectorAll('h1,h2,.muted,.row-title,.row-sub,.price,.btn.primary,.nav-item,.seg button')) {
            if (!e.checkVisibility() || e.disabled || !e.innerText.trim()) continue
            let bg
            for (let a = e; a; a = a.parentElement) {
                bg = rgb(getComputedStyle(a).backgroundColor)
                if (bg.length === 3) break
            }
            const style = getComputedStyle(e)
            const [lo, hi] = [luminance(bg), luminance(rgb(style.color))].sort((a,b) => a-b)
            const size = parseFloat(style.fontSize)
            const large = size >= 24 || (size >= 18.67 && Number(style.fontWeight) >= 700)
            const ratio = (hi + .05)/(lo + .05)
            if (ratio < (large ? 3 : 4.5)) errors.push([e.innerText.slice(0,30), ratio])
        }
        return errors
    }""")
    assert not issues, (key, issues)


def check_first_position(page):
    bottom = page.viewport_size["height"]
    if page.viewport_size["width"] < 900:
        bottom = min(bottom, page.locator("nav").bounding_box()["y"])
    pos = page.locator(".positions .row").first.bounding_box()
    assert pos["y"] >= 0 and pos["y"] + pos["height"] <= bottom, (pos, bottom)


def references(browser, width, height, theme):
    page = app_page(browser, viewport={"width": width, "height": height}, service_workers="block",
                            color_scheme="dark" if width < 768 else "light", reduced_motion="reduce")
    page.set_default_timeout(5000)
    page.add_init_script(f"localStorage.setItem('xtb_theme','{theme}')")
    page.route("**/api/**", api)
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.get_by_label("Saisis ton code").wait_for()
    visual(page, "connexion", theme)
    page.route("**/api/**", dashboard_fixture(page, visual_mode=True))
    page.get_by_label("Saisis ton code").fill("test")
    page.get_by_role("button", name="Entrer").click()
    page.locator(".news-title").wait_for()
    page.locator(".watch .row").first.wait_for()
    visual(page, "accueil", theme)
    page.locator(".watch").get_by_text("MC.PA", exact=True).click()
    page.get_by_text("Charger le graphique").click()
    chart = page.get_by_role("slider")
    chart.wait_for()
    sheet = page.locator(".stock-sheet")
    page.get_by_text("Alerte ≥ 650 EUR").wait_for()
    assert sheet.evaluate("node => node.scrollTop") == 0
    assert sheet.locator(".price").bounding_box()["y"] < chart.bounding_box()["y"]
    assert chart.bounding_box()["y"] + chart.bounding_box()["height"] <= height
    assert sheet.locator(".periods").bounding_box()["y"] >= chart.bounding_box()["y"] + chart.bounding_box()["height"] - 1
    assert width < 1000 or sheet.bounding_box()["width"] == 720
    visual(page, "fiche", theme)
    page.keyboard.press("Escape")
    for tab, screen in [("Recherche", "recherche"), ("Portefeuille", "portefeuille"),
                        ("Paramètres", "parametres")]:
        page.locator("nav").get_by_text(tab).click()
        if screen == "portefeuille":
            page.locator(".ring").wait_for()
            check_first_position(page)
            if width == 320 and theme == "dark":
                # La largeur du titre varie entre les polices système et celles de la CI.
                for font in ("Arial", "DejaVu Sans"):
                    style = page.add_style_tag(content=f'body {{font-family: "{font}", sans-serif}}')
                    check_first_position(page)
                    style.evaluate("node => node.remove()")
        if screen == "recherche":
            page.get_by_role("button", name="Technologie").wait_for()
            page.locator(".search-results").get_by_text("LVMH").wait_for()
            # Même les secteurs de plus de cent actions gardent leur compteur sur une ligne.
            counter = page.get_by_role("button", name="Consommation discrétionnaire").locator(".sector-count")
            assert counter.evaluate("""el => {
                const previous = el.textContent
                el.textContent = '149'
                const fits = el.offsetHeight <= parseFloat(getComputedStyle(el).lineHeight) + 1
                    && el.parentNode.scrollWidth <= el.parentNode.clientWidth
                el.textContent = previous
                return fits
            }""")
        if screen == "parametres":
            page.locator(".settings .skeleton").wait_for(state="detached")
            assert not page.get_by_text("Autorise les notifications", exact=False).count()
            if width == 390:
                logout = page.get_by_role("button", name="Se déconnecter").bounding_box()
                assert logout["y"] + logout["height"] <= page.locator("nav").bounding_box()["y"]
        visual(page, screen, theme)
        if screen == "parametres":
            page.locator("summary").filter(has_text="Avancé").click()
            page.get_by_text("Quotas du jour").wait_for()
            page.get_by_text("5 / 40", exact=True).wait_for()
            visual(page, "avance", theme)
    page.close()


def large_catalog(browser, width):
    """Un catalogue paginé reste consultable sans nouvelle lecture de cours."""
    page = app_page(browser, viewport={"width": width, "height": 800}, service_workers="block")
    page.set_default_timeout(5000)
    page.route("**/api/**", dashboard_fixture(page))
    # Deux actions sont aussi présentes dans la sélection financière de la fixture.
    items = [dict(symbol=s, name=name, kind="Action", place="États-Unis", catalog_sector="Technology")
             for s, name in [("AAPL", "Apple"), ("MSFT", "Microsoft")]]
    items += [dict(symbol=f"TEST{i}.PA", name=f"Société {i}", kind="Action", place="Paris",
                   catalog_sector="Industrials") for i in range(1, 998)]
    items.append(dict(symbol="MERY.PA", name="Mercialys", kind="Action", place="Paris",
                      isin="FR0010241638", catalog_sector="Real Estate"))
    page.route("**/api/catalog", lambda route: route.fulfill(json={"items": items}))
    requests = []
    page.on("request", lambda r: requests.append(urlparse(r.url).path) if "/api/" in r.url else None)
    page.goto(f"http://127.0.0.1:{server.server_port}/?tab=search")
    page.get_by_text("1 000 titres", exact=True).wait_for()
    initial = requests.copy()
    pager = page.get_by_label("Plage de titres")
    rows = page.locator(".search-results .row")
    assert rows.count() == 20 and pager.locator("option").count() == 50
    pager.select_option("49")
    assert "TEST997.PA" in rows.last.inner_text()
    bottom = page.get_by_role("group", name="Fin des résultats")
    assert bottom.get_by_label("Page suivante").is_disabled()
    bottom.get_by_label("Page précédente").click()
    assert pager.input_value() == "48" and "TEST977.PA" in rows.last.inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.get_by_role("button", name="Filtrer").click()
    page.get_by_label("Place de cotation").select_option("Paris")
    page.get_by_role("button", name="Appliquer").click()
    assert pager.input_value() == "0" and "Mercialys" in rows.first.inner_text()
    pager.select_option("49")
    assert rows.count() == 18
    entry = page.get_by_role("searchbox")
    entry.fill("FR00 1024 1638")
    assert rows.count() == 1 and "MERY.PA" in rows.first.inner_text() and not pager.count()
    entry.fill("")
    assert pager.input_value() == "0"
    assert initial == requests and requests.count("/api/catalog") == 1
    assert not any(path.startswith(("/api/stock/", "/api/history/")) for path in requests)
    page.close()


def market_search(browser, width):
    """Sélection explicite, compteurs, changement de filtre sans appel de marché."""
    page = app_page(browser, viewport={"width": width, "height": 800}, service_workers="block")
    page.set_default_timeout(6000)
    errors, posts, reads = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    today = page.evaluate("new Date().toISOString().slice(0,10)")
    future = page.evaluate("Date.now()/1000 + 5000")
    symbols = ["ASML", "MC.PA", "WPEA.PA", "ENB.TO", "SIE.DE", "RUI.PA"]
    items = [dict(symbol=s, name=s, place=place, kind="ETF" if s == "WPEA.PA" else "Action")
             for s, place in zip(symbols, ["États-Unis", "Paris", "Paris", "Toronto", "XETRA", "Paris"])]
    details = {
        "MC.PA": dict(ratios={"netMargin": .12}, presets=["margin"], fiscal_end="2025-12-31", ratios_fresh=False),
        "ASML": dict(quote=dict(price=1234.56, currency="USD", changePercent=-0.5,
                    market_time="2025-01-03", source="fmp", freshness="old"))
    }

    def fixture(route):
        path = urlparse(route.request.url).path
        if path == "/api/auth/check":
            return route.fulfill(json={"ok": True})
        if path == "/api/catalog":
            return route.fulfill(json={"items": items})
        if path == "/api/screener":
            reads.append(route.request.url)
            return route.fulfill(json=dict(items=[], sectors=[], details=details,
                daily_calls=5, daily_budget=40, av_daily_calls=len(posts), av_daily_budget=5,
                session=dict(open=True, closes_at=future)))
        if path == "/api/screener/quotes":
            posts.append(route.request.post_data_json)
            details["WPEA.PA"] = dict(quote=dict(price=6.01, currency="EUR", changePercent=1.5,
                                      market_time=today, freshness="daily", source="alphavantage"))
            return route.fulfill(json=dict(statuses={"WPEA.PA": "ok", "SIE.DE": "quota"}, calls=1))
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}/?tab=search")
    panel = page.locator(".market-panel")
    panel.locator("summary").click()
    assert "1 cotation" in panel.inner_text() and "1 titre avec ratios" in panel.inner_text()
    assert page.get_by_text("Cours à actualiser", exact=False).count() == 1
    assert "Exercice 2025" in page.locator(".search-results").inner_text()
    choices = page.get_by_role("group", name="Cours à charger")
    for s in symbols[:5]:
        choices.get_by_role("button", name=s, exact=True).click()
    assert choices.get_by_role("button", name="RUI.PA").is_disabled()
    for s in ("ASML", "MC.PA", "ENB.TO"):
        choices.get_by_role("button", name=s, exact=True).click()
    assert not posts and len(reads) == 1 and "full=true" in reads[0]
    panel.get_by_role("button", name="Charger les cours (2/5)").click()
    panel.get_by_text("SIE.DE (budget ou quota atteint)", exact=False).wait_for()
    panel.get_by_text("2 cotations", exact=False).wait_for()
    assert posts == [{"symbols": ["WPEA.PA", "SIE.DE"]}]
    visual(page, "cours", "dark")
    page.get_by_role("button", name="Filtrer").click()
    page.get_by_label("Cotation et variation").select_option("up")
    page.get_by_role("button", name="Appliquer").click()
    rows = page.locator(".search-results .row")
    assert rows.count() == 1 and "WPEA.PA" in rows.first.inner_text() and "+1,50" in rows.first.inner_text()
    page.get_by_role("button", name="Dernière variation positive").click()
    page.get_by_role("button", name="Filtrer").click()
    page.get_by_label("Filtre financier").select_option("margin")
    page.get_by_role("button", name="Appliquer").click()
    assert rows.count() == 1 and "MC.PA" in rows.first.inner_text()
    assert len(posts) == 1 and len(reads) == 2 and not errors, errors
    page.close()


def accounts_without_quote(browser, width):
    page = app_page(browser, viewport={"width": width, "height": 740}, has_touch=True, service_workers="block")
    page.set_default_timeout(5000)
    reads, errors = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.clock.install(time=1798556400)
    page.clock.pause_at(1798556405)

    def fixture(route):
        path = urlparse(route.request.url).path
        reads.append(path)
        if path == "/api/auth/check":
            return route.fulfill(json={"ok": True})
        if path == "/api/screener":
            return route.fulfill(json=dict(items=[], sectors=[], details={
                "TEST.PA": dict(annual_rating=dict(year="2025", total=60, coverage=4)),
                "DEMO": dict(annual_rating=dict(year="2025", total=None, coverage=2)),
            }))
        if path == "/api/catalog":
            return route.fulfill(json={"items": [dict(symbol="TEST.PA", name="Exemple", kind="Action",
                                  place="Paris", annual_archive=True),
                                  dict(symbol="DEMO", name="Démo", kind="Action", place="États-Unis",
                                       annual_archive=False, has_archive=True)]})
        if path == "/api/stock/DEMO":
            return route.fulfill(status=403, json={"detail": dict(code="payant", message="Cours indisponible",
                                                                 has_archive=True)})
        if path in ("/api/results/TEST.PA", "/api/results/DEMO"):
            assert parse_qs(urlparse(route.request.url).query) == {"period": ["annual"], "archive": ["true"]}
            sec = path.endswith("/DEMO")
            parts = dict(netMargin=dict(score=80, count=10, beaten=7, tied=2, lower=False),
                         revenueGrowth=dict(score=100, count=5, beaten=5, tied=0, lower=False),
                         liabilitiesRate=dict(score=0, count=5, beaten=0, tied=0, lower=True),
                         operatingRate=dict(score=60, count=5, beaten=3, tied=0, lower=False))
            if sec:
                parts.update(liabilitiesRate=dict(score=None, count=5, reason="missing", lower=True),
                             operatingRate=dict(score=None, count=4, reason="sample", lower=False))
            rating = dict(version="F1", minimum=5, coverage=2 if sec else 4,
                          total=None if sec else 60, parts=parts)
            valuation = dict(blocked="receipt") if sec else dict(
                quote=dict(currency="USD", price=12, market_time="2026-12-29", source="fmp", expires=1798556460),
                asOf=1798556400, minimum=5, peers=[], multiples=None)
            return route.fulfill(json=dict(source="Rapport annuel", earnings=[], valuation=valuation,
                fundamentals=dict(sector="Technologie", minPeers=3, links={}, counts={"roe": 4},
                    medians={"roe": .1825, "netMargin": .12}, rating=rating,
                    periods=[dict(date="2025-12-31", ratios={"roe": .21, "netMargin": .15,
                                  "revenueGrowth": 1, "operatingRate": .25, "liabilitiesRate": None if sec else .81},
                                  amounts={"assets": 80000000, "operating": 5000000, "investing": -2000000,
                                           "financing": -1000000, "freeCash": 4000000}),
                             dict(date="2024-12-31", ratios={}, amounts={"assets": 73000000, "operating": 0})],
                    peers=[dict(symbol="PEER", name="Société comparable au nom long", date="2025-09",
                                ratios={"roe": -.0525, "netMargin": .1})]),
                archive=dict(url="https://example.org/report.zip", note="", month_precision=sec,
                             provider="sec" if sec else "amf", automatic=True, checked="2026-07-14",
                             filed="2026-02-13" if sec else "2026-03-26"), rows=[
                    dict(date="2025-12-31", period="FY", currency="USD", revenue=20000000, netIncome=3000000, eps=1),
                    dict(date="2024-12-31", period="FY", currency="USD", revenue=10000000, netIncome=1000000, eps=.5)]))
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}/?tab=search")
    page.locator("summary").filter(has_text="Comptes annuels").click()
    menu = page.locator(".report-menu")
    order = menu.get_by_label("Notes fondamentales")
    order.select_option("partial")
    assert menu.locator(".chip").count() == 1 and "2/4 critères" in menu.inner_text()
    order.select_option("rated")
    assert menu.locator(".chip").count() == 1 and "60/100" in menu.inner_text()
    assert menu.evaluate("el => el.scrollWidth <= el.clientWidth")
    trigger = menu.get_by_role("button", name="Exemple TEST.PA")
    trigger.click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Mesure affichée").select_option("margin")
    assert "15,00 %" in dialog.locator(".statement-value").inner_text()
    assert dialog.get_by_role("link").get_attribute("href") == "https://example.org/report.zip"
    assert "Télécharger le rapport AMF (ZIP)" in dialog.inner_text()
    assert "Dépôt AMF du 26/03/2026" in dialog.inner_text()
    assert "Dernier contrôle le 14/07/2026" in dialog.inner_text()
    assert "31/12/2025" in dialog.inner_text()
    assert not dialog.get_by_text("Trimestres", exact=True).count()
    panel = dialog.get_by_role("region", name="Analyse fondamentale")
    assert "18,25 %" in panel.inner_text() and "4 sociétés" in panel.inner_text()
    rating = panel.get_by_role("region", name="Note fondamentale")
    assert "60" in rating.locator(".rating-ring").inner_text() and rating.get_by_text("0/100", exact=True).is_visible()
    rating.locator("summary").filter(has_text="Rentabilité").click()
    assert "15,00 %" in rating.inner_text() and "12,00 %" in rating.inner_text()
    assert "7 ont un ratio plus faible" in rating.inner_text() and "2 sociétés sont à égalité" in rating.inner_text()
    rating.locator("summary").filter(has_text="Endettement").click()
    assert "plus faible améliore la note" in rating.inner_text()
    assert rating.evaluate("el => el.scrollWidth <= el.clientWidth")
    rating.get_by_role("button", name="Calcul de la note fondamentale").click()
    page.get_by_role("heading", name="Rang dans le secteur").wait_for()
    page.keyboard.press("Escape")
    value = panel.get_by_role("region", name="Juste valeur")
    central = value.locator(".value-list > div").nth(1)
    assert "PER d’exemple" in value.inner_text() and "Cours · 12,00" in value.inner_text()
    assert "15,00" in central.inner_text() and "Marge +20,00 %" in central.inner_text()
    value.get_by_role("button", name="Calcul de la juste valeur").click()
    page.get_by_role("heading", name="Choix des PER").wait_for()
    page.keyboard.press("Escape")
    value.locator("summary").press("Enter")
    value.get_by_label("PER central").fill("25")
    value.get_by_text("Saisis trois PER", exact=False).wait_for()
    assert not central.count()
    value.get_by_label("PER central").fill("16,5")
    value.get_by_label("Marge de sécurité (%)").fill("10")
    value.get_by_label("Prix simulé (USD)").fill("13,2")
    assert "PER personnalisés" in value.inner_text() and "Prix simulé · 13,20" in value.inner_text()
    assert "Seuil · 14,85" in central.inner_text() and "Marge +20,00 %" in central.inner_text()
    assert value.evaluate("el => el.scrollWidth <= el.clientWidth")
    value.get_by_role("button", name="Réinitialiser les hypothèses").click()
    assert "Cours · 12,00" in value.inner_text()
    page.clock.fast_forward(60000)
    value.get_by_text("Aucun cours récent", exact=False).wait_for()
    assert "Marge" not in central.inner_text() and not value.locator(".value-scale b").count()
    assert "Seuil · 12,00" in central.inner_text()
    value.get_by_label("Prix simulé (USD)").fill("18")
    assert "Marge -20,00 %" in central.inner_text()
    panel.get_by_label("Comparer avec").select_option("PEER")
    assert "12,00 %" in rating.inner_text() and "60" in rating.locator(".rating-ring").inner_text()
    assert "-5,25 %" in panel.inner_text() and "09/2025" in panel.inner_text()
    for tab in ("Bilan", "Flux", "Secteur"):
        panel.get_by_role("button", name=tab, exact=True).click()
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth")
        if tab == "Bilan":
            assert "Total de l’actif" in panel.inner_text() and "Emprunts nets" in panel.inner_text()
        if tab == "Flux":
            assert "Flux disponible simplifié" in panel.inner_text()
            assert panel.locator(".flow-scale").count() == 4
    assert "-5,25 %" in panel.inner_text()
    panel.get_by_role("button", name="Calcul des ratios et des flux").click()
    page.get_by_role("heading", name="Rentabilité", exact=True).wait_for()
    page.keyboard.press("Escape")
    assert reads.count("/api/results/TEST.PA") == 1
    assert dialog.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth")
    assert not any(path.startswith(("/api/stock/", "/api/fx", "/api/history/")) for path in reads)
    page.keyboard.press("Escape")
    assert trigger.evaluate("el => document.activeElement === el")
    page.get_by_role("searchbox").fill("DEMO")
    assert page.locator(".report-menu").evaluate("el => el.open")
    assert page.locator(".report-menu .chip").count() == 1
    page.locator(".search-results .row").click()
    dialog.get_by_role("button", name="Consulter les comptes annuels sans cours").click()
    dialog.get_by_text("Dépôt SEC du 13/02/2026", exact=False).wait_for()
    assert "clos en 12/2025" in dialog.locator(".statement-value").inner_text()
    assert "31/12/2025" not in dialog.inner_text()
    assert "Juste valeur indisponible" in value.inner_text() and not value.locator("input").count()
    assert "Note globale indisponible" in rating.inner_text() and not rating.locator(".rating-ring").count()
    for title in ("Endettement", "Trésorerie"):
        rating.locator("summary").filter(has_text=title).click()
    assert "ne permettent pas de calculer" in rating.inner_text() and "4 sur 5" in rating.inner_text()
    assert reads.count("/api/stock/DEMO") == reads.count("/api/results/DEMO") == 1
    assert not any(path.startswith(("/api/fx", "/api/history/")) for path in reads)
    assert not errors, errors
    page.close()


def interactions(browser):
    """Régressions reproduites à 320 px avec la fiche et le portefeuille dépliés."""
    page = app_page(browser, viewport={"width": 320, "height": 568}, has_touch=True,
                            service_workers="block", reduced_motion="reduce")
    page.set_default_timeout(5000)
    page.route("**/api/**", dashboard_fixture(page, visual_mode=True))
    page.route("**/api/fx?*", lambda r: r.fulfill(json={"rate": 1.15, "date": "2026-01-03"}))
    calls = []

    def history(route):
        calls.append(route.request.url)
        levels = [12345678.89, 13456789.12] if len(calls) == 1 else [0.000012, 0.000016]
        points = [[f"2026-01-0{i}", value, value, value, value, 100]
                  for i, value in enumerate(levels, 1)]
        route.fulfill(json={"symbol": "RUI.PA", "source": "fmp", "points": points})

    page.route("**/api/history/RUI.PA", history)
    page.route("**/api/stock/RUI.PA", lambda r: r.fulfill(json={
        "symbol": "RUI.PA", "currency": "EUR", "price": 12345678.89, "indicators": [],
        "dayLow": 1234567.89, "dayHigh": 12345678.89,
    }))
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.locator("nav").get_by_text("Recherche").click()
    trigger = page.get_by_label("Symbole boursier")
    assert page.get_by_role("searchbox").count() == 1
    page.get_by_role("button", name="Énergie").wait_for()
    reads = []
    page.on("request", lambda r: reads.append(r.url) if "/api/screener" in r.url else None)
    page.get_by_role("button", name="Énergie").click()
    page.locator(".search-results").get_by_text("Rubis", exact=True).wait_for()
    assert page.locator(".search-results .row").count() == 1
    page.get_by_role("button", name="Énergie", exact=True).click()
    page.get_by_role("button", name="Technologie").click()
    page.locator(".search-results").get_by_text("Apple", exact=True).wait_for()
    check_logo(page.locator(".search-results"), "AAPL")
    page.get_by_role("button", name="Filtrer").click()
    page.get_by_label("Actualisés depuis moins de 24 h").check()
    page.get_by_text("Appliquer", exact=True).click()
    assert page.locator(".search-results .row").count() == 1
    page.get_by_role("button", name="Moins de 24 h").click()
    assert not reads
    assert page.locator(".search-results .row").count() == 2
    page.get_by_role("button", name="Filtrer").click()
    page.get_by_role("combobox", name="Secteur", exact=True).select_option("")
    page.get_by_label("Type de titre").select_option("ETF")
    page.get_by_text("Appliquer", exact=True).click()
    page.locator(".search-results").get_by_text("iShares MSCI World").wait_for()
    assert page.locator(".search-results .row").count() == 1
    page.get_by_role("button", name="ETF", exact=True).click()
    trigger.fill("RUI.PA")
    dialog = page.get_by_role("dialog")
    chart = dialog.get_by_role("slider")
    for attempt in (1, 2):
        page.get_by_role("button", name="Voir", exact=True).click()
        chart.wait_for()
        if attempt == 1:
            dialog.get_by_label("Ajouter aux favoris").click()
            dialog.get_by_label("Retirer des favoris").wait_for()
            dialog.get_by_text("$ Dollar").click()
            dialog.get_by_text("Change EUR/USD", exact=False).wait_for()
            dialog.get_by_text("€ Euro").click()
            chart.tap(position={"x": 20, "y": 45})
            assert chart.get_attribute("aria-valuenow") == "1"
        assert chart.count() == 1 and len(calls) == attempt
        labels = chart.locator("text").all_text_contents()[:4]
        assert len(set(labels)) == 4, labels
        assert chart.evaluate("""svg => [...svg.querySelectorAll('text')].every(e => {
            const rect = e.getBoundingClientRect(), box = svg.getBoundingClientRect()
            return rect.left >= box.left - 1 && rect.right <= box.right + 1
        })""")
        assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth")
        page.go_back()
        dialog.wait_for(state="detached")
        assert trigger.input_value() == "RUI.PA"

    page.locator("nav").get_by_text("Portefeuille").click()
    page.get_by_role("button", name="Ajouter", exact=True).click()
    page.get_by_text("Importer des achats CSV").click()
    upload = page.get_by_label("Fichier CSV")
    upload.scroll_into_view_if_needed()
    upload.set_input_files({"name": "incomplet.csv", "mimeType": "text/csv",
                            "buffer": b"date;symbol;quantity;price;currency;fees\n2026-01-01;ABC"})
    error = page.get_by_role("alert")
    error.wait_for()
    assert "Ligne incomplète 2" in error.inner_text()
    page.wait_for_function("""() => {
        const rect = document.querySelector('[role=alert]').getBoundingClientRect()
        const sheet = document.querySelector('.sheet')
        return rect.top >= sheet.querySelector('.sheet-top').getBoundingClientRect().bottom &&
            rect.bottom <= sheet.getBoundingClientRect().bottom
    }""")
    page.close()


def first_visit(browser):
    """Serveur lent, premières actions et chargement à la demande des paramètres."""
    page = app_page(browser, viewport={"width": 390, "height": 844}, service_workers="block",
                            color_scheme="dark", reduced_motion="reduce")
    page.set_default_timeout(6000)
    delayed, calls, errors = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.clock.install()

    def fixture(route):
        path = urlparse(route.request.url).path
        calls.append(path)
        if path == "/api/auth/check":
            if calls.count(path) == 1:
                return delayed.append(route)
            return route.fulfill(json={"ok": True})
        if path == "/api/portfolio":
            return route.fulfill(json=dict(items=[], total=0, complete=True, currency="EUR",
                                           cash=[], balances={}, net_value=0, cash_total=0))
        if path == "/api/quota":
            if calls.count(path) == 1:
                return route.fulfill(status=503, json={"detail": "Compteurs indisponibles"})
            return route.fulfill(json=dict(providers=[
                dict(name="FMP", provider="fmp", used=250, limit=250, exhausted=True,
                     reset_at="2026-01-03T00:00:00+00:00")],
                automated_tasks={
                    "screener": dict(status="deferred", at=1700000000, overdue=True),
                    "valuation": dict(status="ok" if calls.count(path) == 2 else "warning",
                                      counts={"updated": 0}, at=1700000000)}))
        if path == "/api/screener" and "/api/screener/refresh" in calls:
            return route.fulfill(json={"items": [], "sectors": [], "loaded": 11, "universe_size": 77,
                "fresh": 1, "session": {"open": False, "opens_at": 1798468200, "closes_at": 1798491600}})
        if path == "/api/screener/refresh":
            return route.fulfill(json=dict(updated=1, attempted=1, calls=2, warnings=[]))
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.get_by_text("Connexion en cours…").wait_for()
    page.clock.fast_forward(3500)
    page.get_by_text("Le serveur Render se réveille", exact=False).wait_for()
    delayed.pop().fulfill(status=503, json={})
    page.get_by_role("button", name="Réessayer").click()
    page.get_by_text("Ouvrir l’historique").click()
    page.get_by_text("Aucun relevé en EUR", exact=False).wait_for()
    page.get_by_text("Ajouter une position", exact=True).click()
    page.get_by_label("Symbole", exact=True).wait_for()
    page.keyboard.press("Escape")
    page.locator("nav").get_by_text("Accueil").click()
    page.get_by_text("Créer une alerte", exact=True).click()
    page.get_by_role("dialog", name="Ajouter une alerte").wait_for()
    page.keyboard.press("Escape")
    page.locator("nav").get_by_text("Accueil").click()
    page.get_by_text("Rechercher un titre").click()
    page.get_by_role("searchbox").wait_for()
    page.locator("nav").get_by_text("Paramètres").click()
    settings = page.locator(".settings")
    settings.get_by_role("button", name="Clair").click()
    assert page.locator("html").get_attribute("data-theme") == "light"
    settings.get_by_role("button", name="Système").click()
    assert page.locator("html").get_attribute("data-theme") == "dark"
    assert page.evaluate("localStorage.getItem('xtb_theme')") == "system"
    assert "/api/quota" not in calls
    assert not settings.get_by_text("Santé des traitements").is_visible()
    settings.locator("summary").filter(has_text="Avancé").click()
    settings.get_by_text("Compteurs indisponibles").wait_for()
    settings.get_by_text("Actualiser les états et les compteurs").click()
    settings.get_by_text("250 / 250").wait_for()
    settings.get_by_text("Aucun relevé créé.", exact=False).wait_for()
    settings.get_by_text("Reporté au prochain budget UTC", exact=False).wait_for()
    settings.get_by_text("Aucun appel enregistré depuis", exact=False).wait_for()
    settings.get_by_text("Actualiser jusqu’à 5 titres").click()
    settings.get_by_text("1 titre(s) actualisé(s)", exact=False).wait_for()
    settings.get_by_text("250 / 250").wait_for()
    settings.get_by_text("Marché américain fermé").wait_for()
    settings.get_by_text("Aucun relevé global complet.", exact=False).wait_for()
    assert not settings.get_by_text("Aucun relevé créé.", exact=False).count()
    assert settings.get_by_text("Actualiser jusqu’à 5 titres").is_disabled()
    assert settings.get_by_text("11 / 77").is_visible()
    assert "28 décembre" in settings.locator(".market-hours time").inner_text()
    assert calls.count("/api/screener/refresh") == 1 and calls.count("/api/quota") == 3
    settings.locator("summary").filter(has_text="Avancé").click()
    assert not settings.get_by_text("Quotas du jour").is_visible()
    settings.get_by_text("Supprimer des données…").click()
    submit = page.get_by_text("Confirmer la suppression")
    assert submit.is_disabled()
    page.get_by_label("Saisir SUPPRIMER").fill("SUPPRIMER")
    assert submit.is_enabled()
    page.get_by_label("Données à supprimer").select_option("positions")
    assert submit.is_disabled()
    page.get_by_role("button", name="Annuler").click()
    assert "/api/data/delete" not in calls
    assert not errors, errors
    page.close()


def xtb_example():
    """Un classeur minimal à deux lots fictifs, sans dépendance de test externe."""
    from io import BytesIO
    from zipfile import ZipFile

    rows = [
        ["Position", "Symbol", "Type", "Volume", "Open time", "Open price", "Commission"],
        ["100", "MC.FR", "Buy", "1", "2026-01-02", "600", "0"],
        ["101", "RUI.FR", "Buy", "2", "2026-01-03", "30", "1"],
    ]
    content = BytesIO()
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with ZipFile(content, "w") as archive:
        archive.writestr("xl/workbook.xml", f'<workbook xmlns:r="{rel}"><sheets>'
                         '<sheet name="Open Positions" sheetId="1" r:id="rId1"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", f'<Relationships><Relationship Id="rId1" '
                         f'Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        sheet = ""
        for i, row in enumerate(rows, 1):
            cells = "".join(f'<c r="{col}{i}" t="inlineStr"><is><t>{v}</t></is></c>'
                            for col, v in zip("ABCDEFG", row))
            sheet += f'<row r="{i}">{cells}</row>'
        archive.writestr("xl/worksheets/sheet1.xml", f'<worksheet><sheetData>{sheet}</sheetData></worksheet>')
    return content.getvalue()


def confirmations(browser):
    """Annuler doit préserver le panneau et la saisie sans aucune écriture."""
    page = app_page(browser, viewport={"width": 320, "height": 568}, service_workers="block", reduced_motion="reduce")
    page.set_default_timeout(5000)
    errors, writes = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/api/**", dashboard_fixture(page, visual_mode=True))

    def capture(route):
        req = route.request
        if req.method == "GET":
            return route.fallback()
        writes.append((req.method, urlparse(req.url).path, req.post_data_json))
        return route.fulfill(json={"imported": 1, "skipped": 0, "created": 1, "sold": 0})

    page.route("**/api/**", capture)
    page.goto(f"http://127.0.0.1:{server.server_port}/?tab=portfolio")
    confirm = page.locator(".confirmation")
    lot = page.locator(".positions .row").filter(has_text="MC.PA")
    lot.click()
    delete = page.get_by_role("button", name="Supprimer", exact=True)
    delete.click()
    confirm.get_by_text("Supprimer le lot MC.PA ?").wait_for()
    assert "Principal" in confirm.inner_text()
    assert confirm.evaluate("el => el.scrollWidth <= el.clientWidth")
    page.keyboard.press("Escape")
    confirm.wait_for(state="detached")
    assert delete.evaluate("el => el === document.activeElement")
    page.get_by_text("Opérations (1)").click()
    page.get_by_text("Retirer", exact=True).click()
    assert "Dividende" in confirm.inner_text() and "MC.PA" in confirm.inner_text()
    confirm.get_by_text("Annuler").click()
    assert not writes
    page.get_by_text("Retirer", exact=True).click()
    confirm.get_by_text("Retirer", exact=True).click()
    page.locator("dialog").wait_for(state="detached")
    assert writes == [("DELETE", "/api/positions/0/movements/0", None)]

    lot.click()
    delete.click()
    confirm.get_by_text("Supprimer", exact=True).click()
    page.get_by_text("Lot MC.PA supprimé.").wait_for()
    assert writes[-1][:2] == ("DELETE", "/api/positions/0")
    page.get_by_role("button", name="Alertes", exact=True).click()
    delete.click()
    assert "MC.PA ≥ 650 EUR" in confirm.inner_text()
    confirm.get_by_text("Supprimer", exact=True).click()
    page.get_by_text("Alerte MC.PA supprimée.").wait_for()
    assert writes[-1][:2] == ("DELETE", "/api/alerts/1")
    page.get_by_role("button", name="Activité").click()
    page.get_by_role("button", name="Liquidités").click()
    delete.click()
    assert "Solde initial" in confirm.inner_text() and "100,00" in confirm.inner_text()
    confirm.get_by_text("Supprimer", exact=True).click()
    page.locator("dialog").wait_for(state="detached")
    assert writes[-1][:2] == ("DELETE", "/api/cash/1")

    add = page.get_by_role("button", name="Ajouter", exact=True)
    add.click()
    page.get_by_text("Importer des achats CSV").click()
    upload = page.get_by_label("Fichier CSV")
    target = page.get_by_label("Portefeuille de destination")
    target.select_option("")
    assert upload.is_disabled()
    page.get_by_label("Nom du portefeuille").fill(" PEA   Monde ")
    csv = {"name": "achats.csv", "mimeType": "text/csv",
           "buffer": b"date;symbol;quantity;price;currency;fees\n2026-01-01;ABC;2;1,5;EUR;0"}
    upload.set_input_files(csv)
    confirm.get_by_text("achats.csv").wait_for()
    assert "ABC" in confirm.inner_text() and "PEA Monde" in confirm.inner_text()
    assert "2 × 1,5 EUR" in confirm.inner_text()
    assert confirm.evaluate("el => el.scrollWidth <= el.clientWidth")
    confirm.get_by_text("Annuler").click()
    assert len(writes) == 4
    upload.set_input_files(csv)
    confirm.get_by_text("Importer", exact=True).click()
    page.get_by_text("1 achat(s) importé(s)", exact=False).wait_for()
    assert writes[-1][:2] == ("POST", "/api/positions/import")
    assert writes[-1][2]["rows"][0]["entry_price"] == "1.5"
    assert writes[-1][2]["portfolio_name"] == "PEA Monde"

    add.click()
    page.get_by_text("Importer un relevé XTB", exact=False).click()
    target.select_option("")
    page.get_by_label("Nom du portefeuille").fill("Titres")
    page.get_by_label("Historique Excel XTB").set_input_files({
        "name": "releve.xlsx", "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "buffer": xtb_example()})
    check = page.get_by_role("checkbox", name="RUI.PA", exact=False)
    check.check()
    selection = page.get_by_text("Importer la sélection (1/50)")
    selection.click()
    confirm.get_by_text("releve.xlsx").wait_for()
    confirm.get_by_text("Annuler").click()
    assert check.is_checked() and len(writes) == 5
    selection.click()
    confirm.get_by_text("Importer", exact=True).click()
    page.locator("dialog").wait_for(state="detached")
    assert len(writes) == 6 and writes[-1][:2] == ("POST", "/api/positions/import-xtb")
    assert writes[-1][2]["portfolio_name"] == "Titres"
    assert [r["reference"] for r in writes[-1][2]["rows"]] == ["101"]
    assert not errors, errors
    page.close()


def dashboard_fixture(page, visual_mode=False):
    today = page.evaluate("new Date().toISOString().slice(0,10)")
    stocks = [
        dict(symbol=s, name=n, price=v, currency="EUR", market_time=today, quote_source="fmp",
             changePercent=i-1, change=i-1, value=v, quantity=1, initial_quantity=1, id=i,
             purchase_date="2025-01-01", remaining_cost=v, entry_price=v,
             unrealized=[52, -1.05, 0][i], gain_pct=[9.49, -3.38, 0][i],
             movements=[dict(kind="DIVIDEND", day=today, price=4, fees=1, id=i)])
        for i, (s, n, v) in enumerate([("MC.PA", "LVMH", 600), ("RUI.PA", "Rubis", 30),
                                       ("TTE.PA", "TotalEnergies", 60)])
    ]
    failed = []
    if visual_mode:
        stocks[0].update(name="Amundi PEA Monde MSCI World", price=12345678.89)
        failed.append(True)

    def fixture(route):
        path = urlparse(route.request.url).path
        if path == "/api/auth/check":
            return route.fulfill(json={"ok": True})
        if path == "/api/favorites":
            return route.fulfill(json={"items": stocks})
        if path == "/api/positions/0/portfolio":
            stocks[0]["portfolio_name"] = route.request.post_data_json["name"]
            return route.fulfill(json={"portfolio_name": stocks[0]["portfolio_name"]})
        if path == "/api/portfolio":
            accounts = [dict(portfolio_name="Principal", balances={"EUR": 100}, cash_total=100)]
            if stocks[0].get("portfolio_name") == "PEA":
                accounts.append(dict(portfolio_name="PEA", balances={}, cash_total=0, net_value=600))
            return route.fulfill(json=dict(items=stocks, total=690, currency="EUR", complete=True,
                                           cash=[dict(id="1", kind="OPEN", day="2026-01-01",
                                                      portfolio_name="Principal", currency="EUR", amount="100")],
                                           balances={"EUR": 100}, today=today, accounts=accounts,
                                           cash_total=100, net_value=790))
        if path == "/api/valuations":
            values = [500, 525, 512, 565, 536, 550, 645, 641, 690] if "EUR" in route.request.url else []
            return route.fulfill(json={"items": [dict(day=f"2026-01-0{i+1}", value=v, currency="EUR")
                                                 for i, v in enumerate(values)]})
        if path == "/api/alerts/1/history":
            return route.fulfill(json={"items": [dict(id="event", symbol="MC.PA", threshold=640,
                price=642.125, currency="EUR", direction="above", triggered_at=1700000000, market_time="2023-11-14")]})
        if path == "/api/alerts":
            return route.fulfill(json={"items": [dict(id=1, symbol="MC.PA", threshold=650,
                                                       currency="EUR", direction="above")],
                                       "checks": dict(scheduled=dict(at=1700000000, status="ok", overdue=True),
                                                      fallback=dict(at=1700002220, status="ok", overdue=False),
                                                      checked=dict(at=1700002220, status="ok", overdue=False))})
        if path == "/api/news":
            if not failed:
                failed.append(True)
                return route.fulfill(status=503, json={"detail": "Service indisponible"})
            return route.fulfill(json={"items": [dict(title="Les résultats du trimestre en détail",
                                                      source="Exemple", link="https://example.org")]})
        return api(route)

    return fixture


def dashboard(browser, width):
    page = app_page(browser, viewport={"width": width, "height": 840}, service_workers="block")
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    if width == 390:
        page.add_init_script("localStorage.setItem('xtb_theme','light')")
    page.route("**/api/**", dashboard_fixture(page))
    page.goto(f"http://127.0.0.1:{server.server_port}")
    page.get_by_text("Réessayer").click()
    page.locator(".news-title").wait_for()
    page.locator(".balance").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.locator(".record select").select_option("2026-01-01")
    assert "500" in page.locator(".hero .price").inner_text()
    page.get_by_text("$ Dollar").click()
    page.locator(".intro").wait_for()
    assert not page.locator(".balance").count()
    page.get_by_text("€ Euro").click()
    page.get_by_text("Réorganiser").click()
    page.get_by_label("Monter RUI.PA").click()
    page.get_by_text("Terminer").click()
    page.reload()
    page.locator(".watch .row").first.wait_for()
    assert page.locator(".watch .row-title").first.inner_text() == "RUI.PA"
    watch = page.locator(".watch")
    check_logo(watch, "TTE")
    fallback = watch.locator('.logo[data-initials="RU"]')
    fallback.scroll_into_view_if_needed()
    fallback.locator("img").wait_for(state="detached")
    assert fallback.evaluate("""el => getComputedStyle(el, '::before').content === '"RU"'""")
    page.locator(".watch").get_by_text("MC.PA", exact=True).click()
    check_logo(page.locator(".sheet-head"), "MC.PA")
    page.get_by_role("dialog").get_by_text("Créer une alerte").click()
    assert page.get_by_label("Symbole", exact=True).input_value() == "MC.PA"
    assert page.get_by_role("combobox", name="Devise de cotation").input_value() == "EUR"
    page.get_by_role("button", name="Annuler").click()
    page.get_by_role("button", name="Positions", exact=True).click()
    page.locator(".ring").wait_for()
    assert "790" in page.locator(".portfolio-total .price").inner_text()
    check_logo(page.locator(".positions"), "MC.PA")
    page.locator("summary").filter(has_text="Concentration").click()
    shock = page.get_by_role("slider", name="Baisse simulée", exact=False)
    shock.press("ArrowRight")
    assert shock.input_value() == "15"
    assert "90,00" in page.locator(".risk").first.inner_text()
    page.get_by_role("button", name="Activité").click()
    page.get_by_role("button", name="Liquidités").click()
    assert page.get_by_label("Devise du solde").input_value() == "EUR"
    page.get_by_role("button", name="Fermer").click()
    assert page.locator(".calendar .detail").count() == 3
    assert "9,00" in page.locator(".forecast .price").inner_text()
    page.get_by_text("Calendrier estimé sur 12 mois").click()
    assert page.locator(".forecast-month").count() == 12
    page.get_by_text("Rendement estimé sur coût d’achat").click()
    assert "0,50" in page.locator(".forecast").inner_text()
    page.route("**/api/dividends/*", lambda r: r.fulfill(json={
        "symbol": r.request.url.split("/")[-1],
        "items": [{"declared": "2026-12-01", "payment": "2027-01-15"}]}))
    page.get_by_text("Paiements annoncés selon FMP").click()
    page.get_by_role("button", name="Consulter les annonces").click()
    page.get_by_text("15/01/2027", exact=True).wait_for()
    assert "9,00" in page.locator(".forecast .price").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.get_by_label("Mois précédent").click()
    page.get_by_text("Aucun dividende", exact=False).wait_for()
    page.get_by_label("Mois suivant").click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.get_by_role("button", name="Alertes", exact=True).click()
    page.get_by_text("Retard supérieur à 90 min", exact=False).wait_for()
    page.get_by_text("Secours Supabase ·", exact=False).wait_for()
    assert not page.get_by_text("Tu peux vérifier les alertes maintenant.", exact=False).count()
    automatic = page.get_by_role("checkbox", name="Rattraper les contrôles à l’ouverture")
    assert not automatic.is_checked()
    automatic.check()
    assert page.evaluate("localStorage.getItem('xtb_alert_recovery')") == "1"
    automatic.uncheck()
    assert page.evaluate("localStorage.getItem('xtb_alert_recovery')") is None
    page.get_by_text("Historique des déclenchements", exact=True).click()
    page.get_by_text("Cours observé 642,125 EUR", exact=False).wait_for()
    page.get_by_text("MC.PA ≥ 640 EUR", exact=True).wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.get_by_role("button", name="Positions", exact=True).click()
    page.locator(".positions .row").filter(has_text="MC.PA").click()
    page.get_by_text("Portefeuille · Principal", exact=True).first.click()
    page.get_by_label("Portefeuille existant ou nouveau").first.fill("PEA")
    page.get_by_role("button", name="Déplacer ce lot").click()
    page.locator(".confirmation").get_by_role("button", name="Déplacer", exact=True).click()
    page.locator(".portfolio-total .price").filter(has_text="600,00").wait_for()
    assert page.locator(".positions .row").count() == 1
    assert "MC.PA" in page.locator(".positions .row").inner_text()
    assert "600" in page.locator(".portfolio-total .price").inner_text()
    assert "100,0" in page.locator(".distribution").inner_text()
    page.get_by_role("button", name="Activité").click()
    assert page.get_by_label("Portefeuille affiché").input_value() == "PEA"
    assert page.locator(".calendar .detail").count() == 1
    assert "3,00" in page.locator(".forecast .price").inner_text()
    page.get_by_role("button", name="Positions", exact=True).click()
    page.get_by_role("button", name="Ajouter", exact=True).click()
    page.get_by_text("Ajouter une position", exact=True).click()
    assert page.get_by_label("Portefeuille de destination").input_value() == "PEA"
    page.get_by_role("button", name="Annuler").click()
    page.get_by_role("combobox", name="Portefeuille affiché").select_option("")
    page.locator(".positions .row").filter(has_text="MC.PA").click()
    page.get_by_role("button", name="Alerte en % sur MC.PA").click()
    page.locator(".portfolio-form").get_by_role("button", name="10 %", exact=True).click()
    page.get_by_text("Seuil fixe 540 EUR").wait_for()
    page.get_by_label("Baisse en %").fill("100")
    assert page.locator(".portfolio-form").get_by_text("Enregistrer").is_disabled()
    page.get_by_label("Baisse en %").fill("10")
    page.get_by_label("Déclencher lorsque").select_option("above")
    page.get_by_text("Seuil fixe 660 EUR").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    assert page.get_by_role("combobox", name="Fréquence", exact=True).input_value() == "once"
    page.get_by_role("combobox", name="Fréquence", exact=True).select_option("repeat")
    sent = []
    def submit(route):
        if route.request.method == "POST":
            sent.append(route.request.post_data_json)
            return route.fulfill(json={"id": "test"})
        return route.fallback()
    page.route("**/api/alerts", submit)
    page.locator(".portfolio-form").get_by_text("Enregistrer").click()
    page.locator(".portfolio-form").wait_for(state="hidden")
    assert sent == [dict(symbol="MC.PA", currency="EUR", threshold=660, direction="above", recurring=True, daily=False)]
    page.get_by_role("button", name="Ajouter", exact=True).click()
    page.get_by_role("button", name="Créer une alerte", exact=True).click()
    page.get_by_label("Symbole", exact=True).fill("MC.PA")
    page.get_by_role("combobox", name="Type de seuil").select_option("daily")
    page.get_by_role("combobox", name="Sens de variation").select_option("below")
    page.get_by_label("Variation minimale en %").fill("3")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.locator(".portfolio-form").get_by_text("Enregistrer").click()
    page.locator(".portfolio-form").wait_for(state="hidden")
    assert sent[-1] == dict(symbol="MC.PA", currency="EUR", threshold=3, direction="below", recurring=False, daily=True)
    page.go_back()
    page.locator(".watch").wait_for()
    assert not errors, errors
    page.close()


def accounts(browser):
    """Sélection du portefeuille, ancien solde, contrôle avant envoi et historique isolé."""
    page = app_page(browser, viewport={"width": 320, "height": 640}, service_workers="block")
    page.set_default_timeout(5000)
    errors, writes, reads = [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    accounts = ["PEA", "Titres & USD"]
    today = "2026-01-02"
    opening = dict(id="1", kind="OPEN", currency="EUR", day="2026-01-01", amount="100.1000")
    deposit = dict(id="2", kind="DEPOSIT", currency="EUR", day=today, amount="10.0000")

    def fixture(route):
        req = route.request
        url = urlparse(req.url)
        if req.method == "POST":
            writes.append((url.path, parse_qs(url.query), req.post_data_json if req.post_data else None))
            return route.fulfill(json={"ok": True})
        if url.path == "/api/auth/check":
            return route.fulfill(json={"ok": True})
        if url.path == "/api/portfolio":
            cash = [opening, deposit] if not writes else [
                dict(opening, portfolio_name="PEA", amount="60.1000"),
                dict(opening, id="3", portfolio_name=accounts[1], amount="40.0000"),
                dict(deposit, portfolio_name=accounts[1])]
            summaries = [dict(portfolio_name=name, cash_total=amount, net_value=amount + 10,
                              balances={"EUR": amount}) for name, amount in zip(accounts, (60.1, 50))]
            items = [dict(portfolio_name=name, currency="EUR", symbol="ABC", quantity=1, value=10,
                          id=i, movements=[], purchase_date="2025-01-01") for i, name in enumerate(accounts)]
            return route.fulfill(json=dict(items=items, total=20, currency="EUR", complete=True, cash=cash,
                                           balances={"EUR": 110.1}, today=today, cash_total=110.1, net_value=130.1,
                                           accounts=summaries if writes else []))
        if url.path == "/api/valuations":
            reads.append(parse_qs(url.query))
        return route.fulfill(json={"items": []})

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}/?tab=portfolio")
    page.get_by_role("button", name="Répartir les liquidités").click()
    split = page.get_by_role("button", name="Vérifier la répartition")
    page.get_by_label("PEA (EUR)").fill("60,1001")
    page.get_by_label("Titres & USD (EUR)").fill("40")
    assert split.is_disabled()
    page.get_by_label("PEA (EUR)").fill("60,1")
    page.get_by_label("Dépôt du").select_option(accounts[1])
    split.click()
    confirm = page.locator(".confirmation")
    confirm.get_by_text("Annuler").click()
    assert not writes
    assert page.get_by_label("PEA (EUR)").input_value() == "60,1"
    assert page.locator(".sheet").evaluate("el => el.scrollWidth <= el.clientWidth")
    split.click()
    confirm.get_by_role("button", name="Répartir", exact=True).click()
    page.locator("dialog").wait_for(state="detached")
    assert writes[0] == ("/api/cash/1/allocate", {}, {"shares": [{"name": "PEA", "amount": "60.1"},
        {"name": accounts[1], "amount": "40"}], "flows": {"2": accounts[1]}})
    page.get_by_label("Portefeuille affiché").select_option(accounts[1])
    assert "60,00" in page.locator(".portfolio-total .price").inner_text()
    page.get_by_role("button", name="Activité").click()
    page.get_by_text("Historique de valorisation", exact=False).click()
    page.get_by_text("Aucun relevé en", exact=False).wait_for()
    assert reads[-1] == {"currency": ["EUR"], "portfolio_name": [accounts[1]]}
    with page.expect_response(lambda r: "/api/valuations?" in r.url and r.request.method == "POST"):
        page.get_by_text("Enregistrer la valeur du jour").click()
    page.get_by_role("button", name="Liquidités").click()
    assert writes[1][:2] == ("/api/valuations", reads[-1])
    assert page.get_by_label("Portefeuille de destination").input_value() == accounts[1]
    page.get_by_label("Opération").select_option("WITHDRAW")
    page.get_by_label("Montant (EUR)").fill("5")
    page.get_by_text("Enregistrer et recalculer le solde").click()
    page.locator("dialog").wait_for(state="detached")
    assert writes[-1][2]["portfolio_name"] == accounts[1] and writes[-1][2]["kind"] == "WITHDRAW"
    assert not errors, errors
    page.close()


def initial_balance(browser, width):
    """Passer du portefeuille vide au premier relevé, sans aucune écriture distante."""
    page = app_page(browser, viewport={"width": width, "height": 568 if width == 320 else 780},
                            service_workers="block", timezone_id='Europe/Paris', reduced_motion='reduce')
    page.set_default_timeout(5000)
    day = '2026-01-05'
    cash, rows, writes, errors = [], [], [], []
    page.on('pageerror', lambda error: errors.append(str(error)))

    def fixture(route):
        path = urlparse(route.request.url).path
        if route.request.method != 'GET':
            writes.append(path)
        if path == '/api/auth/check':
            return route.fulfill(json={'ok': True})
        if path == '/api/portfolio':
            account = dict(portfolio_name='Principal', cash_total=100, net_value=100, balances={'EUR': 100})
            return route.fulfill(json=dict(items=[], total=0, complete=True, currency='EUR', today=day,
                cash=cash, accounts=[account] if cash else [], cash_total=100 if cash else 0,
                net_value=100 if cash else 0, balances={'EUR': 100} if cash else {}))
        if path == '/api/cash':
            cash.append(dict(id='1', **route.request.post_data_json))
            return route.fulfill(json={'ok': True})
        if path == '/api/valuations':
            if route.request.method == 'POST':
                rows.append(dict(day=day, value=0, net_value=100, cash=100, verified=True, currency='EUR'))
                return route.fulfill(json={'ok': True})
            return route.fulfill(json={'items': rows})
        return api(route)

    page.route('**/api/**', fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}/?tab=portfolio")
    page.get_by_text('Commencer le suivi').wait_for()
    page.get_by_role('button', name='Bilan', exact=True).click()
    page.get_by_text('Deux relevés complets', exact=False).wait_for()
    assert not page.locator('.review-switch').count()
    page.get_by_role('button', name='Ajouter ou importer des titres').click()
    page.get_by_text('Commencer le suivi').wait_for()
    if width < 900:
        start = page.locator('.portfolio-start').bounding_box()
        assert start['y'] + start['height'] <= page.locator('nav').bounding_box()['y'], start
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.get_by_text('Importer depuis XTB').click()
    page.get_by_label('Historique Excel XTB').wait_for()
    page.keyboard.press('Escape')
    page.get_by_text('Saisir une position').click()
    page.get_by_label('Symbole', exact=True).wait_for()
    page.keyboard.press('Escape')
    page.get_by_text('Renseigner le solde initial').click()
    page.get_by_text('Utilise le solde avant', exact=False).wait_for()
    assert not writes
    page.get_by_label('Montant (EUR)').fill('100')
    page.get_by_text('Enregistrer et recalculer le solde').click()
    page.locator('dialog').wait_for(state='detached')
    page.get_by_text('Ajouter tes titres').wait_for()
    assert cash[0]['kind'] == 'OPEN' and cash[0]['day'] == day and cash[0]['portfolio_name'] == 'Principal'
    assert not page.get_by_text('Renseigner le solde initial').count()
    page.get_by_role('button', name='Activité').click()
    page.get_by_text('Historique de valorisation', exact=False).click()
    page.get_by_text('Il faut deux relevés', exact=False).wait_for()
    page.get_by_role('button', name='Enregistrer la valeur du jour').click()
    page.get_by_text('Premier relevé avec liquidités le 05/01/2026.', exact=False).wait_for()
    assert '01:00' in page.get_by_text('Premier relevé avec liquidités', exact=False).inner_text()
    assert page.get_by_role('button', name='Remplacer le relevé du jour').is_visible()
    assert not page.get_by_text('Rendement cumulé', exact=False).count()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert writes == ['/api/cash', '/api/valuations'] and not errors, (writes, errors)
    page.close()


def notification_test(browser, width):
    """Simuler uniquement cet appareil et le transport. Aucun envoi réel."""
    page = app_page(browser, viewport={"width": width, "height": 800}, service_workers="block")
    page.set_default_timeout(5000)
    page.clock.install()
    page.add_init_script("""
        const sw = new EventTarget()
        const device = { toJSON: () => ({ endpoint: 'https://test.invalid/device', keys: {} }) }
        sw.register = async () => {}
        sw.getRegistration = async () => ({ pushManager: { getSubscription: async () => device } })
        Object.defineProperty(navigator, 'serviceWorker', { value: sw })
        Object.defineProperty(window, 'Notification', { value: { permission: 'granted' } })
        Object.defineProperty(window, 'PushManager', { value: {} })
        window.receive = testId => sw.dispatchEvent(new MessageEvent('message', {
          data: { type: 'xtb-notification-received', testId },
        }))
    """)
    pending, other, errors = [], [], []
    page.on('pageerror', lambda error: errors.append(str(error)))

    def fixture(route):
        path = urlparse(route.request.url).path
        if path == '/api/auth/check':
            return route.fulfill(json={'ok': True})
        if path == '/api/push/config':
            return route.fulfill(json={'enabled': True})
        if path == '/api/push/status':
            return route.fulfill(json={'subscribed': True})
        if path == '/api/push/test':
            return pending.append(route)
        if path == '/api/channels':
            return route.fulfill(json={'discord': {'configured': True, 'enabled': False},
                                       'ntfy': {'configured': False, 'enabled': False}})
        if path == '/api/channels/discord' and route.request.method == 'PUT':
            return route.fulfill(json={'configured': True, 'details': False, **route.request.post_data_json})
        if path == '/api/channels/discord/test' and route.request.method == 'POST':
            return route.fulfill(json={'configured': True, 'enabled': True, 'details': True,
                                       'last': {'test': True, 'at': 1800000000, 'ok': True, 'status': 'Accepté'}})
        if route.request.method != 'GET':
            other.append(path)
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}/?tab=settings")
    button = page.get_by_role('button', name='Tester les notifications')
    button.wait_for()
    assert not pending and not other
    page.evaluate("Notification.permission = 'denied'; window.dispatchEvent(new Event('focus'))")
    page.get_by_text('Bloquées sur cet appareil', exact=True).wait_for()
    assert not button.count()
    assert page.get_by_role('button', name='Désinscrire cet appareil').is_enabled()
    assert not page.get_by_text('Activées sur cet appareil', exact=True).count()
    page.evaluate("Notification.permission = 'granted'; document.dispatchEvent(new Event('visibilitychange'))")
    button.wait_for()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    with page.expect_request('**/api/push/test'):
        button.click()
    page.get_by_text('Envoi de la notification…').wait_for()
    assert button.is_disabled()
    first = pending.pop()
    request = first.request.post_data_json
    assert request['subscription']['endpoint'] == 'https://test.invalid/device'
    assert set(request) == {'test_id', 'subscription'}
    test_id = request['test_id']
    page.evaluate("receive('unrelated')")
    assert not page.get_by_text('Réception confirmée', exact=False).count()
    page.evaluate('receive', test_id)
    page.get_by_text('Réception confirmée', exact=False).wait_for()
    first.fulfill(status=202, json={'accepted': True})
    page.clock.fast_forward(61000)
    assert page.get_by_text('Réception confirmée', exact=False).is_visible()
    with page.expect_request('**/api/push/test'):
        button.click()
    page.get_by_text('Envoi de la notification…').wait_for()
    second = pending.pop()
    new_id = second.request.post_data_json['test_id']
    assert new_id != test_id
    second.fulfill(status=202, json={'accepted': True})
    page.get_by_text('Envoi accepté.', exact=False).wait_for()
    page.evaluate('receive', test_id)
    page.clock.fast_forward(21000)
    page.get_by_text('réception non confirmée', exact=False).wait_for()
    page.evaluate('receive', new_id)
    page.get_by_text('Réception confirmée', exact=False).wait_for()
    assert not pending and not other and not errors
    page.locator('summary').filter(has_text='Avancé').click()
    page.locator('summary').filter(has_text='Discord et ntfy').click()
    page.get_by_text('NTFY_TOPIC', exact=False).wait_for()
    page.get_by_role('button', name='Activer Discord', exact=True).click()
    page.get_by_label('Inclure le symbole et le cours sur Discord').click()
    page.locator('label', has_text='Inclure le symbole et le cours sur Discord').locator('input:checked').wait_for()
    page.get_by_role('button', name='Tester Discord').click()
    page.get_by_text('Accepté', exact=False).filter(has_text='Test ·').wait_for()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.get_by_role('button', name='Désactiver Discord').click()
    page.get_by_role('button', name='Activer Discord', exact=True).wait_for()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.close()


def assessment(browser, width):
    """Le bilan change de période et de compte sans écrire ni charger de cours."""
    from datetime import date, timedelta

    page = app_page(browser, viewport={"width": width, "height": 800}, has_touch=True,
                            service_workers="block", reduced_motion="reduce")
    theme = "light" if width == 390 else "dark"
    page.add_init_script(f"localStorage.setItem('xtb_theme','{theme}')")
    page.set_default_timeout(5000)
    errors, requests, writes = [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    amounts = [1000, 1100, 1200, 1050, 900, 980, 1110, 1200, 1080, 1070, 1100,
               1110, 1090, 1100, 1080, 1060, 1090, 1140, 1120, 1100, 1140,
               1130, 1160, 1190, 1180, 1160, 1120, 1140, 1130, 1100, 1090,
               1100, 1040, 1000, 1020, 1010, 1050, 1070, 1060, 1090, 1080]
    days = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(len(amounts))]
    accounts = ["PEA", "Titres & USD"]

    def fixture(route):
        url = urlparse(route.request.url)
        query = parse_qs(url.query)
        requests.append((url.path, query))
        if route.request.method != "GET":
            writes.append(url.path)
        if url.path == "/api/auth/check":
            return route.fulfill(json={"ok": True})
        if url.path == "/api/portfolio":
            items = [dict(portfolio_name=name, currency="EUR", symbol=symbol, quantity=1, value=value,
                          unrealized=[100, -25][i], realized=0, dividends=[0, 5][i],
                          id=i, movements=[], purchase_date=days[0])
                     for i, (name, symbol, value) in enumerate(zip(accounts, ["AAA", "BBB"], [600, 300]))]
            cash = [dict(kind="OPEN", currency="EUR", day=days[0], amount="700", portfolio_name=accounts[0]),
                    dict(kind="OPEN", currency="EUR", day=days[0], amount="380", portfolio_name=accounts[1])]
            summaries = [dict(portfolio_name=name, cash_total=bal, net_value=net, balances={"EUR": bal})
                         for name, bal, net in zip(accounts, [100, 80], [700, 380])]
            return route.fulfill(json=dict(items=items, total=900, currency="EUR", complete=True, cash=cash,
                                           today=days[-1], cash_total=180, net_value=1080, accounts=summaries))
        if url.path == "/api/valuations":
            rows = [dict(day=d, value=v - 180, net_value=v, cash=180, currency="EUR", verified=True)
                    for d, v in zip(days, amounts)]
            if query.get("portfolio_name") == [accounts[1]]:
                rows = [dict(day=days[-1], value=300, net_value=380, cash=80, currency="EUR", verified=True)]
            if query.get("portfolio_name") == [accounts[0]]:
                rows = [dict(day=d, value=v, net_value=v + 100, cash=100, currency="EUR", verified=True)
                        for d, v in [(days[0], 600), (days[-1], 600)]]
            return route.fulfill(json={"items": list(reversed(rows))})
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}/?tab=portfolio" + ("&view=bilan" if width == 390 else ""))
    if width != 390:
        page.get_by_role("button", name="Bilan", exact=True).click()
    review = page.locator(".review")
    review.get_by_text("+8,00 %", exact=True).wait_for()
    assert "80,00" in review.locator(".review-metrics").first.inner_text()
    assert "75,00" in review.inner_text()
    assert "11,11 %" in review.inner_text()
    assert "08/01/2026, 3 jours" in review.inner_text()
    assert review.get_by_text("Volatilité annualisée", exact=True).is_visible()
    results = page.locator(".holding-results")
    assert "80,00" in results.locator(".result-sum").inner_text()
    results.locator("summary").filter(has_text="BBB").click()
    assert "-25,00" in results.locator(".result-row[open]").inner_text()
    change = review.locator("summary").filter(has_text="Comprendre la variation")
    change.click()
    assert "1 000,00" in " ".join(review.locator(".amounts").inner_text().split())
    visual(page, "bilan", theme)
    review.locator("summary").filter(has_text="Comparer à un indice").click()
    review.get_by_role("combobox", name="Référence").select_option("csv")
    series = "date;close;currency\n" + "\n".join(f"{days[i]};{v};EUR" for i, v in
                                                [(0, 100), (2, 115), (4, 103.5), (7, 115), (33, 120), (40, 108)])
    review.get_by_label("Importer les clôtures").set_input_files({
        "name": "indice.csv", "mimeType": "text/csv", "buffer": series.encode()})
    table = review.get_by_role("table")
    drawdown = table.get_by_role("row").filter(has_text="Baisse max.")
    drawdown.wait_for()
    assert drawdown.get_by_role("cell").all_text_contents() == ["-25,00 %", "-10,00 %"]
    review.get_by_text("plus forte de 15,00 points", exact=True).wait_for()
    visual(page, "bilan-indice", theme)
    comparison = review.get_by_label("Date comparée")
    comparison.select_option(days[2])
    assert drawdown.get_by_role("cell").all_text_contents() == ["0,00 %", "0,00 %"]
    comparison.select_option(days[0])
    assert not drawdown.count()
    review.get_by_role("button", name="Drawdown maximal").click()
    chart = review.get_by_role("slider", name="Baisse depuis le sommet")
    assert chart.get_attribute("aria-valuetext") == "05/01/2026 · -25,00 %"
    chart.press("End")
    assert chart.get_attribute("aria-valuetext") == "10/02/2026 · -10,00 %"
    chart.press("ArrowLeft")
    assert chart.get_attribute("aria-valuenow") == "40"
    chart.tap(position={"x": 1, "y": 30})
    assert chart.get_attribute("aria-valuenow") == "1"
    rate = review.get_by_label("Taux sans risque annuel supposé")
    rate.fill("-100")
    review.get_by_role("alert").wait_for()
    rate.fill("2,5")
    assert not review.get_by_role("alert").count()
    review.get_by_role("button", name="7 j", exact=True).click()
    review.get_by_text("7 / 30").wait_for()
    assert not review.get_by_text("Volatilité annualisée", exact=True).count()
    assert "03/02/2026 – 10/02/2026" in review.inner_text()
    assert drawdown.get_by_role("cell").all_text_contents() == ["0,00 %", "-10,00 %"]
    assert "03/02/2026" in review.locator(".amounts").inner_text()
    assert "80,00" in results.locator(".result-sum").inner_text()
    review.get_by_role("button", name="30 j", exact=True).click()
    review.get_by_text("Volatilité annualisée", exact=True).wait_for()
    assert rate.input_value() == "2,5"
    assert "11/01/2026 – 10/02/2026" in review.inner_text()
    check_logo(page.locator(".exposure"), "AAA")
    stress = page.locator(".stress")
    assert "60,00" in stress.inner_text() and "5,56 %" in stress.inner_text()
    stress.get_by_role("combobox").select_option("BBB")
    assert "30,00" in stress.inner_text()
    stress.get_by_role("combobox").select_option("")
    stress.get_by_role("slider").press("ArrowRight")
    assert "135,00" in stress.inner_text() and "945,00" in stress.inner_text()
    assert len([p for p, q in requests if p == "/api/valuations"]) == 1
    page.get_by_label("Portefeuille affiché").select_option(accounts[1])
    review.get_by_text("Premier relevé avec liquidités", exact=False).wait_for()
    assert not review.get_by_text("Drawdown maximal", exact=False).count()
    assert "-20,00" in results.locator(".result-sum").inner_text() and "AAA" not in results.inner_text()
    assert "30,00" in stress.inner_text()
    assert ("/api/valuations", {"currency": ["EUR"], "portfolio_name": [accounts[1]]}) in requests
    page.get_by_label("Portefeuille affiché").select_option(accounts[0])
    review.get_by_text("39 jours sans relevé", exact=False).wait_for()
    assert review.get_by_text("0 / 30").is_visible()
    assert "100,00" in results.locator(".result-sum").inner_text() and "BBB" not in results.inner_text()
    assert "60,00" in stress.inner_text()
    visual(page, "bilan-espacé", theme)
    assert not [p for p, q in requests if p.startswith(("/api/history/", "/api/stock/", "/api/fx"))]
    assert not errors and not writes, (errors, writes)
    page.close()


def holding_results(browser, width):
    """Un mouvement sans relevé limite le bilan. Les résultats restent propres à chaque devise."""
    page = app_page(browser, viewport={"width": width, "height": 800}, service_workers="block")
    page.set_default_timeout(5000)
    errors, unexpected = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    first, gap, start, end = ("2026-03-0" + str(i) for i in range(1, 5))

    def fixture(route):
        path = urlparse(route.request.url).path
        if route.request.method != "GET" or path.startswith(("/api/history/", "/api/stock/", "/api/fx")):
            unexpected.append(path)
        if path == "/api/auth/check":
            return route.fulfill(json={"ok": True})
        if path == "/api/portfolio":
            items = [dict(id=i, symbol=symbol, purchase_date=first, currency="EUR", movements=[],
                          quantity=0, value=0, realized=profit, dividends=1, unrealized=0)
                     for i, (symbol, profit) in enumerate(zip(
                         ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "AAA"], [9, -6, 2, 1, 0, -1, 4]))]
            items.append(dict(id=8, symbol="USX", currency="USD", quantity=1, value=100, purchase_date=first,
                              movements=[], realized=3, dividends=4, unrealized=99, quote_stale=True, stale=True))
            cash = [dict(kind="OPEN", currency=unit, day=first, amount="100") for unit in ["EUR", "USD"]]
            cash.extend([dict(kind="DEPOSIT", currency="EUR", day=gap, amount="30"),
                         dict(kind="WITHDRAW", currency="EUR", day=end, amount="10")])
            return route.fulfill(json=dict(items=items, total=100, currency="EUR", complete=True, stale=True,
                                           cash=cash, today=end, cash_total=110, net_value=210))
        if path == "/api/valuations":
            return route.fulfill(json={"items": [dict(day=d, net_value=v, currency="EUR", verified=True)
                                                  for d, v in [(first, 170), (start, 200), (end, 210)]]})
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}/?tab=portfolio&view=bilan")
    review, results = page.locator(".review"), page.locator(".holding-results")
    review.get_by_text("Un relevé manque le 02/03/2026", exact=False).wait_for()
    assert "03/03/2026 – 04/03/2026" in review.inner_text()
    assert "+10,00 %" in review.inner_text()
    review.locator("summary").filter(has_text="Comprendre la variation").click()
    assert "-10,00" in review.locator(".amounts").inner_text() and "+20,00" in review.locator(".amounts").inner_text()
    rows = results.locator(".result-row")
    assert rows.count() == 5 and "15,00" in rows.first.inner_text()
    rows.first.locator("summary").click()
    assert "2 lots regroupés" in rows.first.inner_text() and "Clôturée" in rows.first.inner_text()
    results.get_by_role("button", name="Voir les 6 titres").click()
    assert rows.count() == 6 and "16,00" in results.locator(".result-sum").inner_text()
    visual(page, "bilan-titres", "dark")
    results.get_by_role("button", name="USD", exact=True).click()
    assert rows.count() == 1 and "USX" in rows.first.inner_text()
    assert "Indisponible" in results.inner_text() and "99,00" not in results.inner_text()
    assert "3,00" in results.inner_text() and "4,00" in results.inner_text()
    results.get_by_role("button", name="EUR", exact=True).click()
    assert "USX" not in results.inner_text() and rows.count() == 5
    assert not errors and not unexpected, (errors, unexpected)
    page.close()


def benchmark(browser, width):
    page = app_page(browser, viewport={"width": width, "height": 760})
    page.set_default_timeout(6000)
    calls = []
    first, last = "2026-01-05", "2026-01-06"

    def fixture(route):
        path = urlparse(route.request.url).path
        if path == "/api/auth/check":
            return route.fulfill(json={"ok": True})
        if path == "/api/portfolio":
            return route.fulfill(json=dict(items=[], total=0, currency="EUR", complete=True,
                                           cash=[dict(id="1", kind="OPEN", day=first, currency="EUR", amount="100")],
                                           balances={"EUR": 100}, today=last, cash_total=100, net_value=100))
        if path == "/api/valuations":
            return route.fulfill(json={"items": [dict(day=d, value=0, cash=100, net_value=100,
                                                      currency="EUR", verified=True) for d in (first, last)]})
        if path.startswith("/api/history/"):
            calls.append(path)
            return route.fulfill(json={"symbol": "CW8.PA", "source": "fmp", "points": [
                [first, 50, 50, 50, 50, 1], [last, 55, 55, 55, 55, 1]]})
        return route.fulfill(json={"items": []})

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}/?tab=portfolio")
    page.get_by_role("button", name="Activité").click()
    page.get_by_text("Historique de valorisation", exact=False).click()
    page.locator("summary").filter(has_text="Risques").click()
    page.get_by_text("Aucune baisse", exact=False).wait_for()
    page.get_by_text("Comparer à un indice", exact=False).click()
    assert not calls
    page.get_by_text("Comparer les rendements").click()
    page.get_by_text("-10,00 points", exact=True).wait_for()
    page.get_by_role("combobox", name="Référence").select_option("csv")
    page.get_by_label("Importer les clôtures").set_input_files({
        "name": "indice.csv", "mimeType": "text/csv",
        "buffer": f"date;close;currency\n{first};100;EUR\n{last};95;EUR".encode()})
    page.get_by_text("+5,00 points", exact=True).wait_for()
    assert calls == ["/api/history/CW8.PA"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.close()


def reconstruction(browser, width):
    page = app_page(browser, viewport={"width": width, "height": 850}, service_workers="block")
    page.set_default_timeout(5000)
    errors, writes = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    name = "Compte & ETF"

    def fixture(route):
        url = urlparse(route.request.url)
        if url.path == "/api/auth/check":
            return route.fulfill(json={"ok": True})
        if url.path == "/api/portfolio":
            return route.fulfill(json=dict(items=[], total=0, currency="EUR", complete=True,
                cash=[dict(day="2026-01-01", amount="100", kind="OPEN", currency="EUR", portfolio_name=name)],
                accounts=[dict(portfolio_name=name, balances={"EUR": 100}, cash_total=100, net_value=100)],
                balances={"EUR": 100}, cash_total=100, net_value=100, today="2026-01-04"))
        if url.path == "/api/valuations":
            return route.fulfill(json={"items": [dict(currency="EUR", value=0, cash=100, net_value=100,
                day="2026-01-0" + str(i), source="reconstructed", verified=True) for i in (3, 1)] if writes else []})
        if url.path == "/api/valuations/rebuild":
            writes.append((route.request.method, parse_qs(url.query)))
            return route.fulfill(json=dict(added=2, revised=0, preserved=0, skipped={"cours": 1}))
        return api(route)

    page.route("**/api/**", fixture)
    page.goto(f"http://127.0.0.1:{server.server_port}/?tab=portfolio&view=bilan")
    page.get_by_text("Reconstruire l’historique", exact=True).click()
    page.get_by_role("button", name="90 jours", exact=True).click()
    assert not writes
    page.get_by_role("button", name="Compléter 3 jours", exact=True).click()
    page.get_by_text("1 jour exclu · clôture absente", exact=True).wait_for()
    page.get_by_text("dont 2 reconstitués", exact=False).wait_for()
    assert writes == [("POST", {"days": ["90"], "currency": ["EUR"], "end": ["2026-01-03"]})]
    assert not errors, errors
    visual(page, "reconstruction", "dark")
    page.close()


def demo(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 720}, service_workers="block")
    requests = []
    page.on("request", lambda r: requests.append(r.url) if "/api/" in r.url or urlparse(r.url).hostname != "127.0.0.1" else None)
    page.goto(f"http://127.0.0.1:{server.server_port}/#demo")
    page.get_by_text("Données simulées").wait_for()
    page.context.set_offline(True)
    page.get_by_label("Scénario").select_option("outage")
    page.get_by_text("Panne simulée.", exact=False).wait_for()
    page.get_by_label("Scénario").select_option("volatile")
    page.get_by_text("Backtesting de stratégies", exact=True).click()
    page.get_by_role("table", name="Comparaison des résultats").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    assert not requests, requests
    page.close()


if __name__ == "__main__":
    dist = Path(__file__).resolve().parents[1] / "dist"
    handler = partial(SimpleHTTPRequestHandler, directory=str(dist))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        interactive_chart(browser, 320, offline=True)
        personal_iex(browser)
        for width in (320, 1280):
            demo(browser, width)
            multi_analysis(browser, width)
            chart_alerts(browser, width)
            accounts_without_quote(browser, width)
            interactive_chart(browser, width)
        interactions(browser)
        confirmations(browser)
        accounts(browser)
        first_visit(browser)
        for width in (320, 390, 1280):
            ranking(browser, width)
            backtesting(browser, width)
            large_catalog(browser, width)
            market_search(browser, width)
            initial_balance(browser, width)
            notification_test(browser, width)
            assessment(browser, width)
            reconstruction(browser, width)
            holding_results(browser, width)
            benchmark(browser, width)
            check(browser, width)
            dashboard(browser, width)
        for width, height in [(320, 568), (390, 844), (768, 1024), (1440, 900)]:
            for theme in ("dark", "light", "system"):
                references(browser, width, height, theme)
        browser.close()
        server.shutdown()
