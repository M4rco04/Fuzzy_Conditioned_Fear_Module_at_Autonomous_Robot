# Scenariusze zagrożeń oparte na lęku warunkowym (Bielecki 2017, 2025)

Dziewięć zagrożeń, na które może trafić łazik, opisanych algorytmem lęku warunkowego z dwóch artykułów:

- **2017:** A. Bielecki, M. Bielecka, P. Bielecki, *Conditioned Anxiety Mechanism as a Basis for a Procedure of Control
  Module of an Autonomous Robot*, ICAISC 2017, LNAI 10246, s. 390–398 ([ICAISC_2017.pdf](../ICAISC_2017.pdf));
- **2025:** A. Bielecki, R. Bielecki, *Functional properties of the autonomous robot equipped with the model of
  conditioned anxiety* ([2025_Space_Konf_cor3.docx](../2025_Space_Konf_cor3.docx)).

Z artykułów pochodzą algorytm i dwa zagrożenia: sypki piasek (S5) i małe przeszkody uszkadzające pojazd (S9).
Pozostałych zagrożeń w artykułach nie ma, dobrano je do tego projektu.

## Algorytm

Wszystkich zagrożeń misji nie da się przewidzieć, więc łazik nie dostaje gotowych reakcji, tylko sposób, w jaki sam się
ich uczy.

**Uczenie się:**

1. Łazik stale czyta receptory (kamery, LIDAR) i trzyma odczyty z ostatnich chwil w pamięci krótkotrwałej.
2. Śledzi też detektory wewnętrzne: baterię, stan kadłuba i kół, poślizg.
3. Gdy któryś z nich zgłosi alarm, łazik zapisuje całą zawartość pamięci krótkotrwałej jako nowy wzorzec zagrożenia.

**Reakcja:**

1. Łazik stale porównuje bieżące odczyty z zapisanymi wzorcami.
2. Gdy są podobne do któregoś z nich, zatrzymuje się i cofa, aż przestaną być podobne.
3. Potem objeżdża niebezpieczne miejsce i wraca do zadania (2025).

W scenariuszach ważne są trzy cechy tego algorytmu:

- **Wystarczy jedno zdarzenie, ale łazik musi je przeżyć.** Zagrożenie może więc być rzadkie, byle pierwsze spotkanie
  nie kończyło misji.
- **Zapisane zostają wszystkie okoliczności,** także przypadkowe, bo po jednym zdarzeniu nie da się oddzielić ważnych od
  nieważnych. Łazik boi się potem wszystkiego, co podobne, a po wielu zdarzeniach może bać się prawie wszystkiego, jak
  w ataku paniki (2025).
- **Najcenniejsze są okoliczności, które poprzedzają zdarzenie** (2017). Dzięki nim łazik wycofuje się, zanim coś mu się
  stanie.

Jak te kroki działają w symulacji i czym różnią się od artykułów, opisuje [README](../README.md) (2.10 i 7.3–7.5).

**Odruch i lęk warunkowy.** Przy zagrożeniach nagłych (S1–S4) sama ucieczka jest zaprogramowanym odruchem (Bielecki
2014): przed meteorytami i piorunami do skał, czyli na bezpieczny grunt przy dużych głazach, które przejmują 80%
obrażeń, a przed kamieniami i oberwaną krawędzią od ściany. Uruchamia ją jednak dopiero lęk warunkowy: wyuczony sygnał
budzi lęk (V ≥ 0,5), lęk podnosi stres, a stres wyzwala ucieczkę, która trwa do końca zagrożenia. Zagrożenie, którego
sygnału łazik jeszcze nie zna, powoduje tylko obrażenia i stres, bez ucieczki. Do 28 grudnia 2026 łazik uciekał także
przed samym zagrożeniem. Teorię opisuje [README](../README.md) (2.6).

## Stan realizacji

| Scenariusz | Pochodzenie zagrożenia | Symulacja w Pythonie | Animacja 3D |
|---|---|---|---|
| S1. Deszcz meteorytów | spoza artykułów | działa (`--meteors`), z polem rażenia | działa na łazika symulacji |
| S2. Burza piaskowa z wyładowaniami | spoza artykułów | działa (`--storms`): burza z piorunami; burza pyłowa osobno, jako nieruchomy teren | działa na łazika symulacji; pokaz zostaje |
| S3. Osunięcie się krawędzi wąwozu | spoza artykułów | działa (`--collapses`) na krawędzi stromej ściany | działa na łazika symulacji; pokaz zostaje |
| S4. Lawina kamieni w wąwozie | spoza artykułów | działa (`--rockfalls`) na dnie wąwozu, u podnóża jego ścian | działa na łazika symulacji; pokaz zostaje |
| S5. Utknięcie w sypkim piasku | artykuł z 2025 | działa | brak |
| S6. Ugrzęźnięcie w solnisku | spoza artykułów | brak | brak |
| S7. Zsunięcie się ze stromego zbocza | wzmianka w artykule z 2025 | częściowo | brak |
| S8. Rozładowanie baterii w głębokim cieniu | spoza artykułów | działa | brak |
| S9. Uszkodzenie koła na ostrym kamieniu | artykuł z 2017 | działa | brak |

Sygnałów zagrożeń nagłych (znak na niebie, ciemne niebo burzy, drgania, przechył) uczą się w symulacji łaziki w trybach
`emotional`, `swarm_emotional` i `hybrid`; tylko one uciekają przed tymi zagrożeniami. Tryb `hybrid` ocenia teren regułami
fuzzy (zagrożenia znane z góry), a na zagrożenia niespodziewane reaguje tak jak łazik z lękiem. Tryby `fuzzy` i `online`
nie mają modułu lęku i nie reagują na zagrożenia nagłe wcale (`fuzzy` od 18 grudnia). Plan testów tych zagrożeń:
[plan_testow_zagrozen.md](plan_testow_zagrozen.md).

Animacje są w panelu **HAZARDS · CONDITIONED FEAR** przeglądarki (`uv run server`):

- **In the simulation** (S1–S4): po dwa przyciski na zagrożenie: *Meteor shower* / *Sign only (false alarm)*, *Storm* /
  *Dark sky only*, *Rock avalanche* / *Tremor only*, *Edge collapse* / *Tilt only*. Pierwszy wywołuje sygnał i
  zagrożenie wokół łazika wybranego w panelu symulacji (lawinę w najbliższym mu wąwozie, osunięcie przy najbliższej
  mu ścianie), drugi sam sygnał. Łazik reaguje tak jak w symulacji, zależnie od trybu. Panel pokazuje jego pamięć krótkotrwałą, siłę lęku przed
  sygnałem z progiem reakcji, samą reakcję i stan kadłuba, a scena: pole rażenia meteorytów, pioruny, spadające kamienie,
  oberwaną krawędź i nowe głazy.
- **Demonstrations** (S2–S4): pokazy na osobnym łaziku, bez wpływu na symulację, objaśniające algorytm krok po kroku. Za
  pierwszym razem łazik obrywa (kadłub −30), alarm zapisuje okoliczności sprzed wypadku, a następnym razem łazik
  rozpoznaje je i wycofuje się w porę. Łazik kontrolny (*No fear (control)*) niczego się nie uczy, więc czwarty wypadek
  go niszczy.

## Scenariusze

Każdy scenariusz jest opisany krokami algorytmu: przebieg pierwszego zdarzenia, **alarm** detektorów wewnętrznych,
**wzorzec** zapisany z pamięci krótkotrwałej i zachowanie łazika **następnym razem**, gdy okoliczności się powtórzą.

### S1. Deszcz meteorytów

- **Przebieg:** niebo zmienia barwę, a po chwili wokół łazika spadają bolidy. Jeden z nich albo jego odłamki trafiają w
  łazika.
- **Alarm:** nagłe uszkodzenie kadłuba przez odłamki meteorytu, który spadł obok.
- **Wzorzec:** zmieniona barwa nieba tuż przed uderzeniem. Samo miejsce niewiele mówi, bo meteoryty spadają losowo.
- **Następnym razem:** już zmiana barwy nieba sprawia, że łazik przerywa jazdę i jedzie do schronienia przy dużych
  głazach.
- **Artykuły:** podobny przykład podaje artykuł z 2017: zwierzę, które na polu zaatakował drapieżny ptak, unika potem
  otwartych przestrzeni.
- **Symulacja:** działa (`--meteors`), opis niżej. Szczegóły: [README](../README.md) (2.6, 2.7, 6.10 i 7.5).

**Koszt uderzenia (pole rażenia).** Meteoryt, który spadnie na pole łazika, niszczy go. Odłamki rozlatują się od miejsca
uderzenia, więc łazik oddalony o d pól traci 35/d² punktów kadłuba, najdalej 3 pola od uderzenia
(`MeteorConfig.hull_damage`). Schronienie, czyli pole przy dużych głazach, przejmuje 80% obrażeń:

| Odległość od uderzenia | Otwarty teren | Schronienie |
|---|---|---|
| 0 pól (trafienie centralne) | 100, zniszczenie | 20 |
| 1 pole | 35 | 7 |
| 2 pola | 8,75 | 1,75 |
| 3 pola | 3,89 | 0,78 |
| 4 pola i więcej | 0 | 0 |

**Uczenie się.** Każdy punkt utraconego kadłuba to 4 punkty stresu. Uderzenie w sąsiednie pole daje stres 140, powyżej
progu alarmu `S_crit` = 55: łazik je przeżywa i jednym aktem zapamiętuje znak na niebie (V = 1). Uderzenie dwa lub trzy
pola dalej (stres 35 albo 15,6) łazik odczuwa, ale samo nie wywołuje alarmu. Trafienie centralne niczego nie uczy, bo
łazik ginie; w artykułach też wzorzec zapisuje tylko ten, kto zdarzenie przeżył. Lęk rośnie także bez alarmu: każdy
deszcz po znaku, nawet bez trafienia, dodaje 0,75·(1 − V) (Rescorla–Wagner; artykuł z 2025 opisuje takie warunkowanie
dla bodźców, które nie zagrażają agentowi). Już jedna para daje V = 0,75, powyżej progu reakcji 0,5: warunkowanie lęku
zachodzi w jednej próbie (Fanselow 1990), więc następny znak sam podnosi stres i wysyła łazika do schronienia. Sam znak bez deszczu mnoży V przez 0,8; tego wygaszania w artykułach nie ma.

**Reakcja.** Tak reagują łaziki z lękiem warunkowym (`emotional`, `swarm_emotional`, `hybrid`); V to siła lęku przed
znakiem:

| Sytuacja | Reakcja |
|---|---|
| Znak na niebie, V < 0,25 | Jedzie dalej z misją. |
| Znak, 0,25 ≤ V < 0,5 | Zwalnia: co drugi krok czeka i nie wjeżdża na pola, których jeszcze nie widział. |
| Znak, V ≥ 0,5 | Jedzie do najbliższego znanego schronienia w zasięgu 6 ruchów i czeka w nim. |
| Meteoryty spadają w jego zasięgu, V < 0,5 | Nie ucieka: ponosi obrażenia, które podnoszą stres. Alarm po trafieniu zapisuje znak; jeśli V sięgnie 0,5, łazik ucieka jeszcze w tym samym deszczu. |
| Meteoryty spadają w jego zasięgu, V ≥ 0,5 | Jedzie dalej do schronienia albo czeka w nim do końca deszczu. |
| Brak znanego schronienia w zasięgu 6 ruchów | Jedzie dalej z misją: stojąc na otwartym terenie, niczego nie zyskuje, a jadąc, może trafić na schronienie albo wyjechać ze strefy. |

Droga do schronienia omija teren, z którego łazik by się wycofał. Dla porównania łaziki `fuzzy` i `online` nie mają
modułu lęku i nie chowają się wcale, ani na znak, ani gdy meteoryty już spadają.

**Dlaczego schronienie, a nie cofanie.** Algorytm z artykułów cofa łazika, aż okoliczności przestaną być podobne do
wzorca. To działa przy niebezpiecznym miejscu, ale znak jest na niebie i widać go wszędzie. Meteoryty spadają w strefie
o promieniu 8 pól, a przez 3 kroki ostrzeżenia łazik odjedzie najwyżej o 3 pola. Pomaga osłona, bo schronienie przejmuje
80% obrażeń. Wcześniej łazik bez schronienia w zasięgu stawał i czekał do końca deszczu. Jazda dalej podniosła przeżycie
z 38,2% do 46,7% (mapy 100–249, 2 i 3 meteoryty na krok, jeszcze przy dawnej regule schronienia, test parami, p <
0,0001), a promień szukania 8 lub 10 ruchów zamiast 6 nic nie zmienił.

**Wyniki.** Badanie `uv run study --parts meteors` (200 odłożonych map na każdym terenie, 28 grudnia 2026): jeden łazik
w eksploracji, teren oceniają wszędzie te same reguły fuzzy, a łaziki różnią się tylko reakcją na niebo. Przeżycie przy
domyślnych 2 meteorytach na krok, Mars / Atakama / mapa z wąwozem:

| Reakcja na niebo | 5 deszczy + 5 fałszywych alarmów | 10 deszczy |
|---|---|---|
| Brak (tak jeździ `fuzzy`) | 49,5% / 40,0% / 61,5% | 24,5% / 20,5% / 51,0% |
| Lęk warunkowy (tryb `hybrid`) | 70,5% / 54,5% / 77,0% | 43,0% / 31,5% / 69,5% |

Średnio po gęstościach od 1 do 8 meteorytów na krok łazik z lękiem warunkowym przeżywa o 9–15 punktów procentowych
częściej niż łazik bez reakcji (p < 0,001 po poprawce Holma na każdej mapie). Ceną są fałszywe alarmy: przy każdym łazik
z lękiem spędza w schronieniu 1,2–1,6 kroku, a łazik bez wyuczonego znaku wcale. Pełne tabele: [README](../README.md) (9.3).

**Animacja w przeglądarce.** Przycisk *Meteor shower* w panelu **HAZARDS · CONDITIONED FEAR** nie odtwarza nagrania,
tylko wywołuje zdarzenie w symulacji Pythona: znak na niebie, a po 3 krokach deszcz wokół łazika wybranego w panelu
symulacji. Łazik reaguje według swojego trybu, bez żadnego skryptu, a obrażenia liczy pole rażenia z tabeli wyżej. Każde
uderzenie pokazuje na chwilę swoje pole rażenia na ziemi: czerwone pole trafienia, pomarańczowe pola o 1 dalej, żółte o
2 i bladożółte o 3. Panel pokazuje, co łazik widzi na niebie, siłę lęku V z progiem 0,5, reakcję i kadłub, a dziennik
pod nim: znak, deszcz, trafienia z odległością, zapis znaku i jego wygaszanie. *Sign only (false alarm)* wywołuje sam
znak, który wygasza lęk.

### S2. Burza piaskowa z wyładowaniami

- **Przebieg:** niebo ciemnieje, pył gęstnieje, ładowanie słoneczne słabnie. W chmurze pyłu rośnie pole elektryczne, aż
  wyładowanie trafia w maszt.
- **Alarm:** uszkodzona elektronika i nagła utrata energii.
- **Wzorzec:** ciemniejące niebo, gęsty pył, słabnące ładowanie i pole elektryczne rosnące na maszcie.
- **Następnym razem:** łazik wycofuje się, gdy niebo ciemnieje i przybywa pyłu, czyli na długo przed wyładowaniem. Jeśli
  burza objęła całą okolicę, cofanie nie zmieni okoliczności, więc łazik staje, opuszcza maszt i czeka. To
  rozszerzenie algorytmu.
- **Uwaga:** wyładowania są rzadkie, ale lękowi warunkowemu to nie przeszkadza: wystarczy jedno, jeśli elektronika je
  przetrwa.
- **Symulacja:** działa (`--storms`, `StormConfig`), jako burza z piorunami osobna od burzy pyłowej:
  - **sygnał:** niebo ciemnieje i nabiera fioletowej barwy na 3 kroki przed burzą i w jej trakcie; kamera odczytuje
    tę barwę z szumem, a łazik uczy się jej osobno od znaku przed meteorytami;
  - **zagrożenie:** przez 8 kroków w strefie o promieniu 6 bije średnio 1 piorun na krok. Łazik na otwartym terenie
    jest najwyższym punktem w okolicy, więc piorun, który spada najwyżej pole od niego, trafia w niego: kadłub −35 i
    bateria −15 (stres 215, alarm, który łazik przeżywa i który zapisuje sygnał jednym aktem). Prąd w gruncie odbiera
    6/d² kadłuba i 2/d² baterii do 2 pól;
  - **bez wyuczonego sygnału** same pioruny powodują tylko obrażenia i stres, bez ucieczki;
  - **lęk warunkowy:** na wyuczone ciemne niebo łazik jedzie do skał przed pierwszym piorunem i zostaje tam do końca
    burzy. Przy dużych głazach nie przyciąga piorunów i traci tylko 20% prądu z gruntu. Ciemne niebo bez burzy
    wygasza lęk. Maszt i stan elektroniki nie są modelowane, a cios przyjmują kadłub i bateria;
  - **burza pyłowa** (`DustStorm`) zostaje nieruchomym obszarem, który skraca zasięg kamer i osłabia ładowanie. Łazik z
    niską baterią nie ładuje się w cieniu pyłu, jeśli starczy mu energii na dojazd do nasłonecznionego bezpiecznego
    gruntu z zapasem 20 punktów (`solar_reserve`). Ładuje się przy burzy tylko wtedy, gdy dalej by nie dojechał.
- **Animacja:** przyciski *Storm* i *Dark sky only* działają na łazika symulacji: niebo ciemnieje, a każdy piorun z
  symulacji uderza w scenę. Pokaz *Dust storm with lightning* zostaje: pierwsze wyładowanie uszkadza łazika i uczy go
  wzorca (ciemniejące niebo, pył, słabnące ładowanie); przy drugiej burzy łazik wycofuje się, zanim uderzy piorun.

### S3. Osunięcie się krawędzi wąwozu

- **Przebieg:** łazik jedzie wzdłuż wąwozu. Krawędź pod kołami osuwa się, łazik spada na dno i się przewraca.
- **Alarm:** gwałtowny przechył, a po upadku uszkodzenie kadłuba i kół.
- **Wzorzec:** jazda tuż przy krawędzi: brak gruntu po jednej stronie, wygląd skraju i narastający przechył.
- **Następnym razem:** gdy odczyty znów wskazują na bliskość krawędzi, łazik cofa się od niej i prowadzi trasę dalej od
  skraju. Boi się każdej podobnej krawędzi, nie tylko tej, która się osunęła.
- **Symulacja:** działa (`--collapses`, `CollapseConfig`). Krawędź to przejezdne pola obok stromej ściany, położone
  wyżej od niej:
  - **sygnał:** gdy łazik stoi na krawędzi, z prawdopodobieństwem 0,05 na krok zaczyna się ona osuwać: przez 2 kroki
    grunt się przechyla i pęka (czuć to na osuwającym się odcinku i pole wokół);
  - **zagrożenie:** odcinek krawędzi o promieniu 1 odrywa się i staje stromym zboczem. Łazik, który na nim został,
    spada: wywraca się (wstaje z prawdopodobieństwem 0,7), traci 30 punktów kadłuba i 20 kół (stres 200, alarm);
  - **lęk warunkowy:** krawędź odrywa się, zanim łazik zdąży ruszyć, więc ratuje go tylko reakcja na sygnał:
    na wyuczony przechył cofa się z krawędzi na pole z dala od stromych ścian, zanim krawędź się oberwie;
  - **wzorcem jest przechył,** a nie wygląd skraju. Przechył, po którym grunt się uspokaja, wygasza lęk;
  - na mapach prawdziwych rzeźba jest syntetyczna i krawędź pokrywa się z podnóżem ściany, więc osunięcie ma sens
    głównie na mapie z wąwozami (`--map procedural --gorges`).
- **Animacja:** przyciski *Edge collapse* i *Tilt only* działają na łazika symulacji: krawędź pęka, a potem odrywa się
  w chmurze pyłu i zapada. Pokaz *Ravine edge collapse* zostaje (przycisk *Carve ravine* rzeźbi wąwóz na scenie): za
  pierwszym razem krawędź osuwa się pod łazikiem; za drugim łazik rozpoznaje skraj i odjeżdża od niego.

### S4. Lawina kamieni w wąwozie

- **Przebieg:** łazik jedzie dnem wąwozu. Grunt drży, z krawędzi odrywają się głazy, staczają po ścianach, uderzają w
  łazika i zasypują przejazd.
- **Alarm:** uszkodzenie kadłuba.
- **Wzorzec:** ciasne przejście między ścianami, cień na dnie i drgania gruntu tuż przed lawiną.
- **Następnym razem:** gdy w wąwozie zaczyna drżeć grunt, łazik od razu wycofuje się drogą, którą przyjechał. Po jednym
  zdarzeniu boi się też samych ciasnych miejsc, więc może omijać wąwozy, w których nic mu nie grozi.
- **Artykuły:** artykuł z 2017 objaśnia lęk na podobnym przykładzie: zwierzę, które drapieżnik zaatakował w ciasnym
  wąwozie, powinno potem unikać ciasnych miejsc.
- **Symulacja:** działa (`--rockfalls`, `RockfallConfig`). Kamienie spadają tylko w wąwozie, ze ścian na jego dno. Dno
  wąwozu to przejezdne pole, które wzdłuż jednej z trzech osi siatki ma po obu stronach, najwyżej 6 pól dalej, wyższą
  od siebie ścianę (`gorge_width`); ściana to spójny ciąg co najmniej 6 stromych pól (`wall_min_cells`). Samotny głaz,
  zbocze wydmy ani pojedyncza ściana na otwartym terenie nie tworzą wąwozu i nic tam nie spada. Podnóże ściany to
  przejezdne pola najwyżej 1 pole od stromej ściany, położone niżej od niej:
  - **wyzwalacz losowy:** w każdym kroku, w którym łazik stoi na dnie wąwozu, lawina zaczyna się nad nim z
    prawdopodobieństwem 0,02 (do 17 grudnia 0,005 na krok, gdziekolwiek łazik był, u podnóża dowolnej stromej ściany,
    także samotnego głazu na równinie);
  - **sygnał:** przez 2 kroki grunt drży; czuć to w strefie i do 2 pól od niej;
  - **zagrożenie:** przez 3 kroki kamienie spadają na podnóże ścian wąwozu w strefie o promieniu 4: każde pole z
    prawdopodobieństwem 0,2 na krok. Na środku szerokiego dna łazik jest poza ich zasięgiem. Kamień odbiera 30 punktów
    kadłuba łazikowi na tym polu (stres 120, alarm) i 8 łazikowi obok. Głazy nie osłaniają, bo to one spadają. Kamień,
    który zatrzyma się na pustym polu, zostaje na nim jako duży głaz z prawdopodobieństwem 0,2: teren się zmienia, a
    obok nowego głazu przybywa schronienia przed meteorytami i piorunami;
  - **bez wyuczonego sygnału** same spadające kamienie powodują tylko obrażenia i stres, bez ucieczki;
  - **lęk warunkowy:** na wyuczone drgania odjeżdża od ściany, zanim spadnie pierwszy kamień. Drgania łączą się z lawiną także
    wtedy, gdy łazik zdążył uciec i tylko widział spadające kamienie, więc udana ucieczka nie wygasza lęku; wygaszają go
    dopiero drgania, po których nic nie spada;
  - **wzorcem są drgania,** a nie wygląd wąwozu: łazik nie zaczyna się bać ciasnych miejsc.
- **Animacja:** przyciski *Rock avalanche* i *Tremor only* działają na łazika symulacji: kamera drży, a kamienie z
  symulacji spadają ze ścian najbliższego wąwozu i zostają jako głazy. Pokaz *Rock avalanche in the ravine* zostaje: za
  pierwszym razem głazy uderzają w łazika; za drugim łazik wycofuje się, gdy tylko zadrży grunt.
- **Konflikt z S1:** schronieniem przed meteorytami jest tylko pole przy dużych głazach, a stroma ściana nie osłania.
  Gdy jednak głazy leżą przy ścianie, schronienie wypada u jej podnóża, czyli w najgorszym miejscu w czasie lawiny. W
  symulacji zagrożenie z gruntu ma pierwszeństwo: łazik, który poczuje drgania w schronieniu, odjeżdża od ściany. Sam
  wybór schronienia nie omija podnóży ścian i 17 grudnia ustalono, że tak zostaje ([TODO](../TODO.md), pytanie 3).
  Kamienie spadają tylko na dno wąwozu, więc konflikt dotyczy już tylko głazów na dnie wąwozu.

### S5. Utknięcie w sypkim piasku

- **Przebieg:** łazik wjeżdża w sypki piasek. Koła buksują i się zakopują, a prędkość spada prawie do zera.
- **Alarm:** spadek prędkości mimo stałego napędu i większe zużycie energii.
- **Wzorzec:** barwa podłoża przed łazikiem, odczytana przednią kamerą.
- **Następnym razem:** na widok podobnej barwy łazik zatrzymuje się, cofa i objeżdża piasek.
- **Artykuły:** to eksperyment z artykułu z 2025, wzorowany na łaziku Spirit, który w 2009 roku ugrzązł w piasku na
  Marsie. Robot z lękiem warunkowym ukończył 23 z 30 misji (77%), robot bez niego 10 z 30 (33%).
- **Symulacja:** działa (`LooseSand`). Słabiej zapamiętany zostaje także teren, po którym łazik jechał tuż przedtem.
- **Animacja (propozycja):** piasek wylatujący spod kół, koła obracające się w miejscu i łazik zapadający się o 0,1
  jednostki sceny.

### S6. Ugrzęźnięcie w solnisku (Atakama)

- **Przebieg:** po rzadkim deszczu solnisko mięknie. Skorupa solna pęka pod kołami i łazik zapada się przodem.
- **Alarm:** taki jak w S5, a do tego nagły przechył do przodu.
- **Wzorzec:** jasna, gładka powierzchnia i wilgoć po deszczu.
- **Następnym razem:** łazik cofa się przed jasną, gładką powierzchnią i objeżdża solnisko.
- **Uwaga:** groźne jest dopiero połączenie obu cech, ale jedno zdarzenie tego nie pokazuje. Łazik boi się więc także
  suchego solniska, po którym mógłby przejechać.
- **Symulacja:** brak; nie ma takiej klasy terenu ani opadów.

### S7. Zsunięcie się ze stromego zbocza

- **Przebieg:** łazik jedzie w poprzek zbocza o nachyleniu 25–35°. Sypka warstwa rusza, łazik zsuwa się bokiem i może
  się wywrócić.
- **Alarm:** boczny poślizg i przechył, a po wywrotce uszkodzenie kadłuba i kół.
- **Wzorzec:** nachylenie i barwa podłoża.
- **Następnym razem:** łazik nie wjeżdża na podobne zbocze, a z takiego, na którym już jest, wycofuje się po własnych
  śladach.
- **Artykuły:** artykuł z 2025 wymienia śliskie podłoże na stromym zboczu jako typowy problem łazików kołowych.
- **Symulacja:** częściowo. Na stromym zboczu (`SteepSlope`) łazik może się wywrócić, a na pochyłym piasku łatwiej
  grzęźnie. Zsuwania się bokiem nie ma, a wzorcem jest sama barwa. Do testów scenariuszowych prawdopodobieństwo upadku
  można ustawić na sztywno (`--steep-fall-probability`); domyślnie decyduje model trakcji.

### S8. Rozładowanie baterii w głębokim cieniu

- **Przebieg:** łazik zjeżdża w zacienioną część krateru. Panele nie ładują, zimno przyspiesza rozładowanie, a podjazd z
  powrotem kosztuje więcej energii niż zjazd.
- **Alarm:** zaburzona homeostaza, czyli szybki spadek baterii, a potem uszkodzenia od zimna. Artykuł z 2017 wymienia
  kłopoty z homeostazą wśród oznak zagrożenia.
- **Wzorzec:** ciemny obraz z kamer i brak ładowania.
- **Następnym razem:** gdy robi się podobnie ciemno, łazik zawraca i cofa się, aż znajdzie się w świetle.
- **Uwaga:** to zagrożenie powolne, bez jednej chwili, w której coś się psuje. Symulacja sumuje więc małe straty i
  zgłasza alarm, gdy przekroczą próg. Tego też nie ma w artykułach.
- **Symulacja:** działa (`DeepShadow`).

### S9. Uszkodzenie koła na ostrym kamieniu

- **Przebieg:** łazik wjeżdża na pole ostrych kamieni, których LIDAR nie widzi. Kamień rozcina bieżnik.
- **Alarm:** uszkodzenie koła.
- **Wzorzec:** wygląd podłoża, które kamera widziała tuż przed uszkodzeniem.
- **Następnym razem:** na widok podobnych kamieni łazik cofa się i szuka objazdu.
- **Artykuły:** odpowiada eksperymentowi z artykułu z 2017. Małych przeszkód nie widział LIDAR, tylko osobny czujnik, a
  robot nie wiedział z góry, że są groźne: dwa najechania go uszkadzały, trzecie niszczyło. Musiał sam skojarzyć
  wykrycie przeszkody z uszkodzeniem kilka sekund później. Robot z lękiem warunkowym zawiódł w 3 z 11 prób (27%), robot
  bez niego w 7 z 12 (58%).
- **Symulacja:** działa (`Ventifacts`).
