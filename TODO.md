# TODO

Stan na 15 grudnia 2026, lokalna gałąź `feature/gorge-map`: `main` (c5c4a81) z gałęzią `robert` i zmianami opisanymi
niżej. Gałęzi nie ma jeszcze na `main`. Opis projektu jest w [README.md](README.md).

## Cel

Jeden łazik, który łączy oba mechanizmy:

| Zagrożenia | Mechanizm | Skąd łazik o nich wie |
|---|---|---|
| **Znane:** stromizna, ostre skały, piasek, cień, pył | reguły rozmyte (fuzzy logic) | z góry, od projektanta |
| **Niespodziewane:** deszcz meteorytów, burza z piorunami, lawina kamieni, osunięcie się ziemi | lęk warunkowy | z doświadczenia: kojarzy zdarzenie z sygnałem, który je poprzedził, i później reaguje na sam sygnał |

Projekt opiera się na lęku warunkowym z artykułów Bieleckich (2017, 2025). Modelu odruchów i automatyzacji (Bielecki
2014) w nim nie ma.

## Gdzie jesteśmy

Taki łazik już jest: tryb `hybrid` ocenia teren regułami rozmytymi i uczy się bać znaku na niebie. Z czterech
niespodziewanych zagrożeń w samej symulacji działa jednak tylko deszcz meteorytów. Pozostałe trzy są pokazami w
przeglądarce.

| Element | Stan |
|---|---|
| Wszystko z poprzedniego repozytorium: mapy Marsa i Atakamy, fizyka jazdy, homeostat, pamięć lęku, rój, badania | ✅ na `main` |
| Reguły rozmyte dla znanych zagrożeń (`fuzzy`) | ✅ na `main` |
| Deszcz meteorytów w symulacji: znak na niebie, lęk warunkowy, wygaszanie, schronienie | ✅ na `main` |
| Pole rażenia meteorytu: trafienie centralne niszczy łazika, odłamki sięgają 3 pól | ✅ na `feature/gorge-map` |
| Tryb łączony `hybrid` | ✅ na `feature/gorge-map` |
| Ładowanie: łazik nie ładuje się przy burzy pyłowej, jeśli bateria starczy na odjazd | ✅ na `feature/gorge-map` |
| Mapa z wąwozami (gałąź `robert`) | ✅ scalona na `feature/gorge-map`; pokazy zagrożeń nie korzystają jeszcze z wąwozu |
| Animacje Wiktora: deszcz meteorytów działa na łazika symulacji, burza, osunięcie i lawina pokazują lęk warunkowy | ✅ na `feature/gorge-map` |
| Burza z piorunami, lawina i osunięcie w symulacji | ❌ są tylko pokazy |
| Badania trybu łączonego | 🟡 tylko deszcz meteorytów (`uv run study --parts meteors`) |

## Kolejność prac

| Etap | Co daje | Czego wymaga | Stan |
|---|---|---|---|
| 1. Mapa z wąwozami | teren, na którym lawina i osunięcie mają sens | – | prawie gotowe |
| 2. Tryb łączony | docelowy łazik, na początek z deszczem meteorytów | – | gotowe |
| 3. Pozostałe niespodziewane zagrożenia w symulacji | łazik może się ich uczyć | etap 1 (lawina, osunięcie) | do zrobienia |
| 4. Badania | odpowiedź, czy połączenie jest lepsze niż każdy mechanizm osobno | etap 2, w pełnej wersji także 3 | w toku |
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
- [ ] **Dopasować pokazy do wąwozu.** Pokazy osunięcia i lawiny wycinają własny wąwóz (*Carve ravine*) obok łazika, a
  wąwóz z mapy jest jedną siatką i scenariusze go nie widzą. Najlepiej, żeby korzystały z gotowego wąwozu.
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

Tryb `hybrid` ocenia teren tak jak `fuzzy`, a na znak na niebie reaguje tak jak `emotional`.

- [x] **Dodać tryb** w `config/config.py`, `src/navigation/types.py`, `src/navigation/strategies.py`, `root/run.py`,
  `root/batch_run.py`, `server/server.py` i `src/analytics/plots.py`.
- [x] **Rozdzielić przełącznik lęku.** W `src/agents/rover.py` są dwa: `terrain_fear_enabled` (lęk przed terenem, tylko
  `emotional` i `swarm_emotional`) i `sky_fear_enabled` (lęk przed znakiem, także `hybrid`).
- [x] **Połączyć reakcje.** `HybridStrategy` to `FuzzyStrategy` z reakcją na niebo z `EmotionalStrategy`.
- [x] **Ustalić pierwszeństwo.** Kolejność: zdarzenie na niebie (deszcz w zasięgu albo wyuczony znak), potem ładowanie,
  odwrót z groźnego terenu i dalsza jazda. Droga do schronienia omija pola, z których łazik by się wycofał. Gdy żadne
  znane schronienie nie leży w zasięgu 6 ruchów, łazik jedzie dalej z zadaniem, bo stanie w polu przed niczym nie
  chroni. Na mapach 100–249 jazda dalej dała 46,7% przeżyć, a czekanie w miejscu 38,2% (p < 0,0001; jeszcze przy
  dawnej regule schronienia).
- [x] **Punkt odniesienia `fuzzy` bez reguły o znaku.** Dziś to sam tryb `fuzzy`: jego reguły nie znają znaku, a chowa
  się dopiero, gdy meteoryty spadają. W `study --parts meteors` odpowiada mu warunek *Innate response only* (tryb
  `hybrid` bez warunkowania), a *No sky response* to łazik bez żadnej reakcji na niebo.
- [x] **Testy:** bez meteorytów `hybrid` jedzie dokładnie tak jak `fuzzy`, uczy się znaku i go zapomina
  (`tests/test_conditioned_fear_behavior.py`), a badanie liczy się poprawnie (`tests/test_study_conditioning.py`).
  Wzorzec regresji (`tests/test_regression_baseline.py`) zapisano na nowo, bo zmiana ładowania dotyczy wszystkich
  trybów.
- [x] **Opisać tryb w README.**

## Etap 3. Pozostałe niespodziewane zagrożenia w symulacji

Żeby łazik mógł się bać burzy z piorunami, lawiny i osunięcia, muszą one stać się zdarzeniami w Pythonie, tak jak deszcz
meteorytów. Sygnały i reakcje są opisane w [docs/scenariusze_lek_warunkowy.md](docs/scenariusze_lek_warunkowy.md)
(S2–S4).

| Zagrożenie | Sygnał | Skutek | Reakcja na sygnał | Największa trudność |
|---|---|---|---|---|
| Burza z piorunami | niebo ciemnieje, rośnie pole elektryczne | spalona elektronika | wycofanie się, zanim uderzy piorun; gdy burza objęła całą okolicę: stop, maszt w dół | burza pyłowa jest dziś nieruchomą klasą terenu, a łazik nie ma czujnika pola ani stanu elektroniki |
| Lawina kamieni | dudnienie i drgania | uszkodzony kadłub, zasypana droga | wyjazd z wąwozu | głazy u podnóża ściany dają schronienie przed meteorytami, a przy lawinie to najgorsze miejsce |
| Osunięcie się ziemi | przechył, koła tracą podparcie | upadek, wywrócenie, oberwana krawędź | cofnięcie na ostatnie pewne pole | zdarzenie obejmuje jedno pole i trwa ułamek sekundy |

- [x] **Przerobić animacje z modelu odruchów na lęk warunkowy.** Deszcz meteorytów z panelu działa na łazika symulacji.
  Burza, osunięcie i lawina to pokazy: za pierwszym razem łazik obrywa i zapamiętuje okoliczności, a następnym razem
  wycofuje się w porę.
- [ ] **Uogólnić zdarzenia.** `EnvironmentEvents` (`src/environment/events.py`) obsługuje tylko meteoryty. Każdy rodzaj
  potrzebuje własnego sygnału, strefy, skutku, harmonogramu i fałszywego alarmu.
- [ ] **Osobne skojarzenie i osobna reakcja dla każdego sygnału.** Dziś pamięć sygnałów (`cue_memory` w
  `src/agents/rover.py`) zna tylko barwę nieba, a reakcja jest zawsze ta sama: zwolnić, a przy silnym lęku schować się.
- [ ] **Teren zmienny w trakcie misji** (głazy po lawinie, oberwana krawędź). Dziś zbiór pól przejezdnych
  (`traversable_cells` w `src/model/model.py`) jest stały, a serwer wysyła teren raz na ziarno
  (`server/simulation_runtime.py`).
- [ ] **Ustalić skalę czasu.** W pokazach łazik ma na reakcję od 0,45 do 1 s, a jeden krok symulacji to przejazd przez
  pole wielkości 20–50 m. Sygnał musi więc trwać kilka kroków, tak jak 3 kroki ostrzeżenia przed meteorytami.
- [ ] **Podłączyć pokazy do symulacji.** Zdarzenia z Pythona powinny uruchamiać te same efekty, tak jak
  `EnvironmentLayer.js` pokazuje uderzenia meteorytów i ich pole rażenia.
- [ ] **Flagi, miary i testy** dla każdego zagrożenia. Z wyłączonymi zdarzeniami wyniki mają zostać takie jak dziś.

Najprościej zacząć od burzy z piorunami: nie wymaga wąwozów ani zmian terenu.

**Gotowe, gdy:** każde z czterech zagrożeń można włączyć flagą i z panelu, a łazik po kilku zdarzeniach reaguje na sam
sygnał i przestaje, gdy sygnał niczego już nie zapowiada.

## Etap 4. Badania

- [x] **Wzmocnić zagrożenie.** Meteoryt ma pole rażenia: trafienie centralne niszczy łazika, a odłamki odbierają 35
  punktów kadłuba na sąsiednim polu, 8,75 dwa pola dalej i 3,89 trzy pola dalej. Część `meteors` badania sprawdza
  od 1 do 8 meteorytów na krok. Domyślnie zostają 2 na krok (16 na deszcz), bo przy tej gęstości reakcje różnią się
  najbardziej.
- [x] **Przeżycie przy rosnącej liczbie meteorytów** (`uv run study --parts meteors`, mapy odłożone): wyniki niżej.
- [ ] **Dodać tryb do pozostałych badań:** `VARIANTS` w `root/analyze.py`, `SWARM_CONDITIONS` i
  `CONDITIONING_CONDITIONS` w `root/study.py`.
- [ ] **Porównać pełne łaziki:** zwykły (`online`), `fuzzy`, `emotional` i tryb łączony, także z lękiem przed terenem.
  Część `meteors` porównuje na razie tylko reakcje na niebo przy tych samych regułach dla terenu.
- [ ] **Objąć badaniem misję z celami.** Części `conditioning` i `meteors` badają tylko eksplorację.
- [ ] **Policzyć wyniki na mapie z wąwozami**, z testami parowanymi i poprawką Holma. Parametry dobierać wyłącznie na
  ziarnach 0–99.

### Wyniki: przeżycie przy rosnącej liczbie meteorytów

`uv run study --parts meteors -n 200` na mapach odłożonych (ziarna 1000–1199), 7200 symulacji na mapę, 15 grudnia
2026. Jeden łazik w eksploracji; teren oceniają wszędzie te same reguły fuzzy, a łaziki różnią się tylko reakcją na
niebo. Przeżycie przy domyślnych 2 meteorytach na krok (16 na deszcz), Mars / Atakama:

| Reakcja na niebo | 5 deszczy + 5 fałszywych alarmów | 10 deszczy |
|---|---|---|
| Brak | 49,5% / 40,0% | 24,5% / 20,5% |
| Tylko wrodzona (schronienie, gdy meteoryty już spadają; tak reaguje `fuzzy`) | 71,0% / 55,5% | 41,0% / 26,0% |
| Lęk warunkowy (tryb `hybrid`) | 75,0% / 62,0% | 52,0% / 35,0% |

Średnio po wszystkich gęstościach (1–8 meteorytów na krok; test Wilcoxona po mapach, poprawka Holma):

- lęk warunkowy przeżywa częściej niż sama reakcja wrodzona: o 6,5 (Mars) i 5,3 (Atakama) punktu procentowego przy
  5 deszczach i 5 fałszywych alarmach, o 5,8 i 3,8 przy 10 deszczach, wszędzie p ≤ 0,014. Przy pojedynczej gęstości 200
  map zwykle nie wystarcza, żeby różnicę wykazać (istotna w 2 z 24 przypadków);
- ceną są fałszywe alarmy: przy 2 meteorytach na krok łazik z lękiem spędza w schronieniu 1,3 (Mars) i 1,1 (Atakama)
  kroku na alarm, a bez wyuczonego znaku, także `fuzzy`, wcale;
- na Atakamie schronień jest mniej (117 pól na mapę wobec 193 na Marsie), więc i przeżycie, i zysk z lęku są tam
  mniejsze;
- przy 6–8 meteorytach na krok każda reakcja traci większość łazików (przeżycie najwyżej 25%), więc gęstszy deszcz nie
  rozróżnia reakcji lepiej. Przy 10 deszczach lęk warunkowy najbardziej różni się od reakcji wrodzonej przy 2
  meteorytach na krok (+11 punktów na Marsie, +9 na Atakamie), dlatego to zostaje domyślną gęstością;
- w porównaniu z dawnymi regułami (schronienia także przy stromych zboczach, odłamki do 2 pól) przeżycie spadło przy
  każdej reakcji, a przewaga lęku warunkowego nad reakcją wrodzoną zmalała z 7–9 do 4–6,5 punktu.

**Tezy do sprawdzenia:**

1. na znanym terenie tryb łączony przeżywa nie rzadziej niż `fuzzy` i częściej niż `emotional` (bez zdarzeń na niebie
   jedzie dokładnie jak `fuzzy`);
2. przy niespodziewanych zagrożeniach traci mniej niż `fuzzy`, którego reguły nie znają znaku (potwierdzone dla
   deszczu meteorytów: +4–6,5 punktu wobec reakcji wrodzonej, czyli tego, co ma `fuzzy`);
3. usunięta: porównywała lęk warunkowy ze stałą regułą o znaku, a `fuzzy` takiej reguły już nie ma.

## Etap 5. Porządki

- [x] `show_map.py`: usunięte `print("aaaa…")`.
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
2. **Jak łazik ma się uczyć burzy z piorunami, skoro trafień jest mało?** Propozycja: uczyć się lęku przed wczesnym
   sygnałem (ciemniejące niebo, rosnące pole). Wystarczy jedno wyładowanie, jeśli elektronika je przetrwa.
3. **Gdzie chować się przed deszczem w wąwozie?** Podnóże ściany osłania przed meteorytami, ale przy lawinie jest
   najgorszym miejscem. Wybór schronienia musi uwzględniać oba zagrożenia (etap 3).
4. **Jak porównywać warianty po zmianie ładowania?** Łazik nie ładuje się już przy burzy pyłowej, jeśli bateria
   starczy na odjazd. Dzięki temu mniej stoi i więcej jeździ: odkrywa więcej terenu, ale w eksploracji ograniczonej do
   500 kroków przeżywa rzadziej (łazik z lękiem: Mars 48,6% → 42,4%, Atakama 57,2% → 47,4%). Przy równym przejechanym
   dystansie przeżycie jest prawie takie samo, a w teście z celami nic się nie zmieniło. Propozycja: podawać obok
   przeżycia na koniec misji także przeżycie przy równym dystansie (Kaplan–Meier po ruchach).
