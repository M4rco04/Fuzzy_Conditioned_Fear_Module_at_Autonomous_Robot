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

Jak te kroki działają w symulacji i czym różnią się od artykułów, opisuje [README](../README.md) (2.9 i 7.3–7.5).

## Stan realizacji

| Scenariusz | Pochodzenie zagrożenia | Symulacja w Pythonie | Animacja 3D |
|---|---|---|---|
| S1. Deszcz meteorytów | spoza artykułów | działa (`--meteors`), z polem rażenia | działa na łazika symulacji |
| S2. Burza piaskowa z wyładowaniami | spoza artykułów | tylko pył, bez wyładowań | pokaz lęku warunkowego |
| S3. Osunięcie się krawędzi wąwozu | spoza artykułów | brak | pokaz lęku warunkowego |
| S4. Lawina kamieni w wąwozie | spoza artykułów | brak | pokaz lęku warunkowego |
| S5. Utknięcie w sypkim piasku | artykuł z 2025 | działa | brak |
| S6. Ugrzęźnięcie w solnisku | spoza artykułów | brak | brak |
| S7. Zsunięcie się ze stromego zbocza | wzmianka w artykule z 2025 | częściowo | brak |
| S8. Rozładowanie baterii w głębokim cieniu | spoza artykułów | działa | brak |
| S9. Uszkodzenie koła na ostrym kamieniu | artykuł z 2017 | działa | brak |

Lęku warunkowego uczą się w symulacji łaziki w trybach `emotional` i `swarm_emotional`. Tryb `hybrid` ocenia teren
regułami fuzzy (zagrożenia znane z góry), a znaku na niebie uczy się tak jak łazik z lękiem (zagrożenie niespodziewane).

Animacje są w panelu **HAZARDS · CONDITIONED FEAR** przeglądarki (`uv run server`):

- **In the simulation** (S1): przycisk *Meteor shower* wywołuje deszcz wokół łazika wybranego w panelu symulacji, a
  *Sign only (false alarm)* sam znak na niebie. Łazik reaguje tak jak w symulacji, zależnie od trybu. Panel pokazuje
  jego pamięć krótkotrwałą, siłę lęku przed znakiem z progiem reakcji, samą reakcję i stan kadłuba, a na ziemi widać
  pole rażenia każdego meteorytu.
- **Demonstrations** (S2–S4): pokazy na osobnym łaziku, bez wpływu na symulację. Za pierwszym razem łazik obrywa (kadłub
  −30), alarm zapisuje okoliczności sprzed wypadku, a następnym razem łazik rozpoznaje je i wycofuje się w porę. Łazik
  kontrolny (*No fear (control)*) niczego się nie uczy, więc czwarty wypadek go niszczy.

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
- **Symulacja:** działa (`--meteors`), opis niżej. Szczegóły: [README](../README.md) (2.6, 6.10 i 7.5).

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
łazik ginie; w artykułach też wzorzec zapisuje tylko ten, kto zdarzenie przeżył. Lęk rośnie także stopniowo: każdy
deszcz po znaku, nawet bez trafienia, dodaje 0,35·(1 − V) (Rescorla–Wagner; artykuł z 2025 opisuje takie warunkowanie
dla bodźców, które nie zagrażają agentowi). Sam znak bez deszczu mnoży V przez 0,8; tego wygaszania w artykułach nie ma.

**Reakcja.** Tak reagują łaziki z lękiem warunkowym (`emotional`, `swarm_emotional`, `hybrid`); V to siła lęku przed
znakiem:

| Sytuacja | Reakcja |
|---|---|
| Znak na niebie, V < 0,25 | Jedzie dalej z misją. |
| Znak, 0,25 ≤ V < 0,5 | Zwalnia: co drugi krok czeka i nie wjeżdża na pola, których jeszcze nie widział. |
| Znak, V ≥ 0,5 | Jedzie do najbliższego znanego schronienia w zasięgu 6 ruchów i czeka w nim. |
| Meteoryty spadają w jego zasięgu | Chowa się bez względu na V (reakcja wrodzona, ale bez ostrzeżenia) i czeka do końca deszczu. |
| Brak znanego schronienia w zasięgu 6 ruchów | Jedzie dalej z misją: stojąc na otwartym terenie, niczego nie zyskuje, a jadąc, może trafić na schronienie albo wyjechać ze strefy. |

Droga do schronienia omija teren, z którego łazik by się wycofał. Dla porównania reguły łazika `fuzzy` nic nie wiedzą o
znaku, więc chowa się dopiero wtedy, gdy meteoryty spadają, a `online` nie reaguje wcale.

**Dlaczego schronienie, a nie cofanie.** Algorytm z artykułów cofa łazika, aż okoliczności przestaną być podobne do
wzorca. To działa przy niebezpiecznym miejscu, ale znak jest na niebie i widać go wszędzie. Meteoryty spadają w strefie
o promieniu 8 pól, a przez 3 kroki ostrzeżenia łazik odjedzie najwyżej o 3 pola. Pomaga osłona, bo schronienie
przejmuje 80% obrażeń. Wcześniej łazik bez schronienia w zasięgu stawał i czekał do końca deszczu. Jazda dalej
podniosła przeżycie z 38,2% do 46,7% (mapy 100–249, 2 i 3 meteoryty na krok, test parami, p < 0,0001), a promień
szukania 8 lub 10 ruchów zamiast 6 nic nie zmienił.

**Wyniki.** Badanie `uv run study --parts meteors` (200 odłożonych map na każdym terenie, 15 grudnia 2026): jeden łazik
w eksploracji, teren oceniają wszędzie te same reguły fuzzy, a łaziki różnią się tylko reakcją na niebo. Badanie
przeprowadzono jeszcze przy dawnych regułach: schronieniem było też pole przy stromym zboczu, odłamki sięgały 2 pól, a
łazik `fuzzy` chował się przy każdym znaku według stałej reguły (dziś jej nie ma). Przeżycie przy domyślnych 2
meteorytach na krok, Mars / Atakama:

| Reakcja na niebo | 5 deszczy + 5 fałszywych alarmów | 10 deszczy |
|---|---|---|
| Brak | 61,0% / 49,5% | 28,0% / 25,0% |
| Tylko wrodzona (schronienie, gdy meteoryty już spadają) | 73,0% / 71,5% | 38,5% / 44,5% |
| Lęk warunkowy (tryb `hybrid`) | 83,0% / 80,0% | 60,5% / 62,0% |
| Stała reguła (`fuzzy`, schronienie przy każdym znaku) | 88,5% / 84,5% | 62,0% / 62,5% |

Średnio po gęstościach od 1 do 8 meteorytów na krok lęk warunkowy przeżywa o 7–9 punktów procentowych częściej niż
sama reakcja wrodzona (p < 0,001 na obu mapach). Przy samych deszczach dorównuje stałej regule, a gdy fałszywe alarmy
wygaszą lęk przed ostatnim deszczem, reguła wygrywa o 7–8 punktów. Za to przy fałszywym alarmie łazik z lękiem spędza
w schronieniu 1,2–1,8 kroku, a reguła 2,3–2,6. Pełne tabele: [README](../README.md) (9.3).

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
- **Symulacja:** burza pyłowa (`DustStorm`) jest nieruchomym obszarem, który skraca zasięg kamer i osłabia ładowanie.
  Wyładowań, pola elektrycznego i stanu elektroniki nie ma. Łazik z niską baterią nie ładuje się w cieniu pyłu, jeśli
  starczy mu energii na dojazd do nasłonecznionego bezpiecznego gruntu z zapasem 20 punktów (`solar_reserve`). Ładuje
  się przy burzy tylko wtedy, gdy dalej by nie dojechał.
- **Animacja:** pokaz *Dust storm with lightning*. Pierwsze wyładowanie uszkadza łazika i uczy go wzorca (ciemniejące
  niebo, pył, słabnące ładowanie); przy drugiej burzy łazik wycofuje się, zanim uderzy piorun.

### S3. Osunięcie się krawędzi wąwozu

- **Przebieg:** łazik jedzie wzdłuż wąwozu. Krawędź pod kołami osuwa się, łazik spada na dno i się przewraca.
- **Alarm:** gwałtowny przechył, a po upadku uszkodzenie kadłuba i kół.
- **Wzorzec:** jazda tuż przy krawędzi: brak gruntu po jednej stronie, wygląd skraju i narastający przechył.
- **Następnym razem:** gdy odczyty znów wskazują na bliskość krawędzi, łazik cofa się od niej i prowadzi trasę dalej od
  skraju. Boi się każdej podobnej krawędzi, nie tylko tej, która się osunęła.
- **Symulacja:** osunięcia nie ma. Na mapie z wąwozami (`--map procedural --gorges`) ściany są stromymi zboczami, na
  których łazik może się wywrócić, i tego już się uczy.
- **Animacja:** pokaz *Ravine edge collapse* (przycisk *Carve ravine* rzeźbi wąwóz na scenie). Za pierwszym razem
  krawędź osuwa się pod łazikiem; za drugim łazik rozpoznaje skraj i odjeżdża od niego.

### S4. Lawina kamieni w wąwozie

- **Przebieg:** łazik jedzie dnem wąwozu. Grunt drży, z krawędzi odrywają się głazy, staczają po ścianach, uderzają w
  łazika i zasypują przejazd.
- **Alarm:** uszkodzenie kadłuba.
- **Wzorzec:** ciasne przejście między ścianami, cień na dnie i drgania gruntu tuż przed lawiną.
- **Następnym razem:** gdy w wąwozie zaczyna drżeć grunt, łazik od razu wycofuje się drogą, którą przyjechał. Po jednym
  zdarzeniu boi się też samych ciasnych miejsc, więc może omijać wąwozy, w których nic mu nie grozi.
- **Artykuły:** artykuł z 2017 objaśnia lęk na podobnym przykładzie: zwierzę, które drapieżnik zaatakował w ciasnym
  wąwozie, powinno potem unikać ciasnych miejsc.
- **Symulacja:** brak.
- **Animacja:** pokaz *Rock avalanche in the ravine*. Za pierwszym razem głazy uderzają w łazika; za drugim łazik
  wycofuje się, gdy tylko zadrży grunt.
- **Konflikt z S1:** schronieniem przed meteorytami jest tylko pole przy dużych głazach, a stroma ściana nie osłania.
  Gdy jednak głazy leżą przy ścianie, schronienie wypada u jej podnóża, czyli w najgorszym miejscu w czasie lawiny.
  Jeśli S4 trafi do symulacji, wybór schronienia musi brać pod uwagę oba zagrożenia: łazik, który boi się ciasnych
  miejsc, nie powinien chować się przed deszczem w wąwozie.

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
  grzęźnie. Zsuwania się bokiem nie ma, a wzorcem jest sama barwa.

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
