#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Prisbevakning för Addeiras produkter (GascolDuo, LaktasDuo) på svenska apotek.

Hämtar dagens pris från apotekens produktsidor (strukturerad produktdata,
schema.org/JSON-LD) och skriver resultatet till site/data/priser.json.
Sidan "Var kan jag köpa GascolDuo?" läser filen och lyfter fram lägst pris.

Körs en gång per dygn (se README.md). Kräver bara Python 3.9+, inga extra paket.

    python3 hamta_priser.py --ut priser.json                                # GascolDuo
    python3 hamta_priser.py --produkt laktasduo --ut priser-laktasduo.json  # LaktasDuo
    python3 hamta_priser.py --produkt laktasduo --test                      # skriv ut, spara inget
"""
import json, re, sys, time, datetime, urllib.request, urllib.error, urllib.robotparser, urllib.parse
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
def _arg(name, default):
    for i, a in enumerate(sys.argv):
        if a == name and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return default

PRODUCT = _arg("--produkt", "gascolduo").lower()
OUT = Path(_arg("--ut", str(ROOT / "site" / "data" / ("priser.json" if PRODUCT == "gascolduo" else f"priser-{PRODUCT}.json")))).resolve()

USER_AGENT = "GasbesvarPrisbevakning/1.0 (+https://www.gasbesvar.se/kopa-gascolduo.html)"
BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"

# Apoteken som länkas från sajten. Lägg till/ta bort här.
PRODUCTS = {}
PRODUCTS["gascolduo"] = ("GascolDuo 20 tabletter", [
    ("Apoteket",       "https://www.apoteket.se/produkt/gascolduo-kol-plus-simetikon-20-st-ask-1558295/"),
    ("Apotek Hjärtat", "https://www.apotekhjartat.se/produkt/addeira-gascolduo-tablett-20-st/"),
    ("Kronans Apotek", "https://www.kronansapotek.se/gascolduo/p/791140/"),
    ("Apotea",         "https://www.apotea.se/addeira-gascolduo-20-tabletter"),
    ("Apohem",         "https://www.apohem.se/mage-tarm/gaser-i-magen/addeira-gascolduo-gasbesvar-20-tabletter"),
    ("Meds",           "https://www.meds.se/gascolduo-20-tabletter"),
    ("DOZ Apotek",     "https://www.dozapotek.se/addeira-gascolduo-20-st-791140.html"),
])
PRODUCTS["laktasduo"] = ("LaktasDuo 30 kapslar", [
    ("Apoteket",       "https://www.apoteket.se/produkt/laktas-duo-30-st-ask-1460992/"),
    ("Apotek Hjärtat", "https://www.apotekhjartat.se/produkt/addeira-laktasduo-kapsel-30-st/"),
    ("Kronans Apotek", "https://www.kronansapotek.se/LaktasDuo/p/786595/"),
    ("Apotea",         "https://www.apotea.se/addeira-laktasduo-30-kapslar"),
    ("Apohem",         "https://www.apohem.se/mage-tarm/laktos/addeira-laktasduo-2-i-1-laktasenzym-dimetikon-30-kapslar"),
    ("Meds",           "https://www.meds.se/laktasduo-30-kapslar"),
    ("DOZ Apotek",     "https://dozapotek.se/addeira-laktasduo-kapsel-30-st-786595.html"),
])
if PRODUCT not in PRODUCTS:
    sys.exit(f"Okänd produkt: {PRODUCT}. Välj bland: {', '.join(PRODUCTS)}")
PRODUCT_NAME, SHOPS = PRODUCTS[PRODUCT]

# Rimlighetskontroll så att ett felläst pris aldrig blir "lägst pris"
MIN_PRICE, MAX_PRICE = 20, 400


def allowed(url):
    """Respektera apotekets robots.txt (hämtas med samma webbläsarhuvud som sidan).
    Kan robots.txt inte läsas (4xx) tolkas det som tillåtet, precis som hos Google."""
    p = urllib.parse.urlparse(url)
    try:
        txt = fetch(f"{p.scheme}://{p.netloc}/robots.txt")
    except urllib.error.HTTPError as e:
        return e.code < 500
    except Exception:
        return True
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(txt.splitlines())
    return rp.can_fetch(USER_AGENT, url) and rp.can_fetch("*", url)


def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": BROWSER_UA, "Accept-Language": "sv-SE,sv;q=0.9", "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="ignore")


def to_number(v):
    if v is None:
        return None
    s = str(v).replace("\xa0", "").replace(" ", "").replace("kr", "").replace(":-", "")
    s = s.replace(",", ".")
    m = re.search(r"\d+(\.\d+)?", s)
    return float(m.group()) if m else None


def walk(node):
    """Gå igenom JSON-LD (listor, @graph, mainEntity) och hitta Product-objekt."""
    if isinstance(node, list):
        for n in node:
            yield from walk(n)
    elif isinstance(node, dict):
        t = node.get("@type")
        if t == "Product" or (isinstance(t, list) and "Product" in t):
            yield node
        for k in ("@graph", "mainEntity", "itemListElement", "item"):
            if k in node:
                yield from walk(node[k])


def parse(html):
    """Returnera (pris, valuta, i_lager) eller None."""
    for block in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            data = json.loads(block.strip())
        except Exception:
            continue
        for prod in walk(data):
            offers = prod.get("offers")
            offers = offers if isinstance(offers, list) else [offers]
            for o in offers:
                if not isinstance(o, dict):
                    continue
                price = to_number(o.get("price") or o.get("lowPrice"))
                if price is None and o.get("priceSpecification"):
                    specs = o["priceSpecification"]
                    specs = specs if isinstance(specs, list) else [specs]
                    # hoppa över överstrukna ordinarie priser, ta lägsta aktuella
                    cur = [to_number(sp.get("price")) for sp in specs if isinstance(sp, dict)
                           and not re.search(r"Strikethrough|ListPrice", str(sp.get("priceType", "")))]
                    cur = [c for c in cur if c]
                    price = min(cur) if cur else None
                if price:
                    avail = str(o.get("availability", ""))
                    in_stock = None if not avail else ("InStock" in avail or "LimitedAvailability" in avail)
                    return price, o.get("priceCurrency", "SEK"), in_stock
    # Reserv: metadata i sidhuvudet
    for pat in (r'itemprop="price"[^>]*content="([^"]+)"', r'property="product:price:amount"\s+content="([^"]+)"'):
        m = re.search(pat, html)
        if m and to_number(m.group(1)):
            return to_number(m.group(1)), "SEK", None
    return None


def run(save=True):
    now = datetime.datetime.now(ZoneInfo("Europe/Stockholm")).replace(microsecond=0)
    old = {}
    if OUT.exists():
        try:
            old = {s["name"]: s for s in json.loads(OUT.read_text(encoding="utf-8"))["shops"]}
        except Exception:
            pass
    shops = []
    for name, url in SHOPS:
        entry = {"name": name, "url": url, "price": None, "currency": "SEK", "in_stock": None,
                 "status": "ok", "checked": now.isoformat()}
        try:
            if not allowed(url):
                entry["status"] = "spärrad av robots.txt"
            else:
                res = parse(fetch(url))
                if res and MIN_PRICE <= res[0] <= MAX_PRICE:
                    entry["price"], entry["currency"], entry["in_stock"] = res
                else:
                    entry["status"] = "pris hittades inte"
        except urllib.error.HTTPError as e:
            entry["status"] = f"fel: HTTP {e.code}"
        except Exception as e:
            entry["status"] = f"fel: {type(e).__name__}"
        # Om hämtningen misslyckas: visa inte gammalt pris som "just nu"
        if entry["price"] is None and name in old and old[name].get("price"):
            entry["last_known_price"] = old[name]["price"]
            entry["last_known_date"] = old[name].get("checked")
        shops.append(entry)
        time.sleep(2)  # var snäll mot apotekens servrar

    valid = [s for s in shops if s["price"] is not None and s["in_stock"] is not False]
    lowest = min(s["price"] for s in valid) if valid else None
    for s in shops:
        s["lowest"] = lowest is not None and s["price"] == lowest and s in valid
    # "Lägst pris just nu" får bara påstås när alla apotek har kunnat kontrolleras
    result = {"product": PRODUCT_NAME, "updated": now.isoformat(),
              "checked": sum(1 for s in shops if s["price"] is not None), "total": len(shops),
              "complete": all(s["price"] is not None for s in shops),
              "lowest_price": lowest, "shops": sorted(shops, key=lambda s: (s["price"] is None, s["price"] or 0, s["name"]))}

    for s in result["shops"]:
        p = f'{s["price"]:.2f} kr' if s["price"] is not None else "–"
        print(f'{"★" if s["lowest"] else " "} {s["name"]:<15} {p:>10}  {s["status"]}')
    if save:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Sparat: {OUT}")
    # Felkod om inget apotek gick att läsa, så att schemaläggaren larmar
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(run(save="--test" not in sys.argv))
