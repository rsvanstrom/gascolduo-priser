# Addeira – daglig prisbevakning

Hämtar priset på Addeiras produkter från sju svenska apotek en gång per dygn och sparar
en JSON-fil per produkt. Sajterna läser filerna och visar var priset är lägst just nu.

| Produkt | Fil | Används av |
|---|---|---|
| GascolDuo 20 tabletter | `priser.json` | Gasbesvär.se, sidan "Var kan jag köpa GascolDuo?" |
| OtoWax örspray 45 ml | `priser-otowax.json` | Öronvax.se, priskollen |

- Körs automatiskt varje morgon (GitHub Actions, `.github/workflows/priser.yml`).
- Kan köras manuellt under fliken **Actions → Daglig prisuppdatering → Run workflow**.
- Produkter och apotek läggs till eller tas bort i `PRODUCTS` i `hamta_priser.py`.
- Lokalt: `python3 hamta_priser.py --alla --test` skriver ut priserna utan att spara.
- Apotekens robots.txt respekteras, och varje apotek får bara några anrop per dygn.
