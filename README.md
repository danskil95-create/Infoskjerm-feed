# Infoskjerm-feed

Henter vær fra MET Norge og overskrifter fra RSS hver time, og lagrer dem i `feed.json`.
Infoskjermen til Fjordane Engineering henter filen herfra.

- `fetch_feed.py`: skriptet. Steder og nyhetskilder står øverst i filen.
- `.github/workflows/feed.yml`: timeplanen (hver time, minutt 17 UTC).

Kjør jobben for hånd: fanen **Actions**, velg **Oppdater feed**, trykk **Run workflow**.

## FEMAC-skjermen

Samme opplegg for infoskjermen til FEMAC, i egne filer:

- `fetch_femac.py`: vær for Førde, Skei og Bergen, vind og bølger til havs (MET locationforecast og oceanforecast) og overskrifter. Lagrer `femac.json`.
- `.github/workflows/femac.yml`: timeplanen (hver time, minutt 23 UTC). Kjør for hånd under **Actions**, **Oppdater FEMAC-feed**.

RSS-adressene til Offshore.no og E24 er ikke bekreftet. Loggen fra en kjøring viser hvilke kilder som svarte.

Værdata: MET Norge (CC BY 4.0). Nyheter: overskrifter fra kildenes egne RSS-feeder.
