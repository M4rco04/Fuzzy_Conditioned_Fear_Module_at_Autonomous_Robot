# Plan testów zagrożeń nagłych i lęku warunkowego

Stan na 18 grudnia 2026, gałąź `feature/gorge-map`. **Plan do przeprowadzenia później: poza częścią E nic z niego nie
zostało jeszcze uruchomione.** Ustala, co policzymy, przy jakich częstościach i prawdopodobieństwach, w jakich warunkach
i jakimi testami, zanim zobaczymy wyniki. Zmiany po pilotażu dopisujemy niżej z datą.

Opis modelu jest w [README](../README.md): teoria odruchu i lęku warunkowego w 2.6, zagrożenia w 6.10 i 6.12,
uczenie się sygnałów w 7.5 i 7.8. Scenariusze opisuje [scenariusze_lek_warunkowy.md](scenariusze_lek_warunkowy.md).

## 1. Pytania

| | Pytanie | Część |
|---|---|---|
| P1 | Czy lęk warunkowy (ucieczka po wyuczonym sygnale) chroni łazika lepiej niż brak reakcji, osobno dla każdego z czterech zagrożeń? | B, C |
| P2 | Czy łazik przestaje reagować, gdy sygnał niczego już nie zapowiada, i ile kosztują go fałszywe alarmy? | B, C |
| P3 | Jak zysk z lęku warunkowego zależy od częstości zagrożenia, jego siły i długości ostrzeżenia? | C |
| P4 | Czy przy zagrożeniach przewidywalnych (strome zbocze, piasek) wygrywają reguły fuzzy, a lęk przed terenem dopiero się ich uczy? | D |
| P5 | Czy łazik łączony (`hybrid`: reguły dla zagrożeń przewidywalnych, lęk dla nieprzewidzianych) jest w bogatym środowisku lepszy niż każdy mechanizm osobno? | E |
| P6 | Czy rój uczy się sygnałów szybciej, gdy łaziki dzielą się skojarzeniami przez radio? | G |

P4 i P5 sprawdzają zasadę ze spotkania 15 grudnia: wnioskowanie w sytuacjach, które da się przewidzieć, lęk w
sytuacjach nieprzewidzianych.

## 2. Zagrożenia ze spotkania i ich miejsce w modelu

| Zagrożenie (notatka z 15 grudnia) | W modelu | Przewidywalne? | Kto na nie reaguje | Testy |
|---|---|---|---|---|
| utknięcie w sypkim piasku | `LooseSand` | tak, klasa terenu | reguły fuzzy, lęk przed terenem | D2 |
| utknięcie w bagnie (solnisku) | brak (S6) | – | – | poza planem |
| zsunięcie się po stromym zboczu | `SteepSlope`: wywrotka; zsuwania bokiem brak | tak | reguły fuzzy, lęk przed terenem | D1 |
| uwięzienie w głębokim cieniu, rozładowanie baterii | `DeepShadow` | tak | reguły fuzzy, lęk przed terenem, ładowanie | E (bez siatki) |
| burza piaskowa | `DustStorm`: nieruchoma, słabsze ładowanie | tak | ładowanie z dala od burzy | E (bez siatki) |
| uszkodzenie koła na kamieniu | `Ventifacts` | tak | reguły fuzzy, lęk przed terenem | E (bez siatki) |
| deszcz meteorytów | `MeteorConfig` | nie, nagłe | lęk warunkowy (znak na niebie) | B, C, E |
| trafienie piorunem | `StormConfig` | nie | j.w. (ciemne, fioletowe niebo) | B, C, E |
| lawina kamienna w wąwozie | `RockfallConfig` | nie | j.w. (drgania gruntu) | B, C, E |
| osunięcie krawędzi (dodane) | `CollapseConfig` | nie | j.w. (przechył) | B, C, E |

**Realizm.** Cztery zagrożenia nagłe zdarzają się w modelu nieporównanie częściej niż na prawdziwym Marsie: tak, żeby
w misji 500 kroków było kilka prób uczenia się. Piorun jest umowny (na Marsie znane są dotąd tylko słabe wyładowania w
wirach i frontach pyłowych), a meteoryty spadają rzadko (Daubar et al. 2013). Testy porównują więc reakcje między sobą,
a nie szacują prawdziwego ryzyka misji.

## 3. Wspólne ustalenia

- **Mapy:** zagrożenia nieba na Marsie (Jezero) i na mapie generowanej z wąwozami (`--map procedural --gorges`);
  zagrożenia przy ścianach tylko na mapie z wąwozami, bo na mapach prawdziwych rzeźba jest syntetyczna i podnóże ściany
  pokrywa się z jej krawędzią (README 11.2). Atakama tylko w części E.
- **Ziarna:** parametry ustalamy wyłącznie na ziarnach 0–99 (pilotaż), wyniki liczymy na odłożonych 1000–1199.
- **Misja:** eksploracja, 500 kroków, jeden łazik (jak `study --parts meteors`); w E także misja z celami, w G rój
  trzech łazików.
- **Warunki części B i C** (wszystkie w trybie `hybrid`, więc teren oceniają te same reguły fuzzy, a różni je tylko
  reakcja na zagrożenia nagłe):

  | Warunek | Konfiguracja | Reakcja |
  |---|---|---|
  | K0 brak reakcji | `ConditionedFearConfig(enabled=False)` | żadna (kontrola), tak jak `fuzzy` |
  | K2 lęk warunkowy | `ConditionedFearConfig(enabled=True)` | ucieczka po wyuczonym sygnale, do końca zagrożenia |

  Warunek K1 (sam lęk bezwarunkowy) odpadł 28 grudnia: ucieczkę uruchamia tylko lęk warunkowy.

- **Parami:** każdy warunek jedzie po tych samych mapach. Zdarzenia zaplanowane przychodzą w tych samych krokach, a
  losowe ciągną z osobnego strumienia każdego zagrożenia, więc przy strefie `random` też są prawie takie same (mogą się
  rozejść dopiero wtedy, gdy łazik zmieni przebieg zdarzenia, np. stojąc tam, gdzie miał spaść głaz).
- **Zdarzenie doświadczone:** do miar na zdarzenie liczymy tylko te, które łazik naprawdę przeżył jako czynny: widział
  znak albo ciemne niebo, czuł drgania (strefa i 2 pola wokół) albo przechył (odcinek krawędzi i 1 pole wokół).
  Zdarzenie, którego nikt nie doświadczył, to brak danych (NaN), a nie zero, tak jak w `sky_event_measures`.
- **Wyniki** zapisujemy w `results/hazards/` (osobno pilotaż w `results/hazards_pilot/`), razem z konfiguracją i
  skrótem wersji kodu.

## 4. Parametry: wartości domyślne i siatki

Pogrubiona wartość to domyślna. Liczba zdarzeń na epizod 500 kroków przy wyzwalaczu losowym wynika z czasu trwania
zdarzenia (ostrzeżenie + zagrożenie + 30 kroków spokoju) i prawdopodobieństwa startu w każdym kroku bez zdarzenia
(średnia, w nawiasie 5.–95. centyl).

### Deszcz meteorytów (`MeteorConfig`)

| Parametr | Siatka | Uwagi |
|---|---|---|
| `rate_per_step` | 0,005 / **0,01** / 0,02 / 0,04 | 2,1 (0–4) / 3,6 (1–6) / 5,6 (3–8) / 7,8 (6–9) deszczu |
| `intensity` (meteoryty na krok deszczu) | 1 / **2** / 4 | 1–8 sprawdziło już `study --parts meteors` |
| `warning_steps` | 1 / **3** / 5 | czas na dojazd do skał |
| `false_alarm_probability` | **0** / 0,25 / 0,5 / 0,75 | udział znaków bez deszczu |

Stałe: strefa o promieniu 8, deszcz 8 kroków, pole rażenia 100 / 35/d² do 3 pól, skały przejmują 80% obrażeń.

### Burza z piorunami (`StormConfig`)

| Parametr | Siatka | Uwagi |
|---|---|---|
| `rate_per_step` | 0,0025 / **0,005** / 0,01 / 0,02 | 1,1 (0–3) / 2,1 (0–4) / 3,6 (1–6) / 5,6 (3–8) burzy |
| `intensity` (pioruny na krok burzy) | 0,5 / **1** / 2 | |
| `attraction_radius` | 0 / **1** / 2 | 0: łazik na otwartym terenie nie przyciąga piorunów, skały tylko osłabiają prąd |
| `shelter_protection` | 0,5 / **0,8** | ile obrażeń przejmują skały |
| `warning_steps` | 1 / **3** / 5 | |
| `false_alarm_probability` | **0** / 0,25 / 0,5 / 0,75 | ciemne niebo bez piorunów |

Stałe: strefa o promieniu 6, burza 8 kroków, trafienie bezpośrednie: kadłub −35 i bateria −15 (stres 215, alarm, łazik
przeżywa), prąd w gruncie 6/d² kadłuba i 2/d² baterii do 2 pól.

### Lawina kamieni (`RockfallConfig`)

| Parametr | Siatka | Uwagi |
|---|---|---|
| `rate_per_step` (na krok łazika na dnie wąwozu) | 0,005 / 0,01 / **0,02** / 0,04 | liczba lawin zależy od czasu na dnie; przy 0,02 w części E 0,4–0,6 na epizod na mapie z wąwozem, do policzenia w pilotażu |
| `hit_probability` (na pole strefy i krok) | 0,1 / **0,2** / 0,4 | |
| `tremor_radius` | 1 / **2** / 3 | jak daleko od strefy czuć drgania |
| `warning_steps` | 1 / **2** / 3 | |
| `boulder_probability` | 0 / **0,2** | 0: teren się nie zmienia |
| `false_alarm_probability` | **0** / 0,25 / 0,5 / 0,75 | drgania bez lawiny |

Stałe: strefa o promieniu 4 wzdłuż podnóża ścian wąwozu, na jego dnie (dno: wyższa ściana z co najmniej 6 stromych
pól po obu stronach, najwyżej 6 pól dalej, `gorge_width` i `wall_min_cells`), lawina 3 kroki, trafienie −30 kadłuba
(stres 120, alarm), obok −8.

### Osunięcie krawędzi (`CollapseConfig`)

| Parametr | Siatka | Uwagi |
|---|---|---|
| `rate_per_step` (na krok łazika na krawędzi) | 0,02 / **0,05** / 0,1 | liczba zdarzeń zależy od czasu spędzonego na krawędzi: zmierzy ją pilotaż |
| `warning_steps` | 1 / **2** / 3 | |
| `false_alarm_probability` | **0** / 0,25 / 0,5 / 0,75 | przechył, po którym grunt się uspokaja |
| `overturn_recovery_probability` | 0,5 / **0,7** / 0,9 | wspólny z D1 |

Stałe: odcinek o promieniu 1, upadek: wywrotka, kadłub −30, koła −20 (stres 200, alarm).

### Upadek ze stromego zbocza i piasek (część D)

| Parametr | Siatka | Uwagi |
|---|---|---|
| `steep_slope_fall_probability` | **fizyka** / 0,05 / 0,1 / 0,2 / 0,4 | fizyka: boczny poślizg z modelu trakcji (Wang et al. 2015) |
| `overturn_recovery_probability` | 0,5 / **0,7** / 0,9 | przy `steep_slope_fall_probability` = 0,2 |
| `sand_stuck_probability` | 0,06 / **0,12** / 0,24 | utknięcie przy wjeździe w sypki piasek |

**Przewidywana równowaga przy fałszywych alarmach.** Jeśli zagrożenie przychodzi po sygnale z prawdopodobieństwem p,
każda para dodaje 0,75·(1 − V) (od 17 grudnia uczenie w jednej próbie; wcześniej 0,35), a każdy fałszywy alarm mnoży V
przez 0,8, to V dąży do 0,75p / (0,75p + 0,2(1 − p)): 0,92 przy 25% fałszywych alarmów, 0,79 przy 50% i 0,56 przy 75%.
Łazik powinien więc reagować na sygnał nawet przy 75% fałszywych alarmów, choć po serii samych sygnałów V spada
chwilowo poniżej progu reakcji 0,5 (z 0,9 po trzech: 0,72, 0,58, 0,46). Wdrukowania podnoszą V, zapominanie (0,001 na
krok) je obniża.

## 5. Części testów

### A. Pilotaż (ziarna 0–99, n = 20 na warunek)

Każda część B–E w okrojonej wersji: wartości domyślne i skrajne punkty siatek. Wyniki pilotażu nie trafiają do raportu.
Sprawdzamy:

- czy łazik doświadcza co najmniej 80% zaplanowanych zdarzeń w B; jeśli nie, zmieniamy strefę albo wyzwalacz (niżej);
- czy liczba zdarzeń losowych zgadza się z tabelami (±1) i ile zdarzeń osunięcia daje czas spędzony na krawędzi;
- czy łazik K0 ginie przy wartościach domyślnych w 20–80% epizodów; inaczej test niczego nie rozróżni (tak wybrano
  2 meteoryty na krok);
- ile trwa jeden epizod: z tego liczności niżej (w razie potrzeby n = 50 zamiast 100 w siatkach C).

### B. Uczenie się i wygaszanie każdego sygnału (n = 200)

Protokół jak w `study --parts conditioning`: 4 zdarzenia z zagrożeniem (kroki 30, 80, 130, 180), 5 samych sygnałów
(230, 280, 330, 380, 430) i jeszcze jedno zdarzenie po wygaszeniu (480). Odstęp 50 kroków jest dłuższy niż ostrzeżenie,
zagrożenie i spokój razem.

| Zagrożenie | Wyzwalacz | Mapy | Uwagi |
|---|---|---|---|
| meteoryty | zaplanowany, strefa wokół łazika | Mars, wąwozy | na Marsie to protokół `study --parts meteors` przy 2 meteorytach na krok, liczony ponownie dla nowych miar |
| burza | zaplanowany, strefa wokół łazika | Mars, wąwozy | |
| lawina | zaplanowany, strefa u podnóża ścian najbliższego łazikowi wąwozu | wąwozy | gdy łazik czuje mniej niż 80% drgań: zdarzenie startuje w zaplanowanym kroku albo w pierwszym kolejnym, w którym łazik jest na dnie wąwozu najwyżej 2 pola od podnóża |
| osunięcie | losowy pod łazikiem na krawędzi (0,05 na krok) | wąwozy | kroki 1–250 bez fałszywych alarmów (nabywanie), 251–500 same przechyły (`false_alarm_probability` = 1, wygaszanie) |

**Miara główna:** ekspozycja na zdarzenie w zdarzeniach 2–4 (kroki w zasięgu zagrożenia poza schronieniem albo przy
ścianie), K2 wobec K0; dla osunięcia odsetek zdarzeń zakończonych upadkiem po pierwszym upadku.

**Oczekiwania:**

- K2 reaguje z wyprzedzeniem od 2. zdarzenia: jedna para daje V = 0,75, powyżej progu 0,5 (uczenie w jednej próbie);
- po 5 samych sygnałach V jest poniżej 0,5: z V ≈ 1 po czterech parach już po 3–4 sygnałach (z zapominaniem 0,001 na
  krok), więc w ostatnim zdarzeniu sam znak nie wywołuje już ucieczki K2;
- przed pierwszym upadkiem z krawędzi nic nie chroni; przed następnymi chroni wyuczony przechył;
- łazik, który uciekł przed lawiną, nie traci lęku przed drganiami, bo widział, że kamienie spadły (README 2.6).

### C. Częstość, siła i długość ostrzeżenia (n = 100 na punkt)

Wyzwalacz losowy, strefa `random` (meteoryty, burza, lawina) albo pod łazikiem (osunięcie); warunki K0 i K2; jeden
parametr naraz według tabel z punktu 4, pozostałe domyślne. Meteoryty i burza na Marsie i w wąwozach, lawina i
osunięcie w wąwozach.

**Miara główna:** przeżycie, średnio po punktach siatki (K2 wobec K0).

**Oczekiwania:**

- zysk K2 nad K0 rośnie z częstością (więcej prób uczenia się), a przy około jednym zdarzeniu na misję znika: nie ma
  się czego nauczyć;
- przy ostrzeżeniu 1 kroku zysk K2 jest mały, bo łazik nie zdąży dojechać do skał ani odjechać od ściany; rośnie przy
  3 i 5 krokach;
- przy `attraction_radius` = 0 przewaga schronienia przed piorunem maleje, przy 2 rośnie;
- przy `boulder_probability` = 0 teren się nie zmienia i nie przybywa schronień: porównanie pokazuje, ile znaczy
  zmienny teren;
- udział fałszywych alarmów: reakcja na sygnał jak w równowadze z punktu 4, a koszt fałszywego alarmu (kroki w
  schronieniu albo z dala od ściany) rośnie z ich udziałem tylko do 50%.

### D. Zagrożenia przewidywalne (n = 100 na punkt)

Bez zagrożeń nagłych. Tryby: `online`, `fuzzy`, `emotional`, `hybrid` (po jednym łaziku) i `swarm_emotional` (trzy
łaziki). D1 na mapie z wąwozami i na Marsie, D2 na Marsie i Atakamie.

- **D1. Upadek ze stromego zbocza:** siatka `steep_slope_fall_probability` i `overturn_recovery_probability`.
- **D2. Piasek:** siatka `sand_stuck_probability`.

**Miara główna:** liczba wywrotek (D1) albo utknięć (D2) na łazika; drugorzędne: przeżycie, pokrycie, lęk przed
bezpiecznym gruntem.

**Oczekiwania:** `fuzzy` i `hybrid` omijają strome zbocza i piasek od początku, `emotional` dopiero po pierwszym
wypadku, o ile go przeżyje; przewaga reguł rośnie z prawdopodobieństwem upadku, a przy 0,4 i powrocie 0,5 łazik z lękiem
często nie dożywa nauki. Na mapie z wąwozami bezpieczny regolit bywa stromy (TODO, etap 1), więc lęk przed bezpiecznym
gruntem mierzymy osobno.

### E. Bogate środowisko: wszystkie zagrożenia naraz (n = 200)

Gotowe jako część `hazards` badania. Cztery zagrożenia nagłe naraz, każde losowo, z domyślną częstością, strefą i
obrażeniami; niebo ostrzega 5 kroków przed deszczem i burzą (domyślnie 3), drgania i przechył 2 kroki jak domyślnie.
Zagrożenia terenu są takie, jakie są na mapie. Mapy: Mars (krater Jezero), Atakama i mapa proceduralna z
wąwozem (`--map procedural --gorges`). Łaziki: standardowy (`online`), `emotional`, `fuzzy` i `hybrid`, po jednym, oraz rój trzech `emotional`.
Misje: eksploracja (500 kroków) i dojście do celu. Razem 3 mapy × 5 wariantów × 2 misje × n epizodów (przy n = 200:
6000).

Zmiany z 17 grudnia. Po pierwszym przebiegu, w którym `fuzzy` i `hybrid` wypadły prawie tak samo, zdarzenia przychodzą
do łazika (deszcz i burza ze środkiem na łaziku, kamienie nad łazikiem na dnie wąwozu, krawędź pod nim). Przy strefie
losowej znak na niebie widzi każdy łazik, a deszcz spada zwykle daleko, więc większość prób była niesparowana i gasiła
lęk; 60% epizodów łazika `hybrid` nie miało ani jednej pary. Teraz każde zdarzenie jest próbą, a jedna para wystarcza do
reakcji na sam sygnał (tempo uczenia 0,75). W drugim przebiegu zdarzenia były też dwa razy częstsze niż domyślnie. Łazik
trafiał wtedy na zdarzenie średnio co 35 kroków, a ostrzeżenie trwające 3 kroki często nie wystarczało, żeby dojść do
skał przed deszczem, więc łaziki przeżywały rzadko (`fuzzy` 44–66% eksploracji, w pierwszym przebiegu 86–91%). Dlatego w
trzecim przebiegu częstość wróciła do domyślnej, a niebo ostrzega 5 kroków wcześniej. W czwartym przebiegu kamienie
spadają tylko na dno wąwozu, ze ścian po obu jego stronach: lawina zaczyna się nad łazikiem z prawdopodobieństwem 0,02
na każdy krok, w którym łazik stoi na dnie wąwozu, a obok samotnego głazu, na zboczu wydmy i pod pojedynczą ścianą nie
zaczyna się wcale (w trzecim: 0,005 na krok, gdziekolwiek łazik był, u podnóża najbliższej mu stromej ściany). W piątym
przebiegu (18 grudnia) łazik `fuzzy` nie ma już odruchu bezwarunkowego; reszta jest jak w czwartym. W szóstym (też 18
grudnia) silne lęki przed terenem wygasają wolniej (`fear_persistence` 0,8, README 7.4). Zmienia to tylko łazik
`emotional`, bo tylko on uczy się bać terenu.

Ustalenia z 17 grudnia, które obowiązują w tej części: pola przy dużych głazach u podnóża ściany są schronieniem przed
burzą i meteorytami; udana ucieczka podtrzymuje lęk (zagrożenie widziane kamerami też łączy się z sygnałem); łazik
`fuzzy` zna pola przy skałach jako bezpieczne i nie ma reguły o podnóżu ani krawędzi ściany; kamienie spadają tylko
na dno wąwozu, a nie na łazika stojącego przy samotnym głazie.

Ustalenia z 18 i 28 grudnia: łazik `fuzzy` nie ma modułu lęku i nie reaguje na żadne zagrożenie nagłe, a u pozostałych
samo zagrożenie nie wywołuje już ucieczki, uruchamia ją tylko lęk warunkowy. Porównanie `fuzzy`–`hybrid` pokazuje więc
zysk z samego lęku warunkowego. Opisane wyżej przebiegi 1–6 są sprzed zmiany z 28 grudnia; obowiązują wyniki siódmego,
podane niżej.

Reakcje łazików: standardowy i `fuzzy` nie reagują na zagrożenia nagłe; `emotional`, rój i `hybrid` uczą się sygnałów
i uciekają, gdy wyuczony sygnał obudzi lęk (do skał przed meteorytami i piorunami, od ściany przed kamieniami
i oberwaną krawędzią), przy czym `emotional` i rój uczą się również terenu, a `hybrid` zna go z reguł.

**Porównania** (testy parowane po ziarnie, osobno dla każdej mapy i misji, Holm na całej tabeli): standardowy wobec
`fuzzy` (reguły terenu), standardowy wobec `emotional` (lęk przed terenem i lęk warunkowy), `fuzzy` wobec
`hybrid` (lęk warunkowy dodany do reguł), `emotional` wobec `hybrid` (reguły
zamiast lęku przed terenem). Miary testów: przeżycie w obu misjach, odkryty teren w eksploracji, dojście do celu w
drugiej misji.

**Miara główna:** przeżycie (`hybrid` wobec `fuzzy` i wobec `emotional`); drugorzędne: pokrycie, osiągnięte cele,
utracone łaziki według przyczyny, przeżycie przy równym dystansie (Kaplan–Meier po ruchach, TODO, pytanie 4).

**Oczekiwania:** `hybrid` traci mniej łazików przez zagrożenia nagłe niż `fuzzy` i mniej przez teren niż `emotional`,
więc przeżywa najczęściej. Meteoryty i burza nigdy nie przychodzą razem, więc w E jest ich nieco mniej niż w tabelach.

**Wynik** (siódmy przebieg, 28 grudnia, n = 200, 6000 symulacji, ucieczka tylko na lęk warunkowy): oczekiwania
potwierdziły się co do przeżycia. Na trzech mapach razem `hybrid` traci przez zagrożenia nagłe 23,8% łazików (`fuzzy`
31,2%), a przez teren 13,7% (`emotional` 44,8%), i przeżywa najczęściej: 72,0% eksploracji i 53,0% dojść do celu
(`fuzzy` 61,7% i 47,7%, `emotional` 29,2% i 32,7%). Różnica `hybrid`–`fuzzy` wynosi +10,3 punktu w eksploracji
(p < 0,001 po Holmie) i +5,3 w dojściu do celu (p = 0,008 po Holmie). Miary drugorzędne przy 500 krokach nie różnią się
istotnie: odkryty teren 36,6% wobec 35,0%, ukończone trasy 45,2% wobec 44,0%. Przy 1000 krokach przewaga w eksploracji
zostaje (+9,3 punktu), odkryty teren jest istotnie większy (+3,6 punktu), a w dojściu do celu jest remis. Każdy łazik
`emotional` i `hybrid`, który przeżył pierwszy deszcz albo pierwszą burzę, zna potem jej sygnał (V po pierwszym
zdarzeniu 0,79–0,81). Szczegóły: README 9.3 i TODO (etap 4).

### F. Scenariusze kontrolne (deterministyczne)

Pojedyncze sytuacje z ustalonym ziarnem i ręcznie wywołanym zdarzeniem, do pokazu w przeglądarce i jako testy
regresji. Większość jest już testami w `tests/test_storms.py` i `tests/test_wall_hazards.py`.

| | Sytuacja | Oczekiwane zachowanie |
|---|---|---|
| F1 | łazik chowa się przed meteorytami przy głazach u podnóża ściany, gdy zaczynają się drgania | odjeżdża od ściany: zagrożenie z gruntu ma pierwszeństwo przed niebem |
| F2 | łazik ładuje się na otwartym terenie, gdy pioruny biją w zasięgu | przerywa ładowanie i jedzie do skał |
| F3 | łazik na krawędzi po jednym upadku czuje przechył | zjeżdża z krawędzi w czasie ostrzeżenia, nie spada |
| F4 | łazik uciekł przed lawiną w porę | lęk przed drganiami zostaje (widział spadające kamienie) |
| F5 | po dwóch lawinach (V = 0,94) przychodzą same drgania | V maleje do 0,75, 0,6, 0,48 i 0,38: łazik odjeżdża od ściany przy trzech pierwszych, przy czwartym już nie |
| F6 | dwa łaziki w burzy: jeden na otwartym terenie, drugi przy głazach | piorun trafia łazika na otwartym terenie, drugi traci tylko 20% prądu z gruntu |

F1 nie rozwiązuje konfliktu do końca: schronienie przed meteorytami bywa u podnóża ściany, czyli tam, gdzie spadają
kamienie. Wybór schronienia nie omija dziś podnóży ścian (TODO, do ustalenia w zespole).

### G. Rój i wspólna wiedza (n = 200)

Protokół B dla burzy i lawiny na mapie z wąwozami, trzy łaziki `swarm_emotional`: ze skojarzeniami przesyłanymi przez radio i bez nich
(`swarm_share_fear` = False). **Miara:** trafienia i ekspozycja łazików w zdarzeniach, zanim każdy z nich sam
doświadczył zagrożenia. **Oczekiwanie:** z radiem łaziki reagują na sygnał wcześniej. To najprostsza postać wspólnej
bazy doświadczeń z zadania 6.

## 6. Miary

| Miara | Definicja | Skąd |
|---|---|---|
| przeżycie | łazik czynny na koniec (nie zniszczony i nie wywrócony na stałe) | `survival_rate`, `rovers_survived` |
| przyczyna utraty | meteoryt, piorun, kamienie, krawędź, kadłub, koła, bateria, wywrotka | `loss_cause`, `lost_to_*` |
| ekspozycja na zdarzenie | kroki w zasięgu zagrożenia poza schronieniem (niebo) albo przy ścianie (grunt) | `exposed_shower_steps`, `storm_exposed_steps`, `rockfall_exposed_steps` |
| obrażenia na zdarzenie | kadłub, przy piorunie także bateria | `damage_during_shower`, `storm_damage`, `rockfall_damage`, `collapse_damage` |
| trafienia i upadki | | `meteor_hits`, `central_meteor_hits`, `storm_hits`, `storm_direct_hits`, `rockfall_hits`, `rockfall_direct_hits`, `collapse_falls` |
| reakcja z wyprzedzeniem | odsetek sygnałów, po których łazik ruszył do skał albo od ściany, zanim przyszło zagrożenie | dziennik: `shelter_sought`, `away_sought` (do dopisania) |
| opóźnienie reakcji | kroki od początku sygnału do reakcji | j.w. |
| koszt fałszywego alarmu | kroki w schronieniu albo z dala od ściany na jeden fałszywy alarm | `false_alarm_shelter_steps`, `false_alarm_away_steps` |
| skojarzenie | V przed każdym zdarzeniem i na koniec | `cue_association_final`, `tremor_association_final`, `tilt_association_final`; krzywe V (dla gruntu do dopisania) |
| szybkość nabywania i wygaszania | numer zdarzenia, po którym V ≥ 0,5; liczba fałszywych alarmów do V < 0,5 | z krzywych V |
| wdrukowania jednym aktem | | `cue_imprints_one_act`, `tremor_imprints_one_act`, `tilt_imprints_one_act` |
| misja | odkryty teren, osiągnięte cele | `coverage_discovered`, `mission_success`, `goal_reached` |
| wywrotki | | `overturns`, `recoveries`, `overturned` |
| lęk przed bezpiecznym gruntem | | `fears_safe_ground` |
| zmiany terenu | głazy po lawinach, oberwane krawędzie | `terrain_changes` |

## 7. Statystyka

- Porównania parami po mapach: przeżycie testem McNemara, miary ciągłe testem Wilcoxona dla par; poprawka Holma w
  obrębie każdej części. Średnio po siatce: test Wilcoxona na średnich z map, jak w `study --parts meteors`.
- Trend zysku z częstością (C): test Page'a dla uporządkowanych poziomów (`scipy.stats.page_trend_test`).
- Przeżycie podajemy z 95% przedziałem Wilsona, różnice średnich z 95% przedziałem bootstrapowym.
- Miary główne i oczekiwania są ustalone w tym dokumencie przed uruchomieniem; każdą zmianę po pilotażu dopisujemy z
  datą i powodem.

## 8. Co trzeba dopisać przed uruchomieniem

Dzisiejsze polecenia (`uv run study`) liczą tylko meteoryty. Trzeba:

1. dodać części `hazard-pilot`, `hazard-learning`, `hazard-rates`, `predictable` i `swarm-signals` do
   `root/study.py` (część E jest już gotowa jako `hazards`) (protokoły i siatki jako dane, jak `METEOR_PROTOCOLS`);
2. uogólnić `sky_event_measures` na wszystkie zagrożenia: zdarzenia doświadczone, ekspozycja i obrażenia na zdarzenie,
   reakcja z wyprzedzeniem i jej opóźnienie, koszt fałszywego alarmu, krzywe V drgań i przechyłu;
3. dodać wyzwalacz „zaplanowany, gdy łazik jest blisko ściany” dla lawiny (jeśli pilotaż go wymaga) i przełączenie
   fałszywych alarmów w połowie epizodu dla osunięcia;
4. dodać wykresy: krzywe V każdego sygnału, przeżycie wobec częstości, Kaplan–Meier po ruchach;
5. napisać testy nowych części (jak `tests/test_study_conditioning.py`) i sprawdzić je na n = 2 w katalogu tymczasowym.

Szacunkowa liczba symulacji: B 3600, C 22 200, D 10 000, E 5200 (4800 + wariant 400), G 800, razem około 42 000 epizodów (pilotaż osobno);
epizody roju liczą się dłużej, bo jadą w nich trzy łaziki.
Czas jednego epizodu zmierzy pilotaż; jeśli całość nie zmieści się w jednej nocy obliczeń, najpierw zmniejszamy n w
siatkach C.

## 9. Kolejność i polecenia

1. Dopisanie części z punktu 8 i testy.
2. Pilotaż: `uv run study --parts hazard-pilot --base-seed 0 -n 20 --workers 8 --output results/hazards_pilot`.
3. Poprawki po pilotażu, dopisane tutaj z datą.
4. Części B, C, D, E i G na ziarnach 1000–1199, np.
   `uv run study --parts hazard-learning -n 200 --map procedural --gorges --workers 12 --output results/hazards`.
5. Opis wyników w README (rozdział 9) i w TODO.

Część E (`hazards`) można uruchomić już teraz, niezależnie od reszty; sama przechodzi przez trzy mapy, więc `--map`
jej nie dotyczy:

```bash
uv run study --parts hazards -n 200 --workers 12 --output results/study_hazards
```

Już dziś można obejrzeć pojedynczy epizod protokołu B, np. lawinę na mapie z wąwozami:

```bash
uv run simulate --navigation-mode hybrid --rovers 1 --map procedural --gorges --seed 3 \
  --rockfalls --rockfall-trigger scheduled --rockfall-schedule 30,80,130,180,480 \
  --rockfall-false-alarm-schedule 230,280,330,380,430 --rockfall-zone rover --output <katalog>
```

To samo w przeglądarce: `uv run server --map procedural --gorges` i przyciski *Rock avalanche* / *Tremor only*.

## 10. Związek z zadaniami 1–6 i grupami roboczymi

Propozycja do omówienia na spotkaniu 16 grudnia; numery zadań jak w notatce z 15 grudnia.

| Zadanie | Co daje ten plan |
|---|---|
| 0. Realistyczny Mars | mapy Jezero i Atakamy, fizyka trakcji; uwaga o realizmie częstości (punkt 2) |
| 1. Hierarchiczność: poziom biologiczny | zaprogramowany odruch (ucieczka do skał, od ściany), który uruchamia dopiero lęk warunkowy (wyuczony sygnał): B i C mierzą jego nabywanie i skutek; automatyzacji czynnościowej (łańcuchów odruchów warunkowych) w modelu nie ma |
| 1. Poziom emocjonalny | dwa kierunki reakcji: *do* (skały) i *od* (ściana); F1 sprawdza ich pierwszeństwo |
| 1. Poziom świadomy | reguły fuzzy jako wiedza ekspercka: D i E |
| 2. Struktury metabolizmu informacyjnego (Bielecki 2021; Mazur: korelator) | krzywe skojarzeń V jako zapis pamięci korelatora (B) |
| 3. Centrum sterowania, homeostat | alarmy homeostatu i kolejność reakcji (F) |
| 4. Ewolucja struktur MI | nabywanie, wygaszanie i zapominanie skojarzeń (B, C); dłuższe misje do dodania |
| 5. Dwie fazy MI (tabela emocji) | poza planem; do ustalenia, czym w modelu są te fazy |
| 6. Kulturowa baza danych | G: wymiana skojarzeń przez radio jako najprostsza wspólna baza |

Możliwy podział: **grupa 1, środowisko i zagrożenia** (zadania 0, 1 biologiczny, 3; części A–D i F) oraz **grupa 2,
struktury metabolizmu informacyjnego i wiedza** (zadania 1 emocjonalny i świadomy, 2, 4, 5, 6; części E i G).

## 11. Pytania otwarte

Pytania 3, 5, 6 i 7 z [TODO.md](../TODO.md) (*Do ustalenia w zespole*) rozstrzygnięto 17 grudnia (schronienie u
podnóża ściany zostaje, udana ucieczka podtrzymuje lęk, reguły fuzzy bez reguły o podnóżu i krawędzi, testy na trzech
mapach). Otwarte zostają: lęk przed terenem w trybie łączonym (pytanie 1), porównywanie przy równym dystansie
(pytanie 4) i podział na grupy robocze (pytanie 8).
