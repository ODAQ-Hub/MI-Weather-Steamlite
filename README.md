# MI-Weather-Steamlite

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://mi-weather.streamlit.app/)

🌦️ Laika ziņu aplikācija, veidota ar [Streamlit](https://streamlit.io). Prognozes nāk no [Open-Meteo](https://open-meteo.com) un [MET Norway](https://www.met.no/en); API atslēga nav vajadzīga.

## 🌐 Lietošana tiešsaistē

Aplikācija ir publicēta Streamlit Community Cloud, un to var lietot bez instalēšanas:

👉 **https://mi-weather.streamlit.app/**

1. Sānjoslā ievadi pilsētas nosaukumu (piem., "Rīga" vai "Liepāja").
2. Ja ir vairākas vietas ar tādu pašu nosaukumu, izvēlies īsto no saraksta.
3. Ar slīdni izvēlies, cik dienām rādīt prognozi (1–14).
4. Nospied **Atjaunot**, lai pieprasītu jaunus laika datus, kad pagājis attiecīgā avota atjaunošanas intervāls.

> Ja aplikācija kādu laiku nav lietota, Streamlit to iemidzina. Tad nospied **"Yes, get this app back up!"** un pagaidi dažas sekundes.

## Iespējas

- Pilsētas meklēšana (der arī latviski, piem., "Rīga"). Ja vietas nosaukums atkārtojas, var izvēlēties īsto
- Open-Meteo prognozi kešo 30 minūtes; MET Norway visām vietām konservatīvi kešo vismaz 3 stundas un ilgāk, ja to prasa `Expires` galvene. Atjaunošanas poga šos intervālus neapiet
- Avotus pieprasa atsevišķi; kļūmes gadījumā izmanto pieejamo avotu vai pēdējos saglabātos datus un parāda brīdinājumu. Ja saglabātu datu nav, parāda kļūdu
- Kešatmiņa ir kopīga viena lietotnes procesa sesijām un atrodas atmiņā; pēc restartēšanas vai vecāku ierakstu izņemšanas tā vairs nav pieejama. Vairāku procesu instalācijā intervālu ievērošanai vajadzīga kopīga, noturīga kešatmiņa
- Pēc pieprasījuma kļūdas atkārtotus mēģinājumus ierobežo; 429 atbildei ievēro arī `Retry-After` galveni, ja tā ir norādīta
- Pašreizējais laiks: temperatūra un kāda tā jūtas, mitrums, vējš ar virzienu, nokrišņi, spiediens
- Prognoze 1–14 dienām: katra diena atsevišķā rāmītī, kā arī detalizēta tabula (ar saullēktu un saulrietu)
- Temperatūras grafikā Open-Meteo ir nepārtraukta, MET Norway punktota līnija. MET Norway prognoze sniedzas līdz 9 dienām un var būt ar 6 stundu soli
  - nokrišņu grafikā stabiņu platums atbilst perioda ilgumam; Open-Meteo kontūras ir tumši zilas, MET Norway — zaļas
  - nokrišņu summas salīdzina vienāda garuma intervāliem, ja tas iespējams; intervāla garums redzams, uzbraucot grafikam
  - ja pieejams tikai MET Norway, dienas temperatūras un vēja maksimumi/minimumi aprēķināti no pieejamajiem punktiem; nepilnas dienas nokrišņu summa netiek izdomāta
  - saullēktu un saulrietu MET Norway rezerves režīmā aprēķina lokāli; polārajos apgabalos to var nebūt
  - dienas atdalītas ar vertikālām svītrām, un katrai otrajai dienai ir tumšāks fons
  - nakts laiks (no saulrieta līdz saullēktam) ir ēnots
  - bieza "0" līnija; temperatūras līnija ir 🟥 sarkana virs 0 °C un 🟦 zila zem 0 °C
  - 🟧 atzīme "Tagad"
- Karte ar pilsētas atrašanās vietu

Pilsētu meklēšanai joprojām izmanto Open-Meteo ģeokodēšanu. Ja tā nav pieejama un pilsēta nav kešatmiņā, prognozi izvēlēties nevar.

MET Norway dati tiek attēloti pārveidotā un daļēji apkopotā veidā. Avots: Norvēģijas Meteoroloģijas institūts, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Pirms lietošanas iepazīsties ar [MET Norway lietošanas noteikumiem](https://docs.api.met.no/doc/TermsOfService.html).

## Lokāla uzstādīšana un palaišana

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux
pip install -r requirements.txt
streamlit run weather_streamlit.py
```

Aplikācija atvērsies pārlūkā adresē http://localhost:8501.
