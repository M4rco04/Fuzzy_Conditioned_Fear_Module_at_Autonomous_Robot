# TODO

Stan na 18 grudnia 2026, lokalna gałąź `feature/gorge-map`: `main` (c5c4a81) z gałęzią `robert` i zmianami opisanymi
niżej. Gałęzi nie ma jeszcze na `main`. Opis projektu jest w [README.md](README.md).

## Cel

Jeden łazik, który łączy oba mechanizmy:

| Zagrożenia | Mechanizm | Skąd łazik o nich wie |
|---|---|---|
| **Znane:** stromizna, ostre skały, piasek, cień, pył | reguły rozmyte (fuzzy logic) | z góry, od projektanta |
| **Niespodziewane:** deszcz meteorytów, burza z piorunami, lawina kamieni, osunięcie się ziemi | lęk warunkowy (na sygnał) | ucieczkę ma zaprogramowaną, ale uruchamia ją dopiero lęk przed sygnałem, który z doświadczenia skojarzył z zagrożeniem |

Projekt opiera się na lęku warunkowym z artykułów Bieleckich (2017, 2025). Z modelu automatyzacji (Bielecki 2014)
bierze podział na odruch bezwarunkowy (zaprogramowana ucieczka: do skał albo od ściany) i
warunkowy (wyuczony sygnał budzi lęk i stres, a te uruchamiają ucieczkę); teorię opisuje README 2.6. Automatyzacji czynnościowej, czyli
łańcuchów odruchów warunkowych, w nim nie ma.

## Gdzie jesteśmy

Taki łazik już jest: tryb `hybrid` ocenia teren regułami rozmytymi i uczy się bać sygnałów zagrożeń nagłych. Wszystkie
cztery działają w symulacji: deszcz meteorytów, burza z piorunami, lawina kamieni i osunięcie krawędzi. Każde ma własny
sygnał: łazik uczy się każdego osobno i przestaje się go bać, gdy sygnał niczego już nie zapowiada. Wszystkie cztery
naraz policzono na trzech mapach (część `hazards` badania, ostatnio 18 grudnia, wyniki w etapie 4); szczegółowe testy
każdego zagrożenia ([docs/plan_testow_zagrozen.md](docs/plan_testow_zagrozen.md)) czekają na uruchomienie.

| Element | Stan |
|---|---|
| Wszystko z poprzedniego repozytorium: mapy Marsa i Atakamy, fizyka jazdy, homeostat, pamięć lęku, rój, badania | ✅ na `main` |
| Reguły rozmyte dla znanych zagrożeń (`fuzzy`) | ✅ na `main` |
| Deszcz meteorytów w symulacji: znak na niebie, lęk warunkowy, wygaszanie, schronienie | ✅ na `main` |
| Pole rażenia meteorytu: trafienie centralne niszczy łazika, odłamki sięgają 3 pól | ✅ na `feature/gorge-map` |
| Tryb łączony `hybrid` | ✅ na `feature/gorge-map` |
| Ładowanie: łazik nie ładuje się przy burzy pyłowej, jeśli bateria starczy na odjazd | ✅ na `feature/gorge-map` |
| Mapa z wąwozami (gałąź `robert`) | ✅ scalona na `feature/gorge-map`; lawina i osunięcie z symulacji korzystają z jej ścian, pokazy jeszcze nie |
| Animacje Wiktora: deszcz meteorytów działa na łazika symulacji, burza, osunięcie i lawina pokazują lęk warunkowy | ✅ na `feature/gorge-map` |
| Burza z piorunami, lawina i osunięcie w symulacji: flagi, przyciski, sygnały, lęk warunkowy, zmienny teren | ✅ na `feature/gorge-map` |
| Badania trybu łączonego | 🟡 deszcz meteorytów policzony (`--parts meteors`), wszystkie cztery zagrożenia naraz na trzech mapach (`--parts hazards`); szczegółowe testy z planu czekają na uruchomienie |

## Kolejność prac

| Etap | Co daje | Czego wymaga | Stan |
|---|---|---|---|
| 1. Mapa z wąwozami | teren, na którym lawina i osunięcie mają sens | – | prawie gotowe |
| 2. Tryb łączony | docelowy łazik, na początek z deszczem meteorytów | – | gotowe |
| 3. Pozostałe niespodziewane zagrożenia w symulacji | łazik może się ich uczyć | etap 1 (lawina, osunięcie) | gotowe |
| 4. Badania | odpowiedź, czy połączenie jest lepsze niż każdy mechanizm osobno | etap 2, w pełnej wersji także 3 | w toku; wszystkie zagrożenia naraz policzone, szczegółowe testy z planu czekają |
| 5. Porządki | – | – | w toku |

Najpierw trzeba przejrzeć `feature/gorge-map` i scalić ją z `main`.

## Etap 1. Mapa z wąwozami

Gałąź `robert` ma generator terenu (`--map procedural`) i sieć wąwozów (`--gorges`). Na `feature/gorge-map` jest scalona
z meteorytami i animacjami.

- [x] **Scalić** (045df0f). Konflikty w 9 plikach rozwiązane zgodnie z planem: opis wąwozów w README 6.11, oświetlenie z
  gałęzi z polami `hemiLight` i `sunLight`, bez ręcznej listy `STATIC_FILES`.
- [x] **Poprawić 3 testy po scaleniu:** nowy skrót konfiguracji, pole `shelters` w danych terenu i usunięta lista
  plików.
- [x] **Naprawić generator** (601ca9f). Gdy układ wąwozów nie daje się dokończyć, generator losuje kolejny z tego samego
  ziarna, do 20 razy. Z 1400 map 1353 są identyczne jak wcześniej, a 47 błędnych działa po 2–3 próbach.
- [x] **Rozsunąć panele** i **poprawić `--config`** (819b559): `--gorges` i `--gorge-extent` nadpisują zapisaną
  konfigurację tylko wtedy, gdy je podano.
- [ ] **Dopasować pokazy do wąwozu.** Lawina i osunięcie z symulacji (przyciski *In the simulation*) spadają już ze
  ścian wąwozu z mapy. Pokazy (*Demonstrations*) nadal wycinają własny wąwóz (*Carve ravine*) obok swojego łazika, bo
  wąwóz z mapy jest jedną siatką. Najlepiej, żeby i one korzystały z gotowego wąwozu.
- [x] **Ustalić, co w wąwozie jest schronieniem.** Tylko bezpieczny regolit przy dużych głazach (`Boulders`); stroma
  ściana nie osłania. Na mapach z wąwozami zostaje przez to połowa schronień, na Marsie 89%, na Atakamie 71%
  (ziarna 1000–1009).
- [ ] **Nachylenie na mapach generowanych.** Generator nadaje nachylenie niezależnie od klasy terenu, więc bezpieczny
  regolit bywa stromy. Dlatego 65–88% łazików z lękiem uczy się tam bać bezpiecznego gruntu.
- [ ] **Poprawić raport `uv run validate`.** Zdanie, że kontrole a–d przechodzą na mapach generowanych, nie jest prawdą
  dla ziaren 25 i 60 (`full`): nie ma przejazdu z południa na północ, choć prawie cały przejezdny teren jest połączony.
  Na mniejszych mapach kontrole przejazdu zawodzą częściej: 5–10% przy 20–40 polach i 18% przy 16.

**Gotowe, gdy:** wszystkie testy przechodzą na `main`, a lawina i osunięcie odtwarzają się w prawdziwym wąwozie.

## Etap 2. Tryb łączony

Tryb `hybrid` ocenia teren tak jak `fuzzy`, a na zagrożenia nagłe i ich sygnały reaguje tak jak `emotional` (lęk
warunkowy). Sam `fuzzy` od 18 grudnia nie reaguje na zagrożenia nagłe wcale.

- [x] **Dodać tryb** w `config/config.py`, `src/navigation/types.py`, `src/navigation/strategies.py`, `root/run.py`,
  `root/batch_run.py`, `server/server.py` i `src/analytics/plots.py`.
- [x] **Rozdzielić przełącznik lęku.** W `src/agents/rover.py` są dwa: `terrain_fear_enabled` (lęk przed terenem, tylko
  `emotional` i `swarm_emotional`) i `sky_fear_enabled` (lęk przed znakiem, także `hybrid`).
- [x] **Połączyć reakcje.** `HybridStrategy` to `FuzzyStrategy` z reakcją na zagrożenia nagłe z `EmotionalStrategy`.
- [x] **Ustalić pierwszeństwo.** Kolejność: zdarzenie na niebie (deszcz w zasięgu albo wyuczony znak), potem ładowanie,
  odwrót z groźnego terenu i dalsza jazda. Droga do schronienia omija pola, z których łazik by się wycofał. Gdy żadne
  znane schronienie nie leży w zasięgu 6 ruchów, łazik jedzie dalej z zadaniem, bo stanie w polu przed niczym nie
  chroni. Na mapach 100–249 jazda dalej dała 46,7% przeżyć, a czekanie w miejscu 38,2% (p < 0,0001; jeszcze przy
  dawnej regule schronienia).
- [x] **Punkt odniesienia `fuzzy` bez reguły o znaku.** Do 18 grudnia był nim sam tryb `fuzzy`: jego reguły nie znają
  znaku, a chował się dopiero, gdy meteoryty spadały. Od 18 grudnia `fuzzy` nie reaguje na zagrożenia nagłe wcale. W
  `study --parts meteors` łazikowi `fuzzy` odpowiada warunek *No sky response*, czyli łazik bez żadnej reakcji na niebo.
- [x] **Testy:** bez meteorytów `hybrid` jedzie dokładnie tak jak `fuzzy`, uczy się znaku i go zapomina
  (`tests/test_conditioned_fear_behavior.py`), a badanie liczy się poprawnie (`tests/test_study_conditioning.py`).
  Wzorzec regresji (`tests/test_regression_baseline.py`) zapisano na nowo, bo zmiana ładowania dotyczy wszystkich
  trybów.
- [x] **Opisać tryb w README.**

## Etap 3. Pozostałe niespodziewane zagrożenia w symulacji

Żeby łazik mógł się bać burzy z piorunami, lawiny i osunięcia, muszą one stać się zdarzeniami w Pythonie, tak jak deszcz
meteorytów. Sygnały i reakcje są opisane w [docs/scenariusze_lek_warunkowy.md](docs/scenariusze_lek_warunkowy.md)
(S2–S4).

| Zagrożenie | Sygnał | Skutek | Ucieczka wywołana lękiem warunkowym |
|---|---|---|---|
| Burza z piorunami (`--storms`) | ciemne, fioletowe niebo | piorun: kadłub −35, bateria −15; prąd w gruncie do 2 pól | do skał przed pierwszym piorunem; tam piorun nie bije w łazika |
| Lawina kamieni (`--rockfalls`) | drgania gruntu na dnie wąwozu | kamień ze ściany wąwozu: kadłub −30, obok −8; nowe głazy | odjazd od ściany przed pierwszym kamieniem |
| Osunięcie krawędzi (`--collapses`) | przechył i pękanie | upadek: wywrotka, kadłub −30, koła −20; krawędź staje się stromym zboczem | zjazd z krawędzi, zanim się oberwie |

- [x] **Przerobić animacje z modelu odruchów na lęk warunkowy.** Deszcz meteorytów z panelu działa na łazika symulacji.
  Burza, osunięcie i lawina to pokazy: za pierwszym razem łazik obrywa i zapamiętuje okoliczności, a następnym razem
  wycofuje się w porę.
- [x] **Uogólnić zdarzenia.** Wspólna maszyna zdarzeń (`HazardEvents` w `src/environment/events.py`): sygnał, strefa,
  skutek, harmonogram, fałszywy alarm i własny strumień losowy każdego zagrożenia. Meteoryty i burza nigdy nie trwają
  naraz. Dno wąwozu, podnóże i krawędź ściany wyznacza `src/environment/relief.py`.
- [x] **Osobne skojarzenie i osobna reakcja dla każdego sygnału.** Ciemne niebo burzy łazik uczy się osobno od znaku
  przed meteorytami (dwa wzorce w `cue_memory`), drgania i przechył mają własne skojarzenia (`src/agents/cues.py`).
  Reakcje: do skał przed niebem, od ściany przed gruntem (`src/navigation/walls.py`); grunt ma pierwszeństwo przed
  niebem, a niebo przed ładowaniem. Udana ucieczka nie wygasza lęku: drgania i przechył łączą się z zagrożeniem także
  wtedy, gdy łazik tylko je widział.
- [x] **Teren zmienny w trakcie misji.** `MarsSimulation.change_terrain` zmienia klasę pola (głaz po lawinie, oberwana
  krawędź), odświeża pola przejezdne, schronienia, dna wąwozów i podnóża ścian, a kamery czytają zmienione pole od nowa.
  Serwer wysyła teren na nowo po każdej zmianie (`terrain_version`).
- [x] **Ustalić skalę czasu.** Sygnał trwa kilka kroków: 3 przed burzą (jak przed meteorytami), 2 przed lawiną i
  osunięciem.
- [x] **Podłączyć pokazy do symulacji.** Osiem przycisków *In the simulation* wywołuje zdarzenia w Pythonie
  (`POST /api/simulation/hazard`), a `EnvironmentLayer.js` pokazuje pioruny, spadające kamienie, oberwaną krawędź i
  zmiany terenu. Pokazy (*Demonstrations*) zostają jako objaśnienie algorytmu.
- [x] **Flagi, miary i testy** dla każdego zagrożenia: `--storms`, `--rockfalls`, `--collapses` z wyzwalaczem,
  częstością, harmonogramem i strefą oraz `--steep-fall-probability`; miary w `src/analytics/metrics.py`; testy w
  `tests/test_storms.py`, `tests/test_wall_hazards.py` i `tests/test_hazard_integration.py` (406 testów Pythona i 54
  testy JS przechodzą). Z włączonymi, ale niewywołanymi zagrożeniami wyniki są takie jak bez nich.

**Gotowe, gdy:** każde z czterech zagrożeń można włączyć flagą i z panelu, a łazik po pierwszym zdarzeniu reaguje na
sam sygnał (od 17 grudnia uczenie w jednej próbie) i przestaje, gdy sygnał niczego już nie zapowiada.

## Etap 4. Badania

- [x] **Wzmocnić zagrożenie.** Meteoryt ma pole rażenia: trafienie centralne niszczy łazika, a odłamki odbierają 35
  punktów kadłuba na sąsiednim polu, 8,75 dwa pola dalej i 3,89 trzy pola dalej. Część `meteors` badania sprawdza
  od 1 do 8 meteorytów na krok. Domyślnie zostają 2 na krok (16 na deszcz), bo przy tej gęstości reakcje różnią się
  najbardziej.
- [x] **Przeżycie przy rosnącej liczbie meteorytów** (`uv run study --parts meteors`, mapy odłożone): wyniki niżej.
- [ ] **Dodać tryb do pozostałych badań:** `VARIANTS` w `root/analyze.py`, `SWARM_CONDITIONS` i
  `CONDITIONING_CONDITIONS` w `root/study.py`.
- [ ] **Porównać pełne łaziki:** zwykły (`online`), `fuzzy`, `emotional` i tryb łączony, także z lękiem przed terenem.
  Część `meteors` porównuje tylko reakcje na niebo przy tych samych regułach dla terenu; część `hazards` porównuje
  cztery pełne łaziki przy wszystkich zagrożeniach (wyniki niżej). Brakuje trybu łączonego z lękiem przed terenem.
- [ ] **Objąć badaniem misję z celami.** Części `conditioning` i `meteors` badają tylko eksplorację; część `hazards`
  obejmuje też dojście do celu.
- [ ] **Policzyć wyniki na mapie z wąwozami**, z testami parowanymi i poprawką Holma. Parametry dobierać wyłącznie na
  ziarnach 0–99. Część `hazards` liczy je przy wszystkich zagrożeniach naraz; brakuje porównania bez zagrożeń nagłych.
- [x] **Uczenie lęku warunkowego w jednej próbie** (decyzja z 17 grudnia): jedno sparowanie sygnału z meteorytem,
  piorunem, kamieniami albo oberwaną krawędzią wystarcza, żeby sam sygnał podniósł stres i wywołał ucieczkę. Tempo
  uczenia `ConditionedFearConfig.learning_rate` 0,35 → 0,75 (jedna para: V = 0,75, powyżej progu reakcji 0,5; druga
  0,94; dwa sygnały bez zagrożenia sprowadzają V poniżej progu: 0,6, 0,48). Warunkowanie lęku w jednej próbie opisują
  Fanselow (1990) i Maren (2001).
- [x] **Łazik `fuzzy` bez odruchu** (decyzja z 18 grudnia): `fuzzy` nie ma modułu lęku, więc nie reaguje na żadne
  zagrożenie nagłe, ani na sygnał, ani na samo zagrożenie (nie ucieka do skał przed meteorytami i piorunami ani od
  ściany przed kamieniami i pękającą krawędzią). Ucieczkę mają tylko `emotional`, `swarm_emotional` i `hybrid`, a od 28
  grudnia uruchamia ją tylko lęk warunkowy, więc porównanie `hybrid`–`fuzzy` pokazuje zysk z samego lęku warunkowego.
- [x] **Ucieczkę uruchamia tylko lęk warunkowy** (decyzja z 28 grudnia): odruch, czyli ucieczka do skał albo od ściany,
  nie włącza się już na samo zagrożenie. Wyuczony sygnał budzi lęk (V ≥ 0,5) i stres, a te uruchamiają ucieczkę do
  końca zagrożenia; bez wyuczonego sygnału są tylko obrażenia i stres. Ustawienie `unconditioned_response` i warunki
  badań „tylko lęk bezwarunkowy” usunięto, bo bez warunkowania łazik już nie ucieka.
- [x] **Policzyć ponownie części `conditioning`, `meteors` i `hazards`** oraz poprawić README 9.3 i
  `report/sprawozdanie.tex`: zrobione 28 grudnia, po 200 ziaren na mapę; stare wyniki usunięte.
- [x] **Silne lęki przed terenem wygasają wolniej** (decyzja z 18 grudnia): lęk słabnie o 0,005 · (1 − 0,8 · I) swojej
  wartości na krok (`fear_decay` i nowe `fear_persistence` = 0,8), więc im jest silniejszy, tym wolniej wygasa, a gdy
  osłabnie, wygasa szybciej. Pełny lęk po wywrotce spada do połowy po około 358 krokach zamiast 139 i przez większość
  misji zostaje powyżej progu odwrotu 0,5; lęk z sumy strat (0,35) spada do połowy po 174 krokach zamiast 139. Silne
  przeżycia emocjonalne utrwalają się mocniej i dłużej się je pamięta (McGaugh 2004). Dotyczy łazików `emotional` i
  `swarm_emotional`; skojarzenia sygnałów ostrzegawczych wygasają jak dotąd (0,001 na krok). `fear_persistence` = 0
  przywraca dawne wygasanie wykładnicze. Wyniki głównego eksperymentu (`uv run analyze`) i części `swarm`, `ablation`,
  `sensitivity` i `noise` badania są jeszcze z dawnym wygasaniem.
- [x] **Część `hazards` badania** (`uv run study --parts hazards`): wszystkie cztery zagrożenia naraz, mapy Mars,
  Atakama i proceduralna z wąwozem, łaziki standardowy (`online`), `emotional`, `fuzzy` i `hybrid`, eksploracja i
  dojście do celu, jeden łazik. Zdarzenia losowe, z domyślną częstością i przy łaziku, żeby każde zdarzenie było próbą
  uczenia: deszcz i burza mają środek na łaziku, a kamienie spadają ze ścian wąwozu, gdy łazik jest na jego dnie (od 17
  grudnia 0,02 na krok tylko tam; wcześniej 0,005 na krok, gdziekolwiek łazik był, u podnóża najbliższej mu stromej
  ściany). Niebo ostrzega 5 kroków przed deszczem i burzą zamiast 3, żeby łazik, który nauczył się znaku, zdążył dojść
  do skał. Przeżycie, ukończenie trasy, odkryty teren, stan kadłuba i kół, straty według przyczyny, trafienia i
  obrażenia, obrażenia na zdarzenie, nauczone sygnały, reakcje na sam sygnał, lęki przed terenem, stres, ich przebieg w
  czasie i testy parowane z poprawką Holma dla każdej mapy i dla trzech map razem; każda miara na osobnym wykresie.
  Policzona ponownie 28 grudnia, także z rojem i z limitem 1000 kroków; wyniki niżej.
- [ ] **Przeprowadzić testy zagrożeń nagłych** według [docs/plan_testow_zagrozen.md](docs/plan_testow_zagrozen.md):
  pilotaż, uczenie się i wygaszanie każdego sygnału, częstości, upadki ze stromego zbocza, bogate środowisko i rój.
  Czeka na decyzję; najpierw trzeba dopisać nowe części do `root/study.py` (punkt 8 planu).

### Wyniki: warunkowanie i liczba meteorytów

Badania z 28 grudnia 2026, 200 odłożonych map (ziarna 1000–1199) na każdym terenie; Mars / Atakama / mapa z wąwozem.
Pełne tabele: README 9.3.

- Część `conditioning` (1200 symulacji na mapę): znak wystarczy przeżyć raz (V = 0,76 po pierwszym deszczu na Marsie),
  a pięć fałszywych alarmów obniża V do 0,39. Po nauczeniu znaku `hybrid` stoi pod deszczem na otwartym terenie 1,4 /
  2,8 / 2,5 kroku zamiast 6,7 / 7,1 / 6,6 u `fuzzy` i przeżywa o 21 / 14,5 / 15,5 punktu częściej (p ≤ 0,0022 po
  Holmie). Fałszywy alarm kosztuje go 1,2–1,6 kroku w schronieniu.
- Część `meteors` (4800 symulacji na mapę): średnio po gęstościach 1–8 meteorytów na krok lęk warunkowy podnosi
  przeżycie o 15,3 / 9,8 / 10,3 punktu przy 5 deszczach i 5 fałszywych alarmach i o 11,8 / 10,6 / 8,7 przy 10
  deszczach, wszędzie p < 0,001 po Holmie. Przy 8 meteorytach na krok zysk jest najwyżej 4,5 punktu.

### Wyniki: wszystkie zagrożenia na trzech mapach

`uv run study --parts hazards -n 200` (ziarna 1000–1199), 28 grudnia 2026, 6000 symulacji; deszcz meteorytów, burza,
lawina i osunięcie naraz, z domyślną częstością, przy łaziku; ostrzeżenie z nieba 5 kroków. Przeżycie (eksploracja /
dojście do celu):

| Mapa | Standardowy (`online`) | `emotional` | Rój (3) | `fuzzy` | `hybrid` |
|---|---|---|---|---|---|
| Mars (krater Jezero) | 1,5% / 34,5% | 26,0% / 54,0% | 50,0% / 66,2% | 61,0% / 65,5% | 73,0% / 67,5% |
| Atakama | 1,0% / 39,5% | 21,5% / 37,5% | 44,7% / 46,3% | 55,5% / 52,5% | 63,5% / 56,0% |
| Mapa z wąwozem | 0% / 8,5% | 40,0% / 6,5% | 67,5% / 5,8% | 68,5% / 25,0% | 79,5% / 35,5% |
| Trzy mapy razem | 0,8% / 27,5% | 29,2% / 32,7% | 54,1% / 39,4% | 61,7% / 47,7% | 72,0% / 53,0% |

- `hybrid` przeżywa eksplorację o 10,3 punktu częściej niż `fuzzy` (p < 0,001 po Holmie), a dojście do celu o 5,3
  punktu (p = 0,008 po Holmie). To zysk z samego lęku warunkowego, bo reguły terenu są te same. Na pojedynczych mapach
  po Holmie istotna jest tylko mapa z wąwozem (p = 0,033 i 0,020).
- Różnica rośnie z czasem misji (0,7 punktu w kroku 100, 4,2 w kroku 200, 10,3 na końcu), bo pierwsze zdarzenie
  dopiero uczy sygnału.
- Nie potwierdziło się: `hybrid` nie kończy trasy istotnie częściej (45,2% wobec 44,0%, p = 0,69) i po 500 krokach nie
  odkrywa istotnie więcej terenu (36,6% wobec 35,0%, p = 0,15).
- Przy limicie 1000 kroków przewaga w eksploracji zostaje (66,8% wobec 57,5%), odkryty teren jest istotnie większy
  (39,8% wobec 36,2%, p < 0,001), a w dojściu do celu jest remis (47,5% wobec 45,2%, p = 0,41).
- Pełne raporty: `results/study_hazards/report.md` i `results/study_hazards_1000/report.md`.

**Tezy do sprawdzenia:**

1. na znanym terenie tryb łączony przeżywa nie rzadziej niż `fuzzy` i częściej niż `emotional` (bez zdarzeń na niebie
   jedzie dokładnie jak `fuzzy`);
2. przy niespodziewanych zagrożeniach traci mniej niż `fuzzy`, który nie ma modułu lęku (potwierdzone: przy
   wszystkich czterech zagrożeniach naraz na trzech mapach +10,3 punktu w eksploracji i +5,3 w dojściu do celu,
   istotne po poprawce Holma, ale przy 1000 krokach w dojściu do celu już remis; przy samym deszczu meteorytów +9 do
   +15 punktów; każde zagrożenie osobno: plan testów);
3. usunięta: porównywała lęk warunkowy ze stałą regułą o znaku, a `fuzzy` takiej reguły już nie ma.

## Etap 5. Porządki

- [x] `show_map.py`: usunięte `print("aaaa…")`.
- [ ] `pyproject.toml`: nazwa i opis są jeszcze z poprzedniego repozytorium.
- [ ] `root/batch_run.py`: komunikat każe czekać na `TODO(Karol)`, choć wszystkie strategie już istnieją.
- [ ] `root/run.py`: rozstrzygnąć, czy `TODO(Marek)` (gotowe zestawy misji na prezentację) jest jeszcze potrzebne.
- [x] `config/cli.py`: opis modułu mówił, że `study` ma te same flagi meteorytów; poprawiony (flagi mają `server` i
  `simulate`, a `study` ustawia zagrożenia sam).
- [ ] Uruchamiać testy i `ruff` automatycznie przy każdym pull requeście. Repozytorium nie ma dziś CI.
- [ ] Ustalić, gdzie trzymać raporty z badań: README podaje liczby z `results/`, a tego folderu nie ma w gicie.
- [ ] Odświeżyć raporty PDF w `report/` (są z 20 listopada, sprzed meteorytów i animacji) oraz zrzuty ekranu
  `report/figures/aplikacja*.png`.

## Do ustalenia w zespole

1. **Czy tryb łączony ma się bać także terenu?** Propozycja: na początek nie. W prototypie nie dało to istotnej różnicy
   (Mars 92% bez lęku przed terenem i 97% z nim, Atakama 97% w obu wersjach).
2. ~~**Jak łazik ma się uczyć burzy z piorunami, skoro trafień jest mało?**~~ Zrobione zgodnie z propozycją: łazik uczy
   się ciemnego, fioletowego nieba, które poprzedza burzę. Wystarczy jedno trafienie, bo łazik je przeżywa (kadłub
   −35), a od 17 grudnia także jedna burza po sygnale bez trafienia (V = 0,75, uczenie w jednej próbie).
3. ~~**Gdzie chować się przed deszczem w wąwozie?**~~ Ustalone 17 grudnia: pola przy dużych głazach u podnóża ściany
   zostają schronieniem przed burzą i meteorytami, choć spadają tam kamienie. Bez zmian w kodzie: zagrożenie z gruntu
   ma pierwszeństwo, więc łazik, który poczuje drgania w schronieniu, odjeżdża od ściany. Od drugiej decyzji z 17
   grudnia kamienie spadają tylko na dno wąwozu, więc ten konflikt zostaje tylko tam; przy samotnym głazie i pod
   pojedynczą ścianą na otwartym terenie kamienie nie spadają.
4. **Jak porównywać warianty po zmianie ładowania?** Łazik nie ładuje się już przy burzy pyłowej, jeśli bateria
   starczy na odjazd. Dzięki temu mniej stoi i więcej jeździ: odkrywa więcej terenu, ale w eksploracji ograniczonej do
   500 kroków przeżywa rzadziej (łazik z lękiem: Mars 48,6% → 42,4%, Atakama 57,2% → 47,4%). Przy równym przejechanym
   dystansie przeżycie jest prawie takie samo, a w teście z celami nic się nie zmieniło. Propozycja: podawać obok
   przeżycia na koniec misji także przeżycie przy równym dystansie (Kaplan–Meier po ruchach).
5. ~~**Czy reguły fuzzy mają wiedzieć o podnóżu i krawędzi ściany?**~~ Ustalone 17 grudnia: łazik `fuzzy` wie, że
   pola przy skałach są bezpieczne, i nie dostaje reguły „nie stój u podnóża ani na krawędzi”. Bez zmian w kodzie:
   schronienie (pole przy dużych głazach) wybiera zaprogramowana ucieczka `emotional` i `hybrid` (do 18 grudnia także
   `fuzzy`), a lawina i osunięcie zostają dla reguł zagrożeniami nieprzewidzianymi. Od 18 grudnia `fuzzy` nie ma
   odruchu, więc nie chroni się przed żadnym zagrożeniem nagłym.
6. ~~**W jakim zasięgu widziane zagrożenie wzmacnia skojarzenie?**~~ Ustalone 17 grudnia: udana ucieczka podtrzymuje
   lęk. Zostaje tak jak jest: drgania i przechył łączą się z lawiną albo oberwaną krawędzią, gdy łazik je poczuł albo
   zobaczył kamerami (3 pola).
7. ~~**Lawina i osunięcie na mapach prawdziwych?**~~ Ustalone 17 grudnia: testy obejmują Marsa, Atakamę i mapę z
   wąwozem, każdą ze wszystkimi zagrożeniami (część `hazards` badania). Rzeźba Marsa i Atakamy jest syntetyczna, więc
   podnóże i krawędź ściany to tam te same pola; trzeba o tym pamiętać przy porównaniu map. Lawina potrzebuje dna
   wąwozu: na Marsie są nim dna małych kraterów, na Atakamie koryta suchych parowów (w 7 z 10 sprawdzonych okien
   mapy), na mapie proceduralnej dna wąwozów, średnio 46, 34 i 293 pola na okno.
8. **Podział na grupy robocze i zadania 1–6** (spotkanie 16 grudnia). Propozycja powiązania zadań z częściami testów i
   podziału na dwie grupy: punkt 10 planu testów.
