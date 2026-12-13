# Scenariusze zagrożeń oparte na modelu automatyzacji (Bielecki 2014)

Źródło: A. Bielecki, *A Model of Human Activity Automatization as a Basis of
Artificial Intelligence Systems*, IEEE Trans. Autonomous Mental Development
6(3), 2014 (`IEEE_odruch-1.pdf`).

### S1. Deszcz meteorytów ✅
- **Przebieg:** łazik jedzie po otwartym terenie, wokół spadają bolidy (kratery, odłamki, fala uderzeniowa). Łazik zatrzymuje się, żeby pobrać próbkę. Wtedy jeden bolid leci prosto na niego.
- **Bodziec:** radar/kamera wykrywa bolid na kursie kolizyjnym, 1,25 s do uderzenia. Unik bokiem zajmuje 0,35 s, więc okno T = 0,90 s.
- **Poziomy:** moduł kognitywny (1,35 s) nie zdąży i łazik zostaje trafiony; częściowa automatyzacja (0,70 s) robi unik w ostatniej chwili; odruch (≈0,15 s) robi unik z zapasem.
- **Lęk warunkowy:** ślad lęku w miejscu uderzenia. Zagrożenie jest losowe, więc lęk przypisany do miejsca prawie nic nie daje. Przydaje się dopiero lęk przypisany do *sytuacji*, co jest kierunkiem rozszerzenia modelu.
- **Symulacja w Pythonie (rozszerzenie):** deszcz jest teraz też zdarzeniem symulacji (`src/environment/events.py`, `--meteors`). Poprzedza go sygnał: zmiana barwy nieba widziana kamerą. Łazik `emotional` uczy się go bać na dwa sposoby: jednoaktowo przy trafieniu meteorem pod sygnałem albo stopniowo wg Rescorli–Wagnera przy każdym deszczu po sygnale. Sygnał bez deszczu wygasza ten lęk. Po wyuczeniu sam sygnał wysyła łazika do schronienia przy głazach albo go spowalnia. `fuzzy` chowa się przy każdym sygnale (odruch bezwarunkowy wstawiony przez projektanta), `online` nie reaguje. Opis w README (*Meteor showers and the conditioned fear of the sky sign*), badanie: `uv run study --parts conditioning`. Animacja scenariusza w panelu 3D pozostaje osobna; bolidy uderzeń z symulacji rysuje `server/js/simulation/EnvironmentLayer.js`.
- **Wniosek z artykułu:** bodziec jest prosty i częsty w czasie roju, czyli spełnia warunek opłacalności automatyzacji.

### S2. Burza piaskowa z wyładowaniami ✅
- **Przebieg:** niebo ciemnieje, rośnie gęstość optyczna, pojawia się mgła pyłowa i wiatr niesie pył. Ładowanie słoneczne spada do zera, a bateria powoli się rozładowuje. W chmurze pyłu zaczynają się wyładowania elektrostatyczne.
- **Bodziec:** skok natężenia pola elektrycznego na maszcie i „ognie św. Elma” na antenie, 0,55 s do trafienia.
- **Reakcja:** odruch odcina magistralę zasilania i opuszcza maszt (tryb bezpieczny).
- **Poziomy:** tylko odruch zdąży (0,12–0,16 s): elektronika przeżywa, antena jest osmalona. Częściowa automatyzacja (0,70 s) i moduł kognitywny kończą się spaleniem elektroniki.
- **Lęk warunkowy:** ślad lęku plus podniesiony stres w czasie burzy (poziom emocjonalny).
- **Wniosek z artykułu:** to przykład, gdzie **odruch bezwarunkowy** zaprojektowany z góry jest konieczny. Za mało jest trafień piorunem, żeby odruch warunkowy zdążył się wytrenować przed pierwszą szkodą. Pasuje to do uwagi z artykułu, że odruchy bezwarunkowe są sensowne tam, gdzie z góry wiadomo, jakie sytuacje są typowe.

### S3. Zawalenie krawędzi wąwozu i upadek ✅
- **Przebieg:** w terenie zostaje wycięty kręty wąwóz (dno szerokości 3 komórek, ściany ok. 2,5 jednostki). Łazik jedzie wzdłuż krawędzi. Krawędź pod kołami zaczyna się osuwać, odłamki spadają na dno.
- **Bodziec:** utrata podparcia kół i przechył, 0,45 s do punktu przewrotu.
- **Poziomy:** odruch cofa łazik na ostatnią pewną komórkę i ten zostaje na krawędzi. Częściowa automatyzacja i moduł kognitywny reagują za późno: łazik zsuwa się, koziołkuje, spada na dno i ląduje na boku.
- **Lęk warunkowy:** ślad lęku na zawalonej krawędzi, więc w kolejnych przejazdach łazik omija krawędź.
- **Wniosek z artykułu:** po odruchu bodziec alarmowy włącza z powrotem moduł kognitywny, który przeplanowuje trasę dalej od krawędzi.

### S4. Lawina kamienna w wąwozie ✅
- **Przebieg:** łazik jedzie dnem wąwozu. Słychać dudnienie (drgania kamery), z obu krawędzi odrywają się głazy, staczają po ścianach, odbijają się i zasypują dno.
- **Bodziec:** sygnał sejsmiczny i pękanie krawędzi, 1,0 s do upadku pierwszych głazów.
- **Poziomy:** odruch i częściowa automatyzacja wycofują łazik pełnym biegiem wstecz, a gruz blokuje wąwóz przed nim. Moduł kognitywny (1,35 s) nie zdąży i łazik zostaje przygnieciony.
- **Lęk warunkowy:** ślad lęku na strefie osuwiska. Przejazd jest zablokowany, więc trzeba przeplanować trasę.
- **Wniosek z artykułu:** to przykład automatyzacji w **złożonej scenie** (ograniczona przestrzeń, wiele obiektów). Artykuł pokazuje, że właśnie w takich warunkach zysk z odruchów jest największy.

### S5. Utknięcie w sypkim piasku
- **Przebieg:** łazik wjeżdża na wydmę lub zasypany lej (LooseSand). Poślizg kół rośnie powyżej 60%, prędkość spada do zera, koła się zakopują.
- **Bodziec:** poślizg (różnica między obrotami kół a odometrią wizualną) i wzrost prądu silników.
- **Reakcja:** odruch zatrzymuje napęd, zanim koła się zakopią, i cofa łazik po własnych śladach. Reakcja kognitywna to analiza mapy i manewr „wahadłowy”.
- **Okno:** 2–4 s. Odruch nie musi być bardzo szybki, ale musi zadziałać przed zakopaniem osi.
- **Lęk warunkowy:** utrwalenie lęku przed teksturą „rippled sand”. To dobry kandydat na odruch warunkowy, bo zdarza się często.
- **3D (propozycja):** cząstki piasku spod kół, łazik opadający o 0,1 i obracające się w miejscu koła.

### S6. Ugrzęźnięcie w bagnie / solnisku (Atakama)
- **Przebieg:** po rzadkim deszczu solnisko (salar) mięknie, a skorupa solna pęka pod kołami.
- **Bodziec:** nagły spadek nośności i przechył do przodu.
- **Reakcja:** natychmiastowe cofnięcie (odruch) albo próba przejazdu z większą prędkością (decyzja kognitywna, ryzykowna).
- **Lęk warunkowy:** lęk przed jasną, gładką powierzchnią po opadzie. To kontekst z dwoma bodźcami (kolor plus wilgotność), czyli przykład złożonej struktury, którą automatyzacja upraszcza.
- Odwołanie do artykułu: „marsh terrain” w scenie *hard* (Fig. 10). W tej scenie odruchy warunkowe pokonały bezwarunkowe.

### S7. Zsunięcie się po ostrym zboczu
- **Przebieg:** trawers zbocza 25–35°. Sypka warstwa zaczyna się zsuwać i łazik przesuwa się bokiem w dół.
- **Bodziec:** boczny poślizg i przechył powyżej progu.
- **Reakcja:** odruch skręca przodem w dół stoku (ustawienie wzdłuż linii spadku), co zapobiega przewrotowi. Reakcja kognitywna zatrzymuje łazik i oblicza manewr.
- **Okno:** 0,6–1,0 s.
- **Lęk warunkowy:** lęk przed nachyleniem > α_safe w połączeniu z teksturą piasku.

### S8. Uwięzienie w głębokim cieniu i rozładowanie baterii
- **Przebieg:** łazik wjeżdża do krateru po stronie zacienionej (DeepShadow). Panele nie ładują, a zjazd był łatwy, ale podjazd na stromej ścianie zużywa więcej energii niż jest w baterii.
- **Bodziec:** bilans energii (prognoza zużycia na powrót > stan baterii minus rezerwa) przy braku ładowania.
- **Reakcja:** to zagrożenie powolne, więc moduł kognitywny zdąży. Odruch ma jednak sens jako **bezpiecznik**: przy spadku do progu następuje natychmiastowy zwrot do ostatniej oświetlonej komórki, bez czekania na planer.
- **Lęk warunkowy:** lęk przed wjazdem do cienia przy baterii < 50% (lęk zależny od stanu wewnętrznego, czyli homeostatu).
- **Uwaga z artykułu:** tu automatyzacja **się nie opłaca**. Zdarzenie jest rzadkie i złożone (zależy od wielu czynników), więc według IMT globalne zachowania nie podlegają automatyzacji.

### S9. Uszkodzenie koła na kamieniu
- **Przebieg:** wjazd na ostry kamień lub graniaste pole głazów (Ventifacts). Skok momentu na kole i pęknięcie bieżnika.
- **Bodziec:** skok prądu silnika koła i uderzenie zarejestrowane przez IMU.
- **Reakcja:** odruch natychmiast zmniejsza moment (jak odruch cofnięcia ręki). Moduł kognitywny planuje objazd.
- **Okno:** 0,3 s. Po tym czasie bieżnik pęka.
- **Lęk warunkowy:** lęk przed teksturą „ventifacts”, który obniża dopuszczalną prędkość.
