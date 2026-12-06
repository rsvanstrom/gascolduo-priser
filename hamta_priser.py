#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Prisbevakning för Addeiras produkter på svenska apotek.

Hämtar dagens pris från apotekens produktsidor (strukturerad produktdata,
schema.org/JSON-LD) och skriver en JSON-fil per produkt:

    priser.json          GascolDuo 20 tabletter  (läses av Gasbesvär.se)
    priser-otowax.json   OtoWax örspray 45 ml    (läses av Öronvax.se)

Körs en gång per dygn (se README.md). Kräver bara Python 3.9+, inga extra paket.

    python3 hamta_priser.py --alla                  # alla produkter, filerna bredvid skriptet
    python3 hamta_priser.py --alla --test           # skriv ut, spara inget
    python3 hamta_priser.py --produkt otowax        # bara en produkt
    python3 hamta_priser.py --ut priser.json        # som förut: bara GascolDuo till angiven fil
"""
import json, re, sys, time, datetime, urllib.request, urllib.error, urllib.robotparser, urllib.parse
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent

USER_AGENT = "GasbesvarPrisbevakning/1.0 (+https://www.gasbesvär.se/kopa-gascolduo.html)"
BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"

# Produkterna och apoteken som länkas från sajterna. Lägg till/ta bort här.
PRODUCTS = {
    "gascolduo": {
        "product": "GascolDuo 20 tabletter",
        "file": "priser.json",
        "min": 20, "max": 400,   # rimlighetskontroll så att ett felläst pris aldrig blir "lägst pris"
        "shops": [
            ("Apoteket",       "https://www.apoteket.se/produkt/gascolduo-kol-plus-simetikon-20-st-ask-1558295/"),
            ("Apotek Hjärtat", "https://www.apotekhjartat.se/produkt/addeira-gascolduo-tablett-20-st/"),
            ("Kronans Apotek", "https://www.kronansapotek.se/gascolduo/p/791140/"),
            ("Apotea",         "https://www.apotea.se/addeira-gascolduo-20-tabletter"),
            ("Apohem",         "https://www.apohem.se/mage-tarm/gaser-i-magen/addeira-gascolduo-gasbesvar-20-tabletter"),
            ("Meds",           "https://www.meds.se/gascolduo-20-tabletter"),
            ("DOZ Apotek",     "https://www.dozapotek.se/addeira-gascolduo-20-st-791140.html"),
        ],
    },
    "otowax": {
        "product": "OtoWax örspray 45 ml",
        "file": "priser-otowax.json",
        "min": 40, "max": 400,
        "shops": [
            ("Apoteket",       "https://www.apoteket.se/produkt/addeira-otowax-spray-45-ml-lada-1563766/"),
            ("Apotek Hjärtat", "https://www.apotekhjartat.se/produkt/addeira-otowax-spray-mot-oronvax-45-ml/"),
            ("Kronans Apotek", "https://www.kronansapotek.se/addeira-otowax-spray-mot-oronvax/p/796479/"),
            ("Apotea",         "https://www.apotea.se/addeira-otowax-spray-mot-oronvax-45-ml-1"),
            ("Apohem",         "https://www.apohem.se/ogon-oron/oron/vaxpropp/otowax-spray-mot-oronvax-45-ml"),
            ("Meds",           "https://www.meds.se/addeira-otowax-spray-mot-oronvax-45-ml"),
            ("DOZ Apotek",     "https://dozapotek.se/addeira-otowax-spray-mot-oronvax-45-ml-796479"),
        ],
    },
}

_robots_cache = {}


def allowed(url):
    """Respektera apotekets robots.txt (hämtas med samma webbläsarhuvud som sidan).
    Kan robots.txt inte läsas (4xx) tolkas det som tillåtet, precis som hos Google.
    robots.txt hämtas en gång per apotek och körning."""
    p = urllib.parse.urlparse(url)
    host = f"{p.scheme}://{p.netloc}"
    if host not in _robots_cache:
        try:
            rp = urllib.robotparser.RobotFileParser()
            rp.parse(fetch(f"{host}/robots.txt").splitlines())
            _robots_cache[host] = rp
        except urllib.error.HTTPError as e:
            _robots_cache[host] = e.code < 500
        except Exception:
            _robots_cache[host] = True
    rp = _robots_cache[host]
    if isinstance(rp, bool):
        return rp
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


def run_product(cfg, out, save=True):
    now = datetime.datetime.now(ZoneInfo("Europe/Stockholm")).replace(microsecond=0)
    old = {}
    if out.exists():
        try:
            old = {s["name"]: s for s in json.loads(out.read_text(encoding="utf-8"))["shops"]}
        except Exception:
            pass
    shops = []
    for name, url in cfg["shops"]:
        entry = {"name": name, "url": url, "price": None, "currency": "SEK", "in_stock": None,
                 "status": "ok", "checked": now.isoformat()}
        try:
            if not allowed(url):
                entry["status"] = "spärrad av robots.txt"
            else:
                res = parse(fetch(url))
                if res and cfg["min"] <= res[0] <= cfg["max"]:
                    entry["price"], entry["currency"], entry["in_stock"] = res
                else:
                    entry["status"] = "pris hittades inte"
        except urllib.error.HTTPError as e:
            entry["status"] = f"fel: HTTP {e.code}"
        except Exception as e:
            entry["status"] = f"fel: {type(e).__name__}"
        # Om hämtningen misslyckas: visa inte gammalt pris som "just nu"
        if entry["price"] is None and name in old and (old[name].get("price") or old[name].get("last_known_price")):
            entry["last_known_price"] = old[name].get("price") or old[name].get("last_known_price")
            entry["last_known_date"] = old[name].get("checked") if old[name].get("price") else old[name].get("last_known_date")
        shops.append(entry)
        time.sleep(2)  # var snäll mot apotekens servrar

    valid = [s for s in shops if s["price"] is not None and s["in_stock"] is not False]
    lowest = min(s["price"] for s in valid) if valid else None
    for s in shops:
        s["lowest"] = lowest is not None and s["price"] == lowest and s in valid
    # "Lägst pris just nu" får bara påstås när alla apotek har kunnat kontrolleras
    result = {"product": cfg["product"], "updated": now.isoformat(),
              "checked": sum(1 for s in shops if s["price"] is not None), "total": len(shops),
              "complete": all(s["price"] is not None for s in shops),
              "lowest_price": lowest, "shops": sorted(shops, key=lambda s: (s["price"] is None, s["price"] or 0, s["name"]))}

    print(f'\n{cfg["product"]}')
    for s in result["shops"]:
        p = f'{s["price"]:.2f} kr' if s["price"] is not None else "–"
        print(f'{"★" if s["lowest"] else " "} {s["name"]:<15} {p:>10}  {s["status"]}')
    if save:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Sparat: {out}")
    return bool(valid)


def arg(name):
    for i, a in enumerate(sys.argv):
        if a == name and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return None


def main():
    save = "--test" not in sys.argv
    if "--alla" in sys.argv:
        jobs = [(cfg, HERE / cfg["file"]) for cfg in PRODUCTS.values()]
    elif arg("--produkt"):
        key = arg("--produkt")
        if key not in PRODUCTS:
            print(f"Okänd produkt: {key}. Välj bland: {', '.join(PRODUCTS)}")
            return 2
        cfg = PRODUCTS[key]
        jobs = [(cfg, Path(arg("--ut")).resolve() if arg("--ut") else HERE / cfg["file"])]
    else:
        # Bakåtkompatibelt: utan --alla/--produkt körs GascolDuo som tidigare
        cfg = PRODUCTS["gascolduo"]
        out = Path(arg("--ut")).resolve() if arg("--ut") else HERE.parent / "site" / "data" / "priser.json"
        jobs = [(cfg, out)]
    ok = [run_product(cfg, out, save) for cfg, out in jobs]
    # Felkod om någon produkt saknar läsbart pris hos samtliga apotek, så att schemaläggaren larmar
    return 0 if all(ok) else 1


if __name__ == "__main__":
    sys.exit(main())
