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
| S1. Deszcz meteorytów | spoza artykułów | działa (`--meteors`) | jest |
| S2. Burza piaskowa z wyładowaniami | spoza artykułów | tylko pył, bez wyładowań | jest |
| S3. Osunięcie się krawędzi wąwozu | spoza artykułów | brak | jest |
| S4. Lawina kamieni w wąwozie | spoza artykułów | brak | jest |
| S5. Utknięcie w sypkim piasku | artykuł z 2025 | działa | brak |
| S6. Ugrzęźnięcie w solnisku | spoza artykułów | brak | brak |
| S7. Zsunięcie się ze stromego zbocza | wzmianka w artykule z 2025 | częściowo | brak |
| S8. Rozładowanie baterii w głębokim cieniu | spoza artykułów | działa | brak |
| S9. Uszkodzenie koła na ostrym kamieniu | artykuł z 2017 | działa | brak |

Lęku warunkowego uczą się w symulacji łaziki w trybach `emotional` i `swarm_emotional`.

**Animacje S1–S4 nie pokazują jeszcze lęku warunkowego.** Łazik reaguje w nich według modelu odruchów
(`server/js/hazards/ReflexController.js`), a lęk jest tylko znacznikiem na ziemi. Ich przerobienie jest w
[TODO](../TODO.md) (etap 3).

## Scenariusze

Każdy scenariusz jest opisany krokami algorytmu: przebieg pierwszego zdarzenia, **alarm** detektorów wewnętrznych,
**wzorzec** zapisany z pamięci krótkotrwałej i zachowanie łazika **następnym razem**, gdy okoliczności się powtórzą.

### S1. Deszcz meteorytów

- **Przebieg:** niebo zmienia barwę, a po chwili wokół łazika spadają bolidy. Jeden z nich albo jego odłamki trafiają w
  łazika.
- **Alarm:** nagłe uszkodzenie kadłuba.
- **Wzorzec:** zmieniona barwa nieba tuż przed uderzeniem. Samo miejsce niewiele mówi, bo meteoryty spadają losowo.
- **Następnym razem:** już zmiana barwy nieba sprawia, że łazik przerywa jazdę i jedzie do schronienia przy głazach lub
  stromej ścianie.
- **Artykuły:** podobny przykład podaje artykuł z 2017: zwierzę, które na polu zaatakował drapieżny ptak, unika potem
  otwartych przestrzeni.
- **Symulacja:** działa. Łazik uczy się też stopniowo: każdy deszcz po sygnale wzmacnia lęk, nawet gdy nic w niego nie
  trafi (artykuł z 2025 opisuje takie warunkowanie dla bodźców, które nie zagrażają agentowi). Sygnał bez deszczu
  osłabia lęk; tego wygaszania w artykułach nie ma. Szczegóły: [README](../README.md) (6.10 i 7.5), badanie:
  `uv run study --parts conditioning`.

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
  Wyładowań, pola elektrycznego i stanu elektroniki nie ma.

### S3. Osunięcie się krawędzi wąwozu

- **Przebieg:** łazik jedzie wzdłuż wąwozu. Krawędź pod kołami osuwa się, łazik spada na dno i się przewraca.
- **Alarm:** gwałtowny przechył, a po upadku uszkodzenie kadłuba i kół.
- **Wzorzec:** jazda tuż przy krawędzi: brak gruntu po jednej stronie, wygląd skraju i narastający przechył.
- **Następnym razem:** gdy odczyty znów wskazują na bliskość krawędzi, łazik cofa się od niej i prowadzi trasę dalej od
  skraju. Boi się każdej podobnej krawędzi, nie tylko tej, która się osunęła.
- **Symulacja:** osunięcia nie ma. Na mapie z wąwozami (`--map procedural --gorges`) ściany są stromymi zboczami, na
  których łazik może się wywrócić, i tego już się uczy.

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
