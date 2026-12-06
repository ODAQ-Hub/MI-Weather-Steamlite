# MI-Weather-Steamlite

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://mi-weather.streamlit.app/)

🌦️ Laika ziņu aplikācija, veidota ar [Streamlit](https://streamlit.io). Dati nāk no bezmaksas [Open-Meteo](https://open-meteo.com) API, tāpēc API atslēga nav vajadzīga.

## 🌐 Lietošana tiešsaistē

Aplikācija ir publicēta Streamlit Community Cloud, un to var lietot bez instalēšanas:

👉 **https://mi-weather.streamlit.app/**

1. Sānjoslā ievadi pilsētas nosaukumu (piem., "Rīga" vai "Liepāja").
2. Ja ir vairākas vietas ar tādu pašu nosaukumu, izvēlies īsto no saraksta.
3. Ar slīdni izvēlies, cik dienām rādīt prognozi (1–14).
4. Nospied **Atjaunot**, lai pieprasītu jaunus laika datus. Manuālu atjaunošanu var veikt ne biežāk kā reizi minūtē.

> Ja aplikācija kādu laiku nav lietota, Streamlit to iemidzina. Tad nospied **"Yes, get this app back up!"** un pagaidi dažas sekundes.

## Iespējas

- Pilsētas meklēšana (der arī latviski, piem., "Rīga"). Ja vietas nosaukums atkārtojas, var izvēlēties īsto
- Prognozes tiek saglabātas kešatmiņā 20 minūtes. Ja atjaunošana neizdodas, rāda pēdējo veiksmīgo prognozi tai pašai pilsētai un dienu skaitam ar brīdinājumu
- Kešatmiņa ir kopīga lietotnes sesijām un atrodas atmiņā; pēc lietotnes restartēšanas vai vecāku ierakstu izņemšanas tā vairs nav pieejama
- Pēc pieprasījuma kļūdas atkārtotus mēģinājumus ierobežo vismaz uz minūti; 429 atbildei ievēro arī `Retry-After` galveni, ja tā ir norādīta
- Pašreizējais laiks: temperatūra un kāda tā jūtas, mitrums, vējš ar virzienu, nokrišņi, spiediens
- Prognoze 1–14 dienām: katra diena atsevišķā rāmītī, kā arī detalizēta tabula (ar saullēktu un saulrietu)
- Temperatūras un nokrišņu grafiki pa stundām:
  - dienas atdalītas ar vertikālām svītrām, un katrai otrajai dienai ir tumšāks fons
  - nakts laiks (no saulrieta līdz saullēktam) ir ēnots
  - bieza "0" līnija; temperatūras līnija ir 🟥 sarkana virs 0 °C un 🟦 zila zem 0 °C
  - 🟧 atzīme "Tagad"
- Karte ar pilsētas atrašanās vietu

## Lokāla uzstādīšana un palaišana

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux
pip install -r requirements.txt
streamlit run weather_streamlit.py
```

Aplikācija atvērsies pārlūkā adresē http://localhost:8501.
