# Infoskjerm-feed

Henter vær fra MET Norge og overskrifter fra RSS hver time, og lagrer dem i `feed.json`.
Infoskjermen til Fjordane Engineering henter filen herfra.

- `fetch_feed.py`: skriptet. Steder og nyhetskilder står øverst i filen.
- `.github/workflows/feed.yml`: timeplanen (hver time, minutt 17 UTC).

Kjør jobben for hånd: fanen **Actions**, velg **Oppdater feed**, trykk **Run workflow**.

Værdata: MET Norge (CC BY 4.0). Nyheter: overskrifter fra kildenes egne RSS-feeder.
