# TODO

Stan na 14 grudnia 2026, gałąź `main` (c5c4a81). Opis projektu jest w [README.md](README.md).

## Cel

Jeden łazik, który łączy oba mechanizmy:

| Zagrożenia | Mechanizm | Skąd łazik o nich wie |
|---|---|---|
| **Znane:** stromizna, ostre skały, piasek, cień, pył | reguły rozmyte (fuzzy logic) | z góry, od projektanta |
| **Niespodziewane:** deszcz meteorytów, burza z piorunami, lawina kamieni, osunięcie się ziemi | lęk warunkowy | z doświadczenia: kojarzy zdarzenie z sygnałem, który je poprzedził, i później reaguje na sam sygnał |

## Gdzie jesteśmy

Oba mechanizmy działają i są przebadane, ale każdy w osobnym łaziku. Trybu, który je łączy, jeszcze nie ma. Z czterech
niespodziewanych zagrożeń w samej symulacji działa jedno: deszcz meteorytów.

| Element | Stan |
|---|---|
| Wszystko z poprzedniego repozytorium: mapy Marsa i Atakamy, fizyka jazdy, homeostat, pamięć lęku, rój, badania | ✅ na `main` |
| Reguły rozmyte dla znanych zagrożeń (`fuzzy`) | ✅ na `main` |
| Deszcz meteorytów w symulacji: sygnał na niebie, lęk warunkowy, wygaszanie, schronienie (`emotional`, `swarm_emotional`) | ✅ na `main` |
| Animacje 3D czterech niespodziewanych zagrożeń (Wiktor) | ✅ na `main`, ale to tylko obraz: nie wpływają na symulację |
| Mapa z wąwozami | 🟡 na gałęzi `robert`, niescalona; próbne scalenie działa (etap 1) |
| Burza z piorunami, lawina i osunięcie w symulacji | ❌ są tylko animacje |
| Tryb łączony: reguły rozmyte i lęk warunkowy w jednym łaziku | ❌ nie ma; prototyp poza repozytorium działa (etap 2) |
| Badania trybu łączonego | ❌ |

## Kolejność prac

| Etap | Co daje | Czego wymaga |
|---|---|---|
| 1. Mapa z wąwozami na `main` | teren, na którym lawina i osunięcie mają sens | – |
| 2. Tryb łączony | docelowy łazik, na początek z deszczem meteorytów | – |
| 3. Pozostałe niespodziewane zagrożenia w symulacji | łazik może się ich uczyć | etap 1 (lawina, osunięcie) |
| 4. Badania | odpowiedź, czy połączenie jest lepsze niż każdy mechanizm osobno | etap 2, w pełnej wersji także 3 |
| 5. Porządki | – | – |

Etapy 1 i 2 nie zależą od siebie, można je robić równolegle.

## Etap 1. Mapa z wąwozami na `main`

Gałąź `robert` ma generator terenu (`--map procedural`) i sieć wąwozów (`--gorges`). Powstała przed meteorytami i
animacjami, więc ich nie ma.

Próbne scalenie w kopii poza repozytorium działa: w przeglądarce widać wąwóz, łazika, schronienia i deszcz meteorytów z
symulacji. Przechodzą wszystkie testy JS (31) i 305 z 311 testów Pythona. Z pozostałych 6 trzy nie przechodzą już na
gałęzi, a w trzech wystarczy poprawić oczekiwany wynik.

- [ ] **Scalić z `main`.** Konflikty są w 9 plikach: `README.md`, `root/run.py`, `server/server.py`,
  `server/terrain_data.py`, `src/model/model.py`, `tests/test_server_simulation_api.py`, `RoverLayer.js`,
  `TerrainScene.js` i `TerrainRenderer.js`. Wystarczy połączyć obie strony, z trzema wyjątkami:
  - `README.md`: zostaje wersja z `main`, a opis wąwozów trafia do rozdziału 6.11;
  - `TerrainScene.js`: zostaje oświetlenie z gałęzi, ale pola `hemiLight` i `sunLight` muszą istnieć, bo przyciemnia je
    animacja burzy;
  - `server/server.py`: ręczna lista `STATIC_FILES` z `main` znika, bo gałąź sama znajduje pliki strony.
- [ ] **Poprawić 3 testy po scaleniu:** `test_disabled_procedural_output_matches_pre_gorge_baseline` (nowy skrót
  konfiguracji), `test_non_gorge_payload_keeps_its_existing_shape` (doszło pole `shelters`) i
  `test_every_imported_viewer_module_is_served` (sprawdza usuniętą listę plików).
- [ ] **Naprawić generator.** Na gałęzi nie przechodzą 3 testy w `tests/test_procedural_gorges.py`:
  `test_gorge_dimensions_and_wall_thickness[20-0-full-1]` oraz `test_gorge_floor_edges_and_ramp_landings` dla `14-full`
  i `17-full`. Dokument gałęzi podaje, że przechodzą wszystkie; sprawdzono na Pythonie 3.13 z bibliotekami z `uv.lock`.
  Przyczyna to `RuntimeError` w `src/environment/gorge_heights.py`, gdy nie ma miejsca na łagodną rampę. Na mapach 50×50
  z ziarnami 0–99 generator zatrzymuje się dla 14, 17, 29 i 34 (`full`) oraz 29 (`partial`).
- [ ] **Dopasować scenariusze do wąwozu.** Dziś go nie widzą: *Carve ravine* nie daje żadnego efektu, lawina i osunięcie
  odtwarzają się na płaskim terenie obok, a w scenariuszach meteorytów i burzy łazik wjeżdża w wąwóz i znika za ścianą
  (sprawdzone na ziarnie 7). Scenariusze zmieniają wysokość pojedynczych pól (`TerrainRenderer.setHeight`), a wąwóz z
  gałęzi jest jedną siatką. Najlepiej, żeby korzystały z gotowego wąwozu, zamiast wycinać własny.
- [ ] **Rozsunąć panele.** Panel wąwozów zasłania dół panelu scenariuszy: w `server/styles.css` oba są przypięte do
  lewego dolnego rogu.
- [ ] **Ustalić, co w wąwozie jest schronieniem.** Dziś to bezpieczny regolit przy głazach lub stromej ścianie. Na dnie
  wąwozu takich pól jest tylko 4–8% (sprawdzone na 6 mapach), choć ściany zasłaniają tam część nieba.
- [ ] **Poprawić `--config`:** w `simulate` i `batch-run` z gałęzi flaga `--gorges` ma wartość domyślną „wyłączone” i
  nadpisuje nią zapisaną konfigurację.

**Gotowe, gdy:** ziarna 0–99 generują się w obu wariantach, wszystkie testy przechodzą na `main`, a lawina i osunięcie
odtwarzają się w prawdziwym wąwozie.

## Etap 2. Tryb łączony

Nazwa robocza: `hybrid`. Teren ocenia jak `fuzzy`, na sygnał reaguje jak `emotional`.

- [ ] **Dodać tryb:** `NAVIGATION_MODES` w `config/config.py`, `NavigationMode` w `src/navigation/types.py`, klasa i
  wpis w `STRATEGY_CLASSES` w `src/navigation/strategies.py`, listy `choices` w `root/run.py` i `root/batch_run.py`,
  opis flagi w `server/server.py`, kolor w `src/analytics/plots.py`.
- [ ] **Rozdzielić przełącznik lęku** w `src/agents/rover.py`. Dziś `emotional_enabled` włącza naraz lęk przed terenem i
  lęk przed sygnałem, a tryb łączony potrzebuje tylko drugiego.
- [ ] **Połączyć reakcje:** koszt trasy i odwrót z `FuzzyStrategy`, reakcja na niebo z `EmotionalStrategy`.
- [ ] **Ustalić pierwszeństwo.** Propozycja: ucieczka przed trwającym zdarzeniem → odwrót z groźnego terenu → reakcja na
  sam sygnał → ładowanie → dalsza jazda. Dziś odwrót wyprzedza sygnał tylko wtedy, gdy wynika z wyuczonego lęku
  (`observation.retreat_required`), a odwrót z reguły rozmytej z sygnałem przegrywa.
- [ ] **Dodać punkt odniesienia: `fuzzy` bez reguły o znaku na niebie.** Obecny `fuzzy` zna ten znak z góry, więc deszcz
  meteorytów nie jest dla niego niespodziewany.
- [ ] **Napisać testy:** bez meteorytów tryb łączony jedzie dokładnie tak jak `fuzzy`; z meteorytami uczy się znaku i go
  zapomina; reakcje mają ustalone pierwszeństwo; pozostałe tryby się nie zmieniają
  (`tests/test_regression_baseline.py`).
- [ ] **Dopisać tryb do README:** 1.3, 4.2, 8.1 i 8.6.

**Gotowe, gdy:** powyższe testy przechodzą, a `uv run server --navigation-mode hybrid --rovers 1 --meteors` działa w
podglądzie 3D.

### Wyniki prototypu

Najprostsza wersja tego trybu, około 50 zmienionych linii w kopii poza repozytorium, już działa. Przeżywalność w
protokole `study --parts conditioning`, po 60 przejazdów na mapę, ziarna kalibracyjne 0–59:

| Łazik | Mars: deszcz jak dziś | Mars: 4× silniejszy | Atakama: deszcz jak dziś | Atakama: 4× silniejszy |
|---|---:|---:|---:|---:|
| `emotional`: wszystkiego się uczy | 47% | 27% | 50% | 35% |
| `fuzzy` bez reguły o znaku: zna tylko teren | 95% | 73% | 95% | 72% |
| `fuzzy` z regułą: wie wszystko z góry | 90% | 83% | 95% | 83% |
| **tryb łączony** | **92%** | **90%** | **97%** | **85%** |

- **Znane zagrożenia:** tryb łączony radzi sobie tak jak `fuzzy`. Bez meteorytów oba jadą dokładnie tak samo (24 z 24
  przejazdów).
- **Niespodziewane zagrożenia:** lęk warunkowy pomaga, gdy są groźne. Przy dzisiejszym deszczu `fuzzy` bez reguły o
  znaku i tak przeżywa 95% misji, więc nie ma czego poprawiać. Przy deszczu 4 razy silniejszym (8 uderzeń na krok
  zamiast 2) tryb łączony przeżywa częściej na obu mapach (test McNemara: p = 0,006 na Marsie, p = 0,039 w Atakamie).
- **Fałszywe alarmy:** tryb łączony stoi w schronieniu o połowę krócej niż `fuzzy` z regułą (1,3–1,6 kroku zamiast 2,9).

To wynik wstępny: ziarna kalibracyjne, bez poprawki na liczbę porównań. Rozstrzygnie dopiero etap 4.

## Etap 3. Pozostałe niespodziewane zagrożenia w symulacji

Żeby łazik mógł się bać burzy z piorunami, lawiny i osunięcia, muszą one stać się zdarzeniami w Pythonie, tak jak deszcz
meteorytów. Sygnały i reakcje są opisane w [docs/scenariusze_odruchy.md](docs/scenariusze_odruchy.md) (S2–S4).

| Zagrożenie | Sygnał | Skutek | Reakcja na sygnał | Największa trudność |
|---|---|---|---|---|
| Burza z piorunami | niebo ciemnieje, rośnie pole elektryczne | spalona elektronika | tryb bezpieczny: stop, maszt w dół | burza pyłowa jest dziś nieruchomą klasą terenu, a łazik nie ma czujnika pola ani stanu elektroniki |
| Lawina kamieni | dudnienie i drgania | uszkodzony kadłub, zasypana droga | wyjazd z wąwozu | pole przy stromej ścianie to dziś schronienie przed meteorytami, a przy lawinie najgorsze miejsce |
| Osunięcie się ziemi | przechył, koła tracą podparcie | upadek, wywrócenie, oberwana krawędź | cofnięcie na ostatnie pewne pole | zdarzenie obejmuje jedno pole i trwa ułamek sekundy |

- [ ] **Uogólnić zdarzenia.** `EnvironmentEvents` (`src/environment/events.py`) obsługuje tylko meteoryty. Każdy rodzaj
  potrzebuje własnego sygnału, strefy, skutku, harmonogramu i fałszywego alarmu.
- [ ] **Osobne skojarzenie i osobna reakcja dla każdego sygnału.** Dziś pamięć sygnałów (`cue_memory` w
  `src/agents/rover.py`) zna tylko barwę nieba, a reakcja jest zawsze ta sama: zwolnić, a przy silnym lęku schować się.
- [ ] **Teren zmienny w trakcie misji** (głazy po lawinie, oberwana krawędź). Dziś zbiór pól przejezdnych
  (`traversable_cells` w `src/model/model.py`) jest stały, a serwer wysyła teren raz na ziarno
  (`server/simulation_runtime.py`).
- [ ] **Ustalić skalę czasu.** W animacjach łazik ma na reakcję od 0,45 do 1 s, a jeden krok symulacji to przejazd przez
  pole wielkości 20–50 m. Sygnał musi więc trwać kilka kroków, tak jak 3 kroki ostrzeżenia przed meteorytami.
- [ ] **Podłączyć animacje do symulacji.** Dziś odtwarza je osobny łazik sterowany w JS. Zdarzenia z Pythona powinny
  uruchamiać te same efekty, tak jak `EnvironmentLayer.js` pokazuje uderzenia meteorytów.
- [ ] **Flagi, miary i testy** dla każdego zagrożenia. Z wyłączonymi zdarzeniami wyniki mają zostać takie jak dziś.

Najprościej zacząć od burzy z piorunami: nie wymaga wąwozów ani zmian terenu.

**Gotowe, gdy:** każde z czterech zagrożeń można włączyć flagą i z panelu, a łazik po kilku zdarzeniach reaguje na sam
sygnał i przestaje, gdy sygnał niczego już nie zapowiada.

## Etap 4. Badania

- [ ] **Wzmocnić zagrożenie** w protokole `conditioning` (`CONDITIONING_METEOR` w `root/study.py`). Przy 2 uderzeniach
  na krok zysku z uczenia nie widać, przy 8 już tak (wyniki prototypu w etapie 2).
- [ ] **Dodać tryb do badań:** `VARIANTS` w `root/analyze.py`, `SWARM_CONDITIONS`, `CONDITIONING_CONDITIONS` i
  `CONDITIONING_COMPARISONS` w `root/study.py`.
- [ ] **Porównać pięć łazików:** zwykły (`online`), `fuzzy` bez reguły o znaku (zna tylko teren), `fuzzy` z regułą (wie
  wszystko z góry), `emotional` (wszystkiego się uczy) i tryb łączony. Osobno: tryb łączony z lękiem także przed
  terenem.
- [ ] **Objąć badaniem misję z celami.** Dziś część `conditioning` bada tylko eksplorację.
- [ ] **Policzyć wyniki końcowe** na mapach odłożonych (ziarna od 1000), na Marsie, Atakamie i mapie z wąwozami, z
  testami parowanymi i poprawką Holma. Parametry dobierać wyłącznie na ziarnach 0–99.

**Tezy do sprawdzenia:**

1. na znanym terenie tryb łączony przeżywa nie rzadziej niż `fuzzy` i częściej niż `emotional`;
2. przy niespodziewanych zagrożeniach traci mniej niż `fuzzy` bez reguły o znaku;
3. po fałszywych alarmach marnuje mniej kroków niż `fuzzy` ze stałą regułą.

## Etap 5. Porządki

- [ ] `show_map.py`: usunąć `print("aaaa…")` z początku `visualize_map`.
- [ ] `pyproject.toml`: nazwa i opis są jeszcze z poprzedniego repozytorium.
- [ ] `root/batch_run.py`: komunikat każe czekać na `TODO(Karol)`, choć wszystkie strategie już istnieją.
- [ ] `root/run.py`: rozstrzygnąć, czy `TODO(Marek)` (gotowe zestawy misji na prezentację) jest jeszcze potrzebne.
- [ ] `config/cli.py`: opis modułu mówi, że `study` ma te same flagi meteorytów, a ich nie ma.
- [ ] Uruchamiać testy i `ruff` automatycznie przy każdym pull requeście. Repozytorium nie ma dziś CI.
- [ ] Ustalić, gdzie trzymać raporty z badań: README podaje liczby z `results/`, a tego folderu nie ma w gicie.
- [ ] Odświeżyć raporty PDF w `report/` (są z 20 listopada, sprzed meteorytów i animacji) oraz zrzuty ekranu
  `report/figures/aplikacja*.png`.

## Do ustalenia w zespole

1. **Czy tryb łączony ma się bać także terenu?** Propozycja: na początek nie. W prototypie nie dało to istotnej różnicy
   (Mars 92% bez lęku przed terenem i 97% z nim, Atakama 97% w obu wersjach).
2. **Lęk czy odruch przy burzy z piorunami?** Cel mówi o lęku warunkowym, a opis scenariusza S2 w
   [docs/scenariusze_odruchy.md](docs/scenariusze_odruchy.md) uznaje za konieczny odruch bezwarunkowy, bo trafień jest
   za mało, żeby się nauczyć. Propozycja: uczyć się lęku przed wczesnym sygnałem (ciemniejące niebo), a odruch zostawić
   na ostatnią chwilę.
3. **Czy odruchy i automatyzacja (Bielecki 2014) mają wejść do symulacji w Pythonie,** czy zostają w animacjach?
   Propozycja: zostawić w animacjach do końca etapu 4.
