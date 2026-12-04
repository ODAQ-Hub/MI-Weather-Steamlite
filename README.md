# MI-Weather-Steamlite

🌦️ Laika ziņu aplikācija, veidota ar [Streamlit](https://streamlit.io). Dati nāk no bezmaksas [Open-Meteo](https://open-meteo.com) API, tāpēc API atslēga nav vajadzīga.

## Iespējas

- Pilsētas meklēšana (der arī latviski, piem., "Rīga"). Ja vietas nosaukums atkārtojas, var izvēlēties īsto
- Pašreizējais laiks: temperatūra un kāda tā jūtas, mitrums, vējš ar virzienu, nokrišņi, spiediens
- Prognoze 1–14 dienām ar detalizētu tabulu (arī saullēkts un saulriets)
- Temperatūras un nokrišņu grafiki pa stundām
- Karte ar pilsētas atrašanās vietu

## Uzstādīšana un palaišana

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux
pip install -r requirements.txt
streamlit run weather_streamlit.py
```

Aplikācija atvērsies pārlūkā adresē http://localhost:8501.
