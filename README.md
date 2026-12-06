# Daglig prisbevakning – GascolDuo och LaktasDuo

Hämtar priset från sju svenska apotek en gång per dygn och sparar resultatet:

| Produkt | Fil |
|---|---|
| GascolDuo 20 tabletter | `priser.json` |
| LaktasDuo 30 kapslar | `priser-laktasduo.json` |

Köpsidorna på Gasbesvär.se läser filerna och visar var priset är lägst.

- Körs automatiskt varje morgon (GitHub Actions, `.github/workflows/priser.yml`).
- Kan köras manuellt under fliken **Actions → Daglig prisuppdatering → Run workflow**.
- Apotek och produkter läggs till eller tas bort i `PRODUCTS` i `hamta_priser.py`.
- Apotekens robots.txt respekteras, och varje apotek får bara några anrop per dygn.
