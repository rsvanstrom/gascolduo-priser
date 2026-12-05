# GascolDuo – daglig prisbevakning

Hämtar priset på GascolDuo (20 tabletter) från sju svenska apotek en gång per dygn
och sparar resultatet i `priser.json`. Sidan "Var kan jag köpa GascolDuo?" på Gasbesvär.se
läser filen och visar var priset är lägst just nu.

- Körs automatiskt varje morgon (GitHub Actions, `.github/workflows/priser.yml`).
- Kan köras manuellt under fliken **Actions → Daglig prisuppdatering → Run workflow**.
- Apotek läggs till eller tas bort i listan `SHOPS` i `hamta_priser.py`.
- Apotekens robots.txt respekteras, och varje apotek får bara några anrop per dygn.
