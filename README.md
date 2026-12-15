# Fuzzy Conditioned Fear Module at Autonomous Robot

## Table of Contents

- [1. Introduction](#1-introduction)
  - [1.1 About the project](#11-about-the-project)
  - [1.2 Scope](#12-scope)
  - [1.3 Project status](#13-project-status)
  - [1.4 Further documentation](#14-further-documentation)
- [2. Theoretical Background](#2-theoretical-background)
  - [2.1 Conditioned anxiety](#21-conditioned-anxiety)
  - [2.2 Homeostat and alarms](#22-homeostat-and-alarms)
  - [2.3 Fear as a route cost](#23-fear-as-a-route-cost)
  - [2.4 Fuzzy rules](#24-fuzzy-rules)
  - [2.5 Classical conditioning of a warning sign](#25-classical-conditioning-of-a-warning-sign)
  - [2.6 Impact field of a meteorite](#26-impact-field-of-a-meteorite)
  - [2.7 Traction of a skid-steered rover](#27-traction-of-a-skid-steered-rover)
  - [2.8 Route search without a map](#28-route-search-without-a-map)
  - [2.9 Relation to the papers](#29-relation-to-the-papers)
- [3. Project Structure](#3-project-structure)
  - [3.1 Directory tree](#31-directory-tree)
  - [3.2 Main entry points](#32-main-entry-points)
  - [3.3 Source modules](#33-source-modules)
- [4. Installation and Running](#4-installation-and-running)
  - [4.1 Installation](#41-installation)
  - [4.2 Running the 3D viewer](#42-running-the-3d-viewer)
  - [4.3 Meteor showers and conditioned fear](#43-meteor-showers-and-conditioned-fear)
  - [4.4 Running one episode without the viewer](#44-running-one-episode-without-the-viewer)
  - [4.5 Terrain preview](#45-terrain-preview)
  - [4.6 Configuration](#46-configuration)
- [5. Input Data](#5-input-data)
  - [5.1 Real maps](#51-real-maps)
  - [5.2 Rebuilding the map rasters](#52-rebuilding-the-map-rasters)
  - [5.3 Rover data](#53-rover-data)
  - [5.4 Field data of Mars rovers](#54-field-data-of-mars-rovers)
- [6. Environment Model](#6-environment-model)
  - [6.1 Hex grid and terrain classes](#61-hex-grid-and-terrain-classes)
  - [6.2 Choice of the map window](#62-choice-of-the-map-window)
  - [6.3 Landforms smaller than the mapped units](#63-landforms-smaller-than-the-mapped-units)
  - [6.4 Slopes, shadow and dust](#64-slopes-shadow-and-dust)
  - [6.5 Traction and energy](#65-traction-and-energy)
  - [6.6 Loose sand](#66-loose-sand)
  - [6.7 Dust storms and solar power](#67-dust-storms-and-solar-power)
  - [6.8 Ventifacts and deep shadow](#68-ventifacts-and-deep-shadow)
  - [6.9 Effects of one entry](#69-effects-of-one-entry)
  - [6.10 Meteor showers](#610-meteor-showers)
  - [6.11 Generated terrain and gorge map](#611-generated-terrain-and-gorge-map)
- [7. Simulation and Agents](#7-simulation-and-agents)
  - [7.1 One simulation step](#71-one-simulation-step)
  - [7.2 Sensors](#72-sensors)
  - [7.3 Homeostat](#73-homeostat)
  - [7.4 Fear memory and retreat](#74-fear-memory-and-retreat)
  - [7.5 Conditioned fear of the sky sign](#75-conditioned-fear-of-the-sky-sign)
  - [7.6 Swarm](#76-swarm)
  - [7.7 Overturn, charging and turning](#77-overturn-charging-and-turning)
- [8. Navigation Strategies](#8-navigation-strategies)
  - [8.1 Available strategies](#81-available-strategies)
  - [8.2 Route cost](#82-route-cost)
  - [8.3 Goal navigation](#83-goal-navigation)
  - [8.4 Exploration](#84-exploration)
  - [8.5 Fuzzy rules](#85-fuzzy-rules)
  - [8.6 Known and unexpected hazards](#86-known-and-unexpected-hazards)
  - [8.7 Comparing strategies](#87-comparing-strategies)
- [9. Results and Viewer](#9-results-and-viewer)
  - [9.1 Main experiment](#91-main-experiment)
  - [9.2 Held-out study](#92-held-out-study)
  - [9.3 Meteor showers and conditioned fear](#93-meteor-showers-and-conditioned-fear)
  - [9.4 Output files](#94-output-files)
  - [9.5 The viewer](#95-the-viewer)
  - [9.6 Hazard scenarios](#96-hazard-scenarios)
  - [9.7 Server API](#97-server-api)
- [10. Testing and Validation](#10-testing-and-validation)
  - [10.1 Tests](#101-tests)
  - [10.2 Validation](#102-validation)
- [11. Assumptions and Limitations](#11-assumptions-and-limitations)
  - [11.1 Assumed values](#111-assumed-values)
  - [11.2 Simplifications](#112-simplifications)
- [12. References](#12-references)

## 1. Introduction

### 1.1 About the project

This project simulates an autonomous Mars rover whose control module learns to be afraid. The rover drives on a hex grid
cut from a real map, the Jezero crater on Mars or the Atacama Desert on Earth, and has to deal with two kinds of
hazards:

- **Known hazards** (steep slopes, sharp rocks, sand, shadow) are handled by **fuzzy logic**: expert rules turn the risk
  of the terrain and the state of the rover into a caution. The rules are given in advance and nothing is learned.
- **Unexpected hazards** are handled by **conditioned fear**, the mechanism of Bielecki et al. (2017) and Bielecki &
  Bielecki (2025): a rover that goes through a dangerous event learns in a single act to avoid the circumstances of that
  event. In the same way it learns that a sign in the sky announces a meteor shower.

The `hybrid` rover combines both: fuzzy rules for the terrain and conditioned fear of the sky sign. It is compared with
the rovers that have only one of the mechanisms, with a plain rover without either, and with a swarm that shares learned
dangers by radio.

The project continues
[Anxiety_Mechanism_at_Autonomous_Robot](https://github.com/M4rco04/Anxiety_Mechanism_at_Autonomous_Robot); everything
from that repository is included here.

### 1.2 Scope

- **Terrain:** windows of 50×50 hex cells of two real maps (50 m per cell on Mars, 20 m in the Atacama), or generated
  terrain, also with a network of gorges, with seven terrain classes: safe regolith, boulders, loose sand, ventifacts,
  steep slope, deep shadow and dust storm.
- **Rover:** a Pioneer P3-AT with the drive and traction measured by Wang et al. (2015); loose sand and dust storms are
  corrected with field data of Mars rovers.
- **Sudden event:** meteor showers announced by a change of the sky. A meteorite destroys a rover in the cell it hits
  and damages one up to three cells away.
- **Animated hazards** in the 3D viewer: a meteor shower that falls on the simulated rover, and demonstrations of
  conditioned fear with a dust storm with lightning, a rock avalanche and the collapse of a ravine edge.
- **Missions:** exploration of unknown terrain and goal navigation over three route points, up to 500 steps.

### 1.3 Project status

State of the branch `feature/gorge-map` on 15 December 2026 (`main` with the branch `robert` merged):

| Part | State |
|---|---|
| Real maps, terrain physics, homeostat, fear memory, swarm, experiments (the previous repository) | Done |
| Fuzzy rules for the known terrain hazards | Done: mode `fuzzy` |
| Conditioned fear of an unexpected hazard (meteor shower) with extinction, shelter and the impact field of a meteorite | Done: modes `emotional`, `swarm_emotional` and `hybrid` with `--meteors` |
| One rover with fuzzy rules for known and conditioned fear for unexpected hazards | Done for the meteor shower: mode `hybrid` ([8.6](#86-known-and-unexpected-hazards)) |
| 3D scenarios: meteor shower, dust storm with lightning, rock avalanche, ravine edge collapse | The meteor shower falls on the simulated rover; the other three are demonstrations of conditioned fear, not part of the simulation ([9.6](#96-hazard-scenarios)) |
| Generated terrain and gorge map | Merged from the branch `robert` ([6.11](#611-generated-terrain-and-gorge-map)) |

What is left, in what order and with which open questions is in [TODO.md](TODO.md) (in Polish).

### 1.4 Further documentation

| Document | Contents |
|---|---|
| [TODO.md](TODO.md) | Stage of the work and what is left to do (Polish) |
| [docs/scenariusze_lek_warunkowy.md](docs/scenariusze_lek_warunkowy.md) | Hazard scenarios S1–S9 described with the conditioned-anxiety algorithm, and how the viewer shows S1–S4 (Polish) |
| [docs/GORGE_3D_TERRAIN.md](docs/GORGE_3D_TERRAIN.md) | How the gorges are generated and drawn in the viewer |
| [src/agents/instruction.md](src/agents/instruction.md) | Original specification of the rover and the homeostat (Polish) |
| [src/agents/rover_moving_instruction.md](src/agents/rover_moving_instruction.md) | Original specification of the navigation module (Polish) |
| [report/Mars_Rover_Anxiety_Mechanism.pdf](report/Mars_Rover_Anxiety_Mechanism.pdf) | Project report of 20 November 2026, before the meteor showers; a [Polish version](report/Łazik_Marsjański_Mechanizm_Stresu_Raport.pdf) is next to it |
| [ICAISC_2017.pdf](ICAISC_2017.pdf), [2025_Space_Konf_cor3.docx](2025_Space_Konf_cor3.docx) | The two papers on conditioned anxiety |
| [sensors-15-09681.pdf](sensors-15-09681.pdf) | The paper on the drive of the Pioneer P3-AT |

## 2. Theoretical Background

This chapter summarises the ideas behind the model. Default values and details are in chapters 6–8.

### 2.1 Conditioned anxiety

Inner detectors track the state of the robot. An alarming reading triggers learning: the content of short-term memory,
i.e. what the sensors read during the last moments, is stored as a danger pattern. One dangerous experience is enough.
When the sensors later read something similar, the robot responds with fear: it stops, reverses until the circumstances
are no longer similar and looks for a way around. It therefore reacts *before* the damage instead of after it
(Bielecki et al. 2017; Bielecki & Bielecki 2025).

Two camera readings $c$ and $c'$ are similar when their distance in RGB space is within a tolerance $\theta$:

```math
\lVert c - c' \rVert \le \theta
```

### 2.2 Homeostat and alarms

The homeostat turns the inner detectors into one number, the stress. It adds up the battery used $\Delta B$, the wheel
slip $s$, the damage $\Delta C$ to hull and wheels taken in this step, and the slope $\alpha$ above a safe limit:

```math
S_{\mathrm{inst}} = w_1\,\Delta B + w_2\,s + w_{\mathrm{hull}}\,\Delta C_{\mathrm{hull}} + w_{\mathrm{wheel}}\,\Delta C_{\mathrm{wheel}} + w_5\,\max(0,\ \alpha - \alpha_{\mathrm{safe}})
```

```math
s = \max\!\left(0,\ 1 - \frac{V_{\mathrm{actual}}}{V_{\mathrm{target}}}\right), \qquad S_t = \beta\,S_{t-1} + (1-\beta)\,S_{\mathrm{inst}}
```

An alarm is raised by a strong shock, by lasting wheel slip, or by milder losses that add up ([7.3](#73-homeostat)).

### 2.3 Fear as a route cost

An alarm imprints the terrain under the rover with an intensity $I$. The fear fades with time and raises the cost of
every cell that looks the same, so the planner takes a detour when there is one:

```math
I_{\mathrm{eff}} = I\,e^{-\lambda_f\,\Delta t}, \qquad c_{\mathrm{fear}} = w_{\mathrm{fear}}\,I_{\mathrm{eff}}
```

### 2.4 Fuzzy rules

The fuzzy rover needs no experience. Rule $i$ applies to the degree $\mu_i$, the minimum of the memberships of its
conditions, and proposes a caution $z_i$. The caution of a cell is the weighted mean of the rules (zero-order Sugeno
inference):

```math
\mathrm{caution} = \frac{\sum_i \mu_i\,z_i}{\sum_i \mu_i}, \qquad 0 \le \mathrm{caution} \le 1
```

### 2.5 Classical conditioning of a warning sign

A neutral sign that is regularly followed by a danger starts to raise fear by itself. The association $V$ grows with
every shower that follows the sign (Rescorla–Wagner, learning rate $\eta$) and shrinks with every sign that is followed
by nothing (extinction, rate $\varepsilon$):

```math
V \leftarrow V + \eta\,(1 - V) \quad\text{(paired)}, \qquad V \leftarrow V\,(1 - \varepsilon) \quad\text{(unpaired)}
```

A strong event under the sign, here a meteor hit, imprints it in one act, as in 2.1. While the sign is seen, $V$ is the
fear it raises: from $V \ge 0.5$ the sign alone sends the rover to a shelter, from $V \ge 0.25$ it slows down
([7.5](#75-conditioned-fear-of-the-sky-sign)).

### 2.6 Impact field of a meteorite

A meteorite harms more than the spot it hits. New impact sites on Mars are found from orbit by the dark blast zones
around them, much larger than the crater and its ejecta (Daubar et al. 2013), and engineering models of the lunar
environment treat the fragments thrown out by impacts as a hazard of their own (DeStefano 2021). The model keeps the
simplest form of this: a meteorite destroys a rover in the cell it hits, and the damage of its fragments falls with the
square of the distance $d$ in cells, up to the impact radius $r$. A shelter takes the share $p$ of it:

```math
D(d) = \begin{cases} D_{\mathrm{direct}} & d = 0 \\ D_{\mathrm{splash}}/d^{2} & 1 \le d \le r \\ 0 & d > r \end{cases}
\qquad D_{\mathrm{shelter}}(d) = (1 - p)\,D(d)
```

$D_{\mathrm{direct}} = 100$ (the whole hull), $D_{\mathrm{splash}} = 35$, $r = 3$ and $p = 0.8$ are model values
([6.10](#610-meteor-showers)). A near hit is what the rover learns from: a destroyed rover learns nothing.

### 2.7 Traction of a skid-steered rover

The grip of a wheel follows from the shear stress under it, where $p$ is the contact pressure, $\mu$ the friction, $j$
the shear displacement and $K$ the shear deformation modulus (Wang et al. 2015, Eq. 17):

```math
\tau = p\,\mu\,\big(1 - e^{-j/K}\big)
```

The steepest slope the rover can climb is the one where gravity and the rolling resistance $f_r$ use up the whole grip.
For the measured values it is 19.7°:

```math
\sin\alpha + f_r\cos\alpha = \mu
```

### 2.8 Route search without a map

The rover does not know the map; it plans on the cells it has seen. Goal navigation uses LRTA\*: the rover keeps an
estimate $h$ of the cost from each cell to the goal and corrects it while driving:

```math
h(x) \leftarrow \max\!\Big(h(x),\ \min_{y}\,\big[c(x,y) + h(y)\big]\Big)
```

The version used here (LSS-LRTA\*, Koenig & Sun 2009) corrects a whole neighbourhood before every step
([8.3](#83-goal-navigation)).

### 2.9 Relation to the papers

| Paper | In this project |
|---|---|
| Inner detectors track the robot's state; an alarming reading triggers learning. | Homeostat (`src/agents/homeostat.py`) with three alarms: instantaneous stress `>= S_crit`, wheel slip (speed drop despite constant drive) for 3 steps in a row, and accumulated stress. |
| One-act learning: a single dangerous experience is enough. | One alarm imprints the terrain, with an intensity that follows the size of the danger (0.35–1). |
| Short-term memory of the last seconds; the whole content is stored as one danger pattern; "avoiding circumstances that preceded the dangerous event is even more efficient". | Short-term memory of the last 5 steps. The current terrain is imprinted fully and the preceding terrain (context) with up to half of that, weakened for familiar terrain (latent inhibition), so the rover does not start fearing everything. |
| Similarity = Euclidean distance between RGB readings with a threshold (2025). | `fear_rgb_tolerance = 24`; camera readings are noisy (σ = 5 per channel), so recognition is not perfect. The rover remembers, imprints and plans with what its camera read (the mean of its readings of a cell), never with the true colour. |
| If the circumstances are similar, stop and reverse until they no longer are; then go around (2025). | Retreat the way the rover came (only onto cells it has driven on) to a less feared neighbour, or along the cheapest way out over driven cells when all neighbours are feared as much. Then fear is a cost in route planning (detour). If no detour exists, the rover crosses on purpose (in exploration at most one fully feared cell). |
| Small obstacles detectable only by a dedicated sensor damage the robot; a damaged robot continues (2017). | Ventifacts are invisible to LIDAR and damage wheels; the damaged rover continues. After an overturn the rover gets back on its wheels with probability 70% and continues; otherwise its mission ends. |
| Simulated Pioneer robot (2017). | Drive and traction of the Pioneer P3-AT measured by Wang et al. (2015); the agent class keeps the name `Pioneer3DXAgent`. |
| Spirit stuck in sand; slippery pits trap the robot with probability 1/3 (2025). | Loose sand bogs the rover down: 12% per entry on flat sand, rising with the slope to certain embedding at 17°. It always digs out after 3–12 steps, which drains the battery, wears the wheels and raises stress, so the rover survives to learn the fear of sand. |
| The mission leads across two sand pits (2025). | Goal test: 3 legs, each route crosses hazardous terrain; fear memory is kept between legs. |
| "Panic attack": after many dangers the robot fears almost everything (2025). | Measured: fears per rover and rovers that fear plain safe regolith. |
| Simple vs. emotional robot, 11–30 missions each. | Paired seeds (the same maps for every variant), 95% confidence intervals (Wilson; bootstrap over simulations for several rovers on one map), McNemar and Wilcoxon tests. |
| An alarm stores the whole short-term memory, so also what preceded the danger (2017, 2025). | The sky reading is kept in short-term memory next to the terrain: a meteor hit under the warning sky imprints the sign in one act. A terrain accident does not imprint the sign, and a meteor hit does not imprint the ground ([7.5](#75-conditioned-fear-of-the-sky-sign)). |

**Extensions not in the papers:** meteor showers with an impact field, the sky sign and its gradual acquisition and
extinction, shelters; real and generated terrain maps; the traction model; the swarm that shares fears by radio;
exponential decay of fear; the stress formula of the homeostat and the accumulated-stress alarm; solar charging;
LRTA\* with a local lookahead; exploration from the start outwards; looking before driving onto unseen ground; the fuzzy
rover as a comparison without learning, whose rules know nothing of the sky sign; and the `hybrid` rover.

## 3. Project Structure

### 3.1 Directory tree

```text
Fuzzy_Conditioned_Fear_Module_at_Autonomous_Robot/
├── README.md
├── TODO.md                  stage of the work and what is left (Polish)
├── pyproject.toml           dependencies and commands (uv)
├── uv.lock                  locked versions
├── requirements.txt         dependencies for tools other than uv
├── show_map.py              terrain preview
├── config/                  all parameters and the meteor flags
├── src/
│   ├── environment/         real and generated maps, gorges, terrain classes, traction, meteor showers
│   ├── agents/              rover, homeostat, fear memory, original specifications
│   ├── navigation/          strategies, fuzzy rules, route search, exploration, shelter
│   ├── communication/       radio of the swarm
│   ├── model/               Mesa model, hex geometry
│   ├── simulation/          session and snapshots for the viewer
│   └── analytics/           metrics, statistics, figures, validation checks
├── root/                    experiment commands (analyze, study, tune, ...)
├── server/                  HTTP server and the three.js viewer
│   └── js/hazards/          hazard scenarios and the conditioned fear of the demonstrations
├── tests/                   pytest suite
├── docs/                    hazard scenarios, gorge terrain
├── real_maps/               source maps and their class rasters
├── report/                  project reports and their figures
├── *.pdf, *.docx            the papers behind the model
└── results/                 output of the experiments (not in git)
```

### 3.2 Main entry points

| Command | Purpose | Described in |
|---|---|---|
| `uv run server` | Live 3D viewer of a simulation | [4.2](#42-running-the-3d-viewer) |
| `uv run simulate` | One episode without the viewer | [4.4](#44-running-one-episode-without-the-viewer) |
| `uv run show_map` | Preview of a map window | [4.5](#45-terrain-preview) |
| `uv run analyze` | Main experiment: four variants, two tests | [8.7](#87-comparing-strategies) |
| `uv run study` | Publication study on held-out maps | [8.7](#87-comparing-strategies) |
| `uv run batch-run` | General Monte Carlo experiment | [8.7](#87-comparing-strategies) |
| `uv run tune` | Parameter grid on the calibration maps | [8.7](#87-comparing-strategies) |
| `uv run validate` | Checks of the maps and the terrain physics | [10.2](#102-validation) |
| `uv run build-real-maps` | Rebuilds the map rasters | [5.2](#52-rebuilding-the-map-rasters) |

### 3.3 Source modules

| Path | Contents |
|---|---|
| `config/config.py` | All parameters, validation, JSON round-trip, config hash. |
| `config/cli.py` | Command-line flags of meteor showers and conditioned fear (shared by `server` and `simulate`). |
| `src/environment/` | `real_maps.py` (windows of the real maps, landforms, slopes, shadow, dust), `gpkg.py` (GeoPackage reader and rasterizer), `generator.py` (generated terrain), `gorges.py` and `gorge_heights.py` (layout and heights of the gorges), `terrain.py` (terrain classes and effects), `traction.py` (P3-AT traction), `events.py` (meteor showers: warning, shower, impacts, false alarms). |
| `src/agents/` | `rover.py` (sensors, short-term memory, imprinting, conditioning, recovery, sand, charging), `homeostat.py`, `fear.py`. |
| `src/navigation/` | `strategies.py` (`online`, `emotional`, `fuzzy`, `swarm_emotional`, `hybrid`), `fuzzy.py` (fuzzy rules), `exploration.py` (nearest unseen terrain), `planning.py` (A\* used by the swarm to regroup), `costs.py` (risk-sensitive route cost), `energy.py` (where to charge, away from dust storms), `shelter.py` (shelter cells and the way to them), `observation.py`, `board.py`, `registry.py`, `types.py`, `scaffold.py` (non-scientific walker). |
| `src/communication/` | `radio.py` (packets), `swarm.py` (broadcast and delivery). |
| `src/model/` | `model.py` (Mesa `HexMultiGrid` model, spawning, goals with several legs, termination), `types.py` (hex geometry). |
| `src/simulation/session.py` | JSON snapshots for the viewer and headless runs. |
| `src/analytics/` | `metrics.py`, `analysis_plots.py` (figures of `analyze`), `study_plots.py` (figures of `study`), `validation.py` (checks of `validate`), `benchmark.py`, `plots.py`, `reporting.py`, `results.py` (`batch-run`). |
| `root/` | `analyze.py`, `study.py`, `validate.py`, `tune.py`, `run.py` (`simulate`), `batch_run.py` (`batch-run`). |
| `server/` | `server.py`, `simulation_runtime.py`, `terrain_data.py`, `index.html`, `styles.css`, `textures/`, `models/` and `js/`: scene, terrain (`terrain/Gorge*.js` and `ReliefBoost.js` for the gorges), rover models, panels; `core/HexGrid.js` (hex distance of the simulation); `simulation/EnvironmentLayer.js` draws the sky sign, the impacts and their impact field, `simulation/MeteorReport.js` turns a snapshot into the fear readout of a rover; `hazards/` holds the scenarios of [9.6](#96-hazard-scenarios), with `ConditionedFear.js` for the demonstrations. |

## 4. Installation and Running

### 4.1 Installation

The project uses [uv](https://docs.astral.sh/uv/) and needs Python 3.10 or newer. The dependencies install themselves on
the first `uv run`; the development tools are added with:

```bash
uv sync --extra dev
```

Run the commands from the root of the repository. Every command accepts `--help`.

Without uv, install `requirements.txt` with pip and start the modules directly, e.g. `python -m root.analyze` or
`python -m server.server`.

**PowerShell:** write a command in one line (the `\` at the end of a line works only in Bash) and put lists with commas
in quotes: `--meteor-schedule "40,90,140"`.

### 4.2 Running the 3D viewer

```bash
uv run server --navigation-mode emotional --rovers 1 --map atacama --seed 7
```

The server prints its address, by default `http://127.0.0.1:8000`; open it in a browser. The viewer is described in
[9.5](#95-the-viewer).

| Parameter | Default | Meaning |
|---|---|---|
| `--navigation-mode` | `scaffold` | Control of the rover: `online`, `emotional`, `fuzzy`, `swarm_emotional`, `hybrid` ([8.1](#81-available-strategies)) or `scaffold`, a non-scientific walker for checking the display. |
| `--mission-mode` | `exploration` | `exploration` or `goal_navigation`. |
| `--map` | `mars` | `mars` (Jezero crater), `atacama` (Atacama Desert) or `procedural` (generated terrain, [6.11](#611-generated-terrain-and-gorge-map)). |
| `--gorges` / `--no-gorges` | off | A network of gorges; only with `--map procedural`. |
| `--gorge-extent` | `full` | `full`: the main gorge crosses the map; `partial`: it covers 60% of it. |
| `--cell-m` | map default | Size of one hex cell in metres (50 on Mars, 20 in the Atacama). |
| `--seed` | `2025` | Seed; it picks the part of the map. |
| `--rovers` | `3` | Number of rovers. |
| `--max-steps` | `500` | Step limit. |
| `--charging` / `--no-charging` | on | Solar charging on safe ground. |
| `--host`, `--port` | `127.0.0.1`, `8000` | Server address. |
| meteor flags | showers from the panel | See [4.3](#43-meteor-showers-and-conditioned-fear). |

A gorge map with one rover that learns to fear the sky:

```bash
uv run server --map procedural --gorges --navigation-mode hybrid --rovers 1 --seed 7
```

### 4.3 Meteor showers and conditioned fear

`server` and `simulate` share these flags. In `simulate` meteor showers are off by default. The viewer starts with
`--meteor-trigger manual` instead, so no shower falls by itself, but the *Meteor shower* button of the hazard panel
starts one around the selected rover ([9.6](#96-hazard-scenarios)); `--no-meteors` switches that off.

```bash
# showers only from the panel buttons (the default of the viewer)
uv run server --navigation-mode hybrid --rovers 1

# three showers to learn the sign, then five signs without a shower to forget it
uv run server --navigation-mode emotional --rovers 1 --seed 7 --meteors --meteor-trigger scheduled --meteor-schedule "40,90,140" --false-alarm-schedule "200,240,280,320,360" --meteor-zone rover
```

| Parameter | Default | Meaning |
|---|---|---|
| `--meteors` / `--no-meteors` | off (`server`: on, `manual`) | Meteor showers. |
| `--meteor-trigger` | `random` | `random`, `scheduled` or `manual` (panel buttons and API only). |
| `--meteor-rate` | `0.01` | Chance per idle step that a warning starts (random trigger). |
| `--meteor-schedule` | – | Steps at which a warning followed by a shower starts, e.g. `"40,120"`. |
| `--false-alarm-schedule` | – | Steps at which a warning without a shower starts, e.g. `"200,240"`. |
| `--meteor-intensity` | `2.0` | Mean number of meteorites per shower step; a shower lasts 8 steps, so 16 per shower. |
| `--meteor-zone` | `random` | Centre of the shower zone: `random`, `rover` or `x,y`. |
| `--conditioned-fear` / `--no-conditioned-fear` | follows `--meteors` | Learned fear of the sky sign. |
| `--cue-learning-rate` | `0.35` | Learning rate per shower that followed the sign. |
| `--cue-extinction-rate` | `0.2` | Extinction rate per sign without a shower. |

The events are described in [6.10](#610-meteor-showers), the learning in [7.5](#75-conditioned-fear-of-the-sky-sign).

### 4.4 Running one episode without the viewer

`uv run simulate` runs one episode, prints the final state of every rover and writes `episode.json`:

```bash
# The sign is learnt in 3 showers and forgotten in 3 false alarms; episode.json then holds
# the events meteor_impact, cue_imprint, cue_extinction and shelter_sought
uv run simulate --navigation-mode emotional --rovers 1 --seed 42 --meteors --meteor-trigger scheduled --meteor-schedule "40,120,200" --false-alarm-schedule "280,320,360"
```

| Parameter | Default | Meaning |
|---|---|---|
| `--navigation-mode` | `scaffold` | As for the server. |
| `--mission-mode` | `exploration` | `exploration` or `goal_navigation`. |
| `--map`, `--cell-m`, `--gorges`, `--gorge-extent` | `mars`, map default, off, `full` | Terrain, as for the server. |
| `--seed` | `42` | Seed (part of the map). |
| `--rovers` | `3` | Number of rovers. |
| `--width`, `--height` | `50`, `50` | Map window in hex cells. |
| `--max-steps` | from the configuration (`500`) | Step limit. |
| `--config` | – | JSON file with a saved configuration ([4.6](#46-configuration)). |
| `--output` | `results/single_seed_<seed>` | Output directory. |
| meteor flags | off | See [4.3](#43-meteor-showers-and-conditioned-fear). |

### 4.5 Terrain preview

`uv run show_map` shows a map window without rovers: the terrain classes and the slopes in a Matplotlib window (with
gorges also the heights in metres and the outlines of floor, walls and ramps), and the same terrain in the 3D viewer,
which it opens in the browser (`http://127.0.0.1:8000/?map_only=1`). Port 8000 must be free. The preview ends when the
Matplotlib window is closed.

```bash
uv run show_map --map atacama --seed 21
uv run show_map --map procedural --gorges --gorge-extent partial --seed 7
```

Parameters: `--map` (default `mars`), `--seed` (default `0`), `--width` and `--height` (default `50`), `--gorges` and
`--gorge-extent` (as for the server).

### 4.6 Configuration

All parameters are in `config/config.py`, with comments: `SimulationConfig` and its parts `HomeostatConfig`,
`MeteorConfig` and `ConditionedFearConfig`. Most of them have no command-line flag. They can be saved to a JSON file and
used again with `--config` (`simulate`, `batch-run`):

```python
from config.config import MeteorConfig, SimulationConfig

SimulationConfig(fear_weight=50, meteor=MeteorConfig(enabled=True, warning_steps=5)).save("my_config.json")
```

Flags given on the command line override the file. The meteor and gorge flags change only what they name; the flags for
the seed, the map window, the number of rovers and the mode (in `batch-run` also the step limit) always apply, with
their defaults when they are left out.

## 5. Input Data

### 5.1 Real maps

| | Mars: Jezero crater | Earth: Atacama Desert |
|---|---|---|
| Source | `real_maps/jezoro_simplified.gpkg` (geological units, MTM 77.5°E, Mars 2000 sphere) | `real_maps/atakama_better.zip` → `atakama_better.gpkg` (terrain classification, UTM 19S) |
| Extent | 56 × 59 km | 52 × 29 km |
| Classes (area) | ventifacts 36%, boulders 31%, safe regolith 16%, loose sand 9%, steep slope 7% | safe regolith 48%, loose sand 42%, ventifacts 8%, boulders 2%, steep slope 0.3% |
| Hex cell | 50 m (the units are hundreds of metres to kilometres) | 20 m (the classification resolves tens of metres) |
| Window 50×50 | 2.2 × 2.6 km | 0.9 × 1.0 km |

Every polygon carries a `sim_terrain` class. The pipeline (`src/environment/gpkg.py`, `src/environment/real_maps.py`):

1. reads the GeoPackage with the standard library (`sqlite3` and a WKB parser, no GDAL);
2. burns the polygons into a 10 m raster (even-odd scanline fill, holes kept; small gaps between simplified polygons
   take the nearest class);
3. samples the class under the centre of every hex cell of a window, in Mesa's even-q hex layout.

### 5.2 Rebuilding the map rasters

```bash
uv run build-real-maps                  # both maps, 10 m
uv run build-real-maps --maps mars      # one of them
```

The command turns the GeoPackages into the class rasters `real_maps/mars.npz` and `real_maps/atacama.npz`
(`--resolution` sets another cell size than 10 m). The rasters are in the repository and are built automatically when
they are missing, so this is needed only after a change of the source maps.

### 5.3 Rover data

Wang et al. (2015, `sensors-15-09681.pdf`) measured a skid-steered Pioneer P3-AT on a tiled lab floor. The model uses
their Table 1:

| Quantity | Value |
|---|---|
| Mass | 31 kg |
| Track | 0.40 m |
| Tyre radius, wheel width | 0.11 m, 0.05 m |
| Shear deformation modulus K | 0.00054 m |
| Rolling resistance f_r | 0.0371 |
| Friction μ (left, right wheels) | 0.4437, 0.3093 |

### 5.4 Field data of Mars rovers

Wang et al. measured firm ground only. Sand and dust come from field data:

- **Slip on sand:** rovers in cohesionless sand slip moderately on 10° and embed on 17° (analog rover tests reported by
  Rothrock et al. 2016); Curiosity's operational slip model reaches 100% slip at 18°; Curiosity slipped up to 77% in the
  Hidden Valley megaripples at about 4° and sank up to 30% of the wheel diameter (Arvidson et al. 2017).
- **Dust and solar power:** Opportunity's arrays gave about 700 Wh per sol in clear air and 148 Wh in the July 2007
  storm.
- **Sharp rocks:** Curiosity's wheels were torn by wind-sculpted rocks, and the damage was reduced by avoiding them
  (Arvidson et al. 2017; Toupet et al. 2020). No damage rate per distance was found in open sources.

## 6. Environment Model

The terrain effects come from three kinds of sources, marked below: **[P]** the paper on the rover's drive (Wang et al.
2015), **[F]** field data of Mars rovers, and **[M]** model choices without a measured source.

### 6.1 Hex grid and terrain classes

The world is a hex grid (Mesa `HexMultiGrid`, not a torus). Each cell has one terrain class and a slope. The terrain
acts once, when the rover enters the cell.

| Terrain class | Danger | Seen by |
|---|---|---|
| Safe regolith (`SafeRegolith`) | none; the rover can charge here | cameras |
| Boulders (`Boulders`) | cannot be entered | LIDAR, cameras |
| Loose sand (`LooseSand`) | wheel slip, energy, getting stuck | cameras |
| Ventifacts (`Ventifacts`) | sharp rocks damage the wheels | cameras |
| Steep slope (`SteepSlope`) | overturn | cameras |
| Deep shadow (`DeepShadow`) | no light, cold: the battery drains, later the hull suffers | cameras |
| Dust storm (`DustStorm`) | shorter camera range, less solar power | cameras |

The rover cannot pass between two boulders: a move between two neighbouring cells is blocked when both cells beside
their shared edge are boulders, because the gap is narrower than the rover.

### 6.2 Choice of the map window

**The seed picks the window.** The same seed always gives the same window, and the report of `analyze` stores the map
coordinates of every window. Window origins are drawn at random until a window is a usable test terrain (`WindowRules`):

- boulders ≤ 25%, safe regolith ≥ 3% (to start and charge);
- hazardous ground (sand, ventifacts, slope) between 5% and 60%, steep slope ≤ 15%;
- at least three kinds of hazardous ground with ≥ 1% each;
- at least 60% of the cells in one connected drivable area. Rovers start only in this area, never in a pocket closed off
  by boulders.

On Jezero these rules reject the boulder fields (Nili Planum), whole etched units and the 1–1.5 km wide crater rim (all
of it mapped as steep slope), which would force every route through the hazard. `real_map_origin_m` in the configuration
fixes a window instead.

### 6.3 Landforms smaller than the mapped units

The maps classify units of hundreds of metres (Jezero) or tens of metres (Atacama). Inside a unit mapped as "safe
regolith" a real rover still meets small craters, dunes, rock outcrops, gullies and boulder fields, so these are added
(`ReliefParams` in `src/environment/real_maps.py`). They are fixed to map coordinates (the same place always has the
same crater), change only drivable ground (the mapped boulders stay), and their sizes are model choices of typical
dimensions:

| Landform | Map | Terrain | Model |
|---|---|---|---|
| Small impact craters | Mars | steep wall (30–42°), sandy floor, blocky ejecta | Diameter 120–500 m, N(>D) ∝ D⁻² (the usual crater size–frequency slope), 1.2 per km²; 60% fresh (wall, floor, 20% of the ejecta ring boulders), 40% degraded (sand-filled floor only). |
| Wind drifts | Mars | loose sand | Ripple fields and transverse aeolian ridges on the plains: a smooth field (450 m) fixed to the map, on safe regolith. |
| Dune slip faces | both | steep slope at 30–34° (angle of repose of dry sand) | The downwind edge of a sand body at least 120 m long; one prevailing wind per map. |
| Rock outcrops | Atacama | ventifacts with a boulder core | Wind-eroded outcrops and yardangs, 50–200 m across: a smooth field (180 m) on safe regolith; the core (field > 0.73) is boulders. |
| Boulder fields | both | boulders (not traversable) | Rock falls, weathered bedrock and old ejecta: a smooth field (300 m, cells where the field > 0.68) on firm ground (regolith, ventifacts); 20% of the cells in a field are blocks, plus 0.8% single blocks scattered over firm ground. |
| Ravines (quebradas) | Atacama | steep walls, sandy bed | Dry gullies 0.8–2 km long, meandering, in 60% of 1.5 km tiles; the walls are broken by a 60 m ramp every 250 m. Seed 21 shows a large one. |

`--no-relief` (`analyze`) or `real_map_relief=False` uses the map classes alone; the rule of three kinds of hazard is
then off.

### 6.4 Slopes, shadow and dust

What a geological map does not contain is added on top:

- **Slopes:** steep-slope cells 30–42° (dune slip faces 30–34°), safe regolith and sand 2–10°, ventifacts 3–11°, +4°
  next to a steep slope (foothill), so all gentle ground stays below the traction limit even for the lowest measured
  friction (15.7°). Slopes depend only on the place on the map.
- **Deep shadow:** cast 2 cells by steep slopes (1 cell by the low dune slip faces) away from the sun, whose direction
  the seed picks.
- **Dust storms:** weather, a smooth random field picked by the seed, about 9% of a window on average (0–25%). A storm
  stays in place for the whole episode.

Mean composition of the accepted windows (seeds 0–299, `uv run validate`):

| Map | Safe | Sand | Ventifacts | Steep slope | Boulders | Shadow | Dust | Kinds of hazard ≥ 1% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Mars (Jezero) | 59% | 13% | 20% | 4.0% | 4.4% | 2.4% | 9.3% | 4.8 |
| Atacama | 55% | 31% | 6.1% | 2.8% | 5.2% | 2.8% | 9.3% | 4.8 |

(Kinds of hazard: sand, ventifacts, steep slope, shadow, dust.)

Both maps offer every danger of the model, but they stay different test terrains: Jezero is dominated by sharp
ventifacts with scattered craters, the Atacama by loose sand with dunes, outcrops and ravines (its large ventifact
fields lie in windows with more than 60% hazardous ground and are rejected).

### 6.5 Traction and energy

`src/environment/traction.py` **[P]**:

- **Slip** from the shear law of [2.7](#27-traction-of-a-skid-steered-rover), averaged over the contact patch: the slip
  ratio is the one at which the wheels deliver the force needed against rolling resistance and gravity. Above the grip
  the wheels spin (slip 1).
- **Energy** of a cell = the flat-ground drain × (force needed / rolling resistance), capped by the grip. Braking
  downhill costs current too (non-regenerative motors), never less than 25% of the flat drain.
- **Traction limit:** 19.7° for the mean friction, 15.7–23.9° over the measured values. The manufacturer gives a maximum
  grade of 40% = 21.8° for the AT, inside this range although not used to fit it. The safe slope of the homeostat,
  `alpha_safe` = 20°, is this limit.
- **Overturn on a crater wall:** the rover slides sideways down the wall and rolls when the side force exceeds its
  lateral grip, tan α·|sin ψ| > μ **[P + M]**: the paper gives the grip, not the tip-over geometry.
- **Turning:** skid steering scrubs the treads; turning in place the ICR coefficient is χ = 1.4728 (Eq. 45; measured
  1.4662, Table 3). A turn costs μ·χ·(B/2)·angle of friction work (B is the track), i.e. 16% (20 m cells) or 6% (50 m
  cells) of a flat cell per 60°.
- **[M]** The heading ψ relative to the fall line is random (the maps have no elevation model), μ is drawn between the
  two measured values per entry, the contact patch length is taken as the wheel width, and the lab-floor coefficients
  are used for all firm ground.

### 6.6 Loose sand

In the model **[F]** slip and the chance to get stuck rise as (slope/17°)⁴, from the flat-sand values (Beta(3, 5) slip,
mean 0.375; 12% stuck) to full slip and certain embedding at 17°: 0.45 slip and 23% stuck on 10°, 0.66 and 53% on 14°.
Curiosity's 77% at 4° is not reproduced (megaripples are not resolved by the maps).

**[M]** A stuck rover always digs out: after 3 steps each further step succeeds with 35% × wheel condition, at the
latest after 12 steps. So it lives to learn the fear of sand; Spirit did not.

### 6.7 Dust storms and solar power

- **Solar power [F]:** charging within 2 cells of a dust storm runs at 148/700 = **21%** of the normal rate (1.05%
  instead of 5% per step; 48 instead of 10 steps from 40 to 90%). A rover therefore does not charge in this shade while
  its battery still takes it to safe ground in the sun ([7.7](#77-overturn-charging-and-turning)).
- **Visibility [M]:** the camera range in dust is `Binomial(3, p)` with `p = 0.85 − 0.15·exposure`; LIDAR is not
  affected.

### 6.8 Ventifacts and deep shadow

The field data of [5.4](#54-field-data-of-mars-rovers) support the mechanism (wheel damage, avoidance pays) but give no
rate, so the damage by ventifacts is a model choice **[M]**. The same holds for the cold of deep shadow.

### 6.9 Effects of one entry

Mean effect over the slopes of the real-map cells (Monte Carlo of `apply_effect`, 20,000 draws, `uv run validate`):

| Terrain | Battery [%] | Wheels [%] | Hull [%] | Speed lost | Other |
|---|---|---|---|---|---|
| Safe regolith (2–14°) | 0.75 | 0 | 0 | 1% | Solar charging (5% per step, 1.05% near a dust storm). |
| Loose sand (2–14°) | 3.95 | 0.5 | 0 | 55% | Stuck 21%: 3–12 steps, −2.5 battery and −1 wheels per step. |
| Ventifacts (3–15°) | 1.33 | 6.0 (exponential) | 1.0 | 16% | Seen by the cameras only (LIDAR sees only boulders). |
| Steep slope (30–42°) | 2.0 | 16.8 | 25.9 | 100% | Overturn 65%: −40 hull, −25 wheels; 3 steps to get up with probability 70%, else the mission ends; no overturn: −2 wheels. |
| Deep shadow (2–14°) | 5.6 | 0 | 0.4 | 1% | +0.75 battery per further step in the shadow; −1.5 hull per step from the 3rd. |
| Dust storm (2–14°) | 1.65 | 0.8 | 0.6 | 1% | Camera range reduced; charging nearby at 21%. |

A rover is lost when battery, hull or wheels reach 0, also while digging out of sand.

### 6.10 Meteor showers

Meteor showers are the only thing in the simulation that changes with time (`src/environment/events.py`,
`MeteorConfig`). They are off by default.

- **Event:** `warning` (the sky sign, 3 steps) → `shower` (8 steps, on average 2 meteorites per step, so 16 per shower,
  in a zone of radius 8) → `cooldown` (30 steps). A *false alarm* is a warning without a shower.
- **Trigger:** random, scheduled or manual (viewer, API). The zone lies around a random cell, around a rover or around
  a given cell; a shower started from the viewer falls around the rover selected there.
- **Sign:** during the warning the sky turns from its usual dusty colour (RGB 200, 150, 120) to blue (RGB 140, 180,
  255).
- **Impact field** ([2.6](#26-impact-field-of-a-meteorite)): the damage to the hull depends on the distance between the
  rover and the impact. It goes through the homeostat like any terrain damage.

  | Distance of the impact | In the open | In a shelter |
  |---|---:|---:|
  | 0 (direct hit) | 100: the rover is destroyed | 20 |
  | 1 cell | 35 | 7 |
  | 2 cells | 8.75 | 1.75 |
  | 3 cells | 3.89 | 0.78 |
  | 4 cells or more | 0 | 0 |

- **Shelter:** safe regolith next to large boulders (`src/navigation/shelter.py`); a steep slope gives no cover.
  A rover in a shelter takes 20% of the damage (`shelter_protection = 0.8`).
- **What the rover learns:** a hit 1 cell away adds 4 × 35 = 140 to the stress, above `S_crit` = 55, so it raises an
  alarm and imprints the sign in one act. A hit 2 or 3 cells away (stress 35 or 15.6) and a shower that misses teach
  it gradually.
- **Random numbers:** the events and the sky readings have random streams of their own, so switching meteors on does not
  change the terrain or the start positions. With meteors off the simulation gives the same results as before they were
  added (`tests/test_regression_baseline.py`).

### 6.11 Generated terrain and gorge map

From the branch `robert`. `--map procedural` generates the terrain instead of cutting it from a real map
(`src/environment/generator.py`): fractal noise with craters, ridges, dune fields, rock clusters and dust storms around
a network of winding safe corridors that cross the map in both directions. About 44% of it is safe regolith. The seed
gives the same terrain every time.

`--gorges` adds a network of gorges (`gorges.py`, `gorge_heights.py`):

- **Layout:** a main gorge 5 cells wide with branches 3 cells wide. `--gorge-extent full` (default) runs it across the
  map, `partial` over 60% of it. It needs at least 16×16 cells.
- **Heights:** a floor, walls of 30–42° (steep slope) and a plateau; at 50 m per cell the gorge is about 73 m deep.
  Gradual ramps (at most 14°, safe regolith) connect the floor with the plateau about every 14 cells. On average the
  plateau covers 79% of a 50×50 map (`partial`: 84%), the walls 9% (7%), the floor 11% (8%) and the ramps 1%.
- **Layouts that cannot be finished:** when two ramps would end at different heights or a plateau has no room for a
  ramp, the generator draws another layout from the same seed, up to 20 times. About 4% of the seeds need a second or
  third layout.
- **Viewer:** the gorge is one continuous surface. The *Gorges* panel shows an overlay of floor, walls and ramps and a
  vertical exaggeration of 1–3×.

```bash
uv run server --map procedural --gorges --navigation-mode hybrid --rovers 1 --seed 7
uv run show_map --map procedural --gorges --gorge-extent partial --seed 7
```

The parameters of the generator (`procedural_*` in `SimulationConfig`) and the drawing of the gorges are described in
[docs/GORGE_3D_TERRAIN.md](docs/GORGE_3D_TERRAIN.md). Two limits: the slope of the generated terrain does not follow its
class, so safe regolith can be steep and an anxious rover often learns to fear it; and a shelter from meteors is rare on
the floor of a gorge ([TODO.md](TODO.md)).

## 7. Simulation and Agents

### 7.1 One simulation step

`MarsSimulation.step` (`src/model/model.py`) does the following:

1. The sky changes: the meteor event advances and its impacts of this step are drawn.
2. The rovers act one after another, in random order. Each rover
   - reads the sky;
   - gets back on its wheels, digs out of sand or charges, when it is in that state, or
   - observes the terrain, lets its strategy choose the next cell and drives there, and the terrain of the new cell acts
     on it;
   - takes the damage of the meteors;
   - updates the homeostat and, after an alarm, imprints fear.
3. The radio messages of the swarm are delivered.
4. A rover that has reached its goal gets the next one; its fear memory is kept.
5. The metrics are collected and the end of the episode is checked.

An episode ends after 500 steps (`max_steps`), when no rover is active any more, when every rover has reached all its
goals, or when 80% of the terrain has been discovered (exploration).

### 7.2 Sensors

- **LIDAR** sees boulders within 2 cells, in all directions.
- **Cameras** read the colour of the cells within 3 cells in a forward field of view of 120°, with noise (σ = 5 per RGB
  channel, `--rgb-noise` in `analyze`). The rover uses the mean of its readings of a cell. A dust storm shortens their
  range.
- **Sky:** one noisy reading per step. The usual sky is calibrated over 10 readings at the start.
- **Short-term memory** keeps the terrain and the sky of the last 5 steps.

### 7.3 Homeostat

The stress equation is in [2.2](#22-homeostat-and-alarms):

| Symbol | Meaning | Default |
|---|---|---|
| `ΔB` | Battery drop in this step [%] | – |
| `s` | Relative speed loss (actual vs. target speed) | – |
| `ΔC_hull`, `ΔC_wheel` | Hull / wheel damage taken in this step [%] | – |
| `α`, `α_safe` | Terrain slope and the safe slope [°] | `α_safe = 20` (traction limit of the P3-AT) |
| `w1`, `w2`, `w_hull`, `w_wheel`, `w5` | Weights | `5`, `15`, `4`, `4`, `3` |
| `β` | Smoothing of the total stress | `0.7` |
| `S_crit` | Alarm threshold for `S_inst` | `55` |

Three alarms imprint fear:

- **Acute:** `S_inst >= S_crit`.
- **Slip:** a speed loss of at least 0.8 for 3 steps in a row.
- **Accumulated stress** (chronic danger): every step without an acute alarm adds `max(0, S_loss − 15)` to the sum of
  the terrain the rover stands on, where `S_loss` is `S_inst` without the slope term. At 60 that terrain is imprinted
  and the sum starts again. So terrain that harms slowly (dust, sand, a deepening shadow) is learned too. The slope term
  is left out because it is a warning, not a loss: with it the rover learned to fear plain regolith on a gentle slope.

`S_total`, the smoothed stress, is what the viewer and the swarm stress map show.

**Thresholds.** They are set so that only a larger danger is recorded. One entry into sharp rocks (about 6% wheel wear)
gives `S_inst` ≈ 37 on average and an acute imprint in about 18% of entries. Before, with `w_wheel = 8` and `S_crit =
40`, it was ≈ 61 and 57%, i.e. fear after almost every first contact. Repeated entries are still learned through the
accumulated-stress alarm.

**No leak.** The accumulated sums never shrink, so every terrain that costs more than 15 per step is eventually feared,
however far apart the entries are. A leaky version exists (`chronic_retention < 1`) but is off: on maps 0–199 with
`chronic_retention = 0.9` the anxious rover survived exploration 4–5 points less often (it learned sand and shadow
later), and the goal test gained nothing significant. The "oversensitive" accumulation protects the rover.

**Original formula.** The formula of the project specification is available as `HomeostatConfig.specification()`:

```text
S_inst = w1·ΔB + w2·s + w3·(exp(k·(100 − C_hull)) − 1) + w4·(exp(k·(100 − C_wheel)) − 1)
       + w5·max(0, α − α_safe)
w1=5, w2=15, w3=3, w4=2.5, w5=2, k=0.05, α_safe=15°, β=0.7, S_crit=75 (applied to S_total)
```

It was replaced because its hull and wheel terms measure overall wear (`C` is the current condition) instead of the
terrain that hurts now: fear was imprinted on wrong cells (also safe regolith), and the most damaging terrain never
crossed the threshold.

### 7.4 Fear memory and retreat

**Imprint.** The intensity follows the size of the danger instead of always being 1 (*graded fear*):

```text
acute or slip alarm:     I = clamp(S_inst / 110, 0.5, 1)
accumulated stress:      I = 0.35
preceding terrain:       I_context = 0.5 · I · exp(−exposures / 3), skipped below 0.15
with time:               I_effective = I · exp(−0.005 · age)
route cost:              fear_cost = 30 · I_effective
```

Repeated imprints of the same terrain add up (to at most 1), so a fear grows with experience; a terrain can be imprinted
again once its fear is below 0.8. `graded_fear = False` restores the all-or-nothing imprint.

**Retreat.** On a cell with fear ≥ 0.5 the rover steps back to a neighbour it fears less than that:

- It flees only in a known direction: onto a cell it has driven on itself, preferably the one it just came from, never
  onto terrain it has only seen, which may hide a danger the camera does not show.
- A neighbour that is itself strongly feared is no refuge. Before this rule a rover that had overturned on a slope
  retreated into sand, got stuck, and "retreated" back onto the slope, which it now feared slightly less.
- When no neighbour qualifies (deep inside a shadow), it takes the cheapest way out back over cells it has driven on. If
  there is none, it does not flee and continues with normal planning.
- It does not retreat while it crosses feared terrain on purpose. A new fear, its own or received by radio, ends such a
  crossing, because it was decided with weaker fear.
- A weak chronic fear (0.35) does not trigger a retreat, so the rover may drive on into the area and get a stronger
  shock; that shock turns it back.
- An exploring rover never stops on feared terrain: when nothing is left to explore it first leaves for ground it does
  not fear.

### 7.5 Conditioned fear of the sky sign

An extension of the papers (`ConditionedFearConfig`), used by `emotional`, `swarm_emotional` and `hybrid` when meteors
are on.

**Recognising the sign.** A reading further from the usual sky than the *sky margin* (recognition tolerance + three
deviations of the camera noise, `fear_rgb_tolerance + 3σ√3`) is a changed sky. Only a changed sky is kept in short-term
memory; the usual sky is the habituated background and is never conditioned. A learnt sign is recognised with the same
margin, and its record follows the mean of its readings, so camera noise does not split one sign into several.

**Learning.** Each sign has one association V between 0 and 1. A rover learns at most once per sky event:

- *One-act:* a homeostat alarm caused by a meteor hit while the sign is in short-term memory imprints it,
  `V ← min(1, V + intensity)`. In practice this is a hit one cell away; a direct hit destroys the rover
  ([6.10](#610-meteor-showers)).
- *Gradual:* a shower in the rover's zone within 4 steps of the sign, `V ← V + 0.35·(1 − V)`.
- *Extinction:* the sign is gone and no meteors reached the rover, `V ← 0.8·V`.
- *Time:* V fades by 0.001 per step (half-life about 690 steps), slower than the terrain fears: a learned fear is
  long-lasting and weakens mainly by extinction.
- *Contingency:* a terrain accident under the sign imprints the terrain, not the sign, and a meteor hit imprints the
  sign, not the ground, which is usually the safe regolith of a shelter. The papers store the whole short-term memory;
  here that would be conditioning by coincidence.
- *Swarm:* a paired trial is sent by radio once. A peer learns it with a gain of 0.8 instead of extinguishing, but not
  on top of its own pairing for that event.

**Behaviour.** While the sign is seen the fear is V:

| Situation | Reaction |
|---|---|
| V ≥ 0.5 | Drives to the nearest known shelter within 6 moves and waits there. |
| 0.25 ≤ V < 0.5 | Slows down: waits every other step and does not enter unseen cells. |
| Meteors fall within reach | Shelters regardless of V (innate response, but without a warning) and stays alert until the shower ends. |
| No shelter known within 6 moves | Goes on with its mission: standing in the open protects from nothing, and driving on may uncover a shelter or leave the zone. |

The sign also adds 40·V to the stress, but this never raises an alarm, so the sign alone does not imprint terrain. The
way to a shelter never leads through ground the rover would retreat from. For comparison, `fuzzy` knows nothing of the
sign and shelters only while meteors fall, and `online` never reacts.

Why a shelter and not a retreat as in [2.1](#21-conditioned-anxiety): the papers reverse until the circumstances are no
longer similar, which works for a dangerous place. Meteors fall anywhere in a zone of radius 8, and in the 3 steps of
the warning a rover gets at most 3 cells away. Cover is what helps: a shelter takes 80% of the damage. Driving on
instead of waiting when no shelter is in reach was tested on maps 100–249 with 2 and 3 meteorites per step: 46.7% of the
rovers survived against 38.2% (paired, p < 0.0001); a search radius of 8 or 10 moves instead of 6 changed nothing.

### 7.6 Swarm

- **Radio:** an imprint is broadcast within 20 cells (`R_radio`); receivers store it with a gain of 0.8 and
  `source="radio"`. Destroyed and overturned rovers no longer listen.
- **Shared map:** swarm rovers share the terrain they have seen and the cells they have visited.
- **Split exploration** (`swarm_split_area`): rovers report their positions and each one explores the unseen cells that
  are closer to it than to any peer. Targets more than 12 cells from a peer (`swarm_cohesion_radius`) cost extra, and no
  rover moves farther than `R_radio − 2` from a peer, so the swarm stays together. When its own area is explored, a
  rover helps a peer, and then the swarm moves on together.
- **Lost contact:** a rover that loses contact drives back to where it last heard the others. When the swarm is
  stretched to the edge of radio range, the rover with the lowest id leads: it waits and the others drive towards it, so
  rovers never bounce back and forth there.

### 7.7 Overturn, charging and turning

- **Overturn:** with probability 70% (`overturn_recovery_probability`) the rover gets back on its wheels. It stands
  still for 3 steps (2% battery each, stress keeps rising, so it can imprint fear of the slope) and continues. Otherwise
  the overturn ends its mission. `overturn_recovery_probability = 1` restores the always-recovering model,
  `overturn_recovery_steps = 0` makes every overturn final.
- **Solar charging:** below 40% battery the rover needs safe regolith to charge on, 5% per step up to 90%
  (`src/navigation/energy.py`). Within 2 cells of a dust storm the panels give 21% of that, so the rover settles there
  only when it has to:
  - it knows safe ground in the sun and the battery covers the way there with `solar_reserve = 20` to spare: it drives
    there and charges fully;
  - that ground is too far: it charges in the dust shade only as much as the way takes, and leaves;
  - it knows no ground in the sun: it goes on with the mission while the battery covers the way back to the nearest safe
    ground in the shade with the reserve to spare, then charges there up to 40% and searches on.

  The battery for a way is its length times what a move has cost this rover so far. A shelter from meteors comes before
  charging. On 400 paired exploration runs of the anxious rover (seeds 0–199, both maps) the steps charged in the dust
  shade fell from 53 to 0.4 per run and the rover drove 7% farther. Survival at equal distance driven stayed about the
  same (Kaplan–Meier by moves), but in 500 steps the rover drives more, so more rovers are lost by the end (46.0% →
  55.5%), mostly to worn wheels late in the mission.
- **Turning:** every change of heading costs skid work ([6.5](#65-traction-and-energy)).

## 8. Navigation Strategies

### 8.1 Available strategies

All variants use the same control, sensors and planners. They differ in what they add to the cost of a cell, in when
they retreat and in how they react to the sky (`src/navigation/strategies.py`):

| `--navigation-mode` | Extra route cost | Retreat | Sky sign and meteors |
|---|---|---|---|
| `online` (plain) | none | never | no reaction |
| `emotional` (anxiety) | learned fear | fear ≥ 0.5 | learns the sign; shelters from falling meteors |
| `swarm_emotional` | learned fear, also received by radio | fear ≥ 0.5 | as above, and learns from peers |
| `fuzzy` | caution from expert rules | retreat rule ≥ 0.5 | ignores the sign; shelters from falling meteors |
| `hybrid` | caution from expert rules | retreat rule ≥ 0.5 | learns the sign as `emotional`; shelters from falling meteors |
| `scaffold` | – | – | non-scientific walker for tests of the pipeline |

`hybrid` is `fuzzy` with the sky response of `emotional`: without sky events it drives exactly like `fuzzy`, step for
step (`tests/test_conditioned_fear_behavior.py`). It has no fear of the terrain.

### 8.2 Route cost

The cost of driving onto a terrain is a distribution, not a number: `terrain_costs` is its mean and `terrain_cost_std`
its spread. The spread is the mean times the coefficient of variation of the battery drain of one entry (`uv run
validate`):

| | Safe | Sand | Ventifacts | Slope | Shadow | Dust |
|---|---|---|---|---|---|---|
| mean | 1.0 | 2.0 | 1.8 | 2.5 | 2.0 | 1.8 |
| std | 0.70 | 0.71 | 0.76 | 0.92 | 0.38 | 0.66 |

The planners do not draw random costs, which would only make the route jump between replans. They use a risk-sensitive
value:

```text
cost = (mean + λ·std) / (1 + λ·std_SafeRegolith)
λ    = risk_aversion (0.5, all variants)
     + stress_risk_aversion · min(1, S / S_crit)   (1.5, anxious variants only)
```

The divisor keeps safe regolith at exactly 1, the unit in which all other route constants are calibrated. The
distribution covers **energy only**. Damage, overturns and getting stuck are what the anxious rover has to learn, so
they are not given to any variant in advance. On the test maps this cost has no measurable effect on survival or route
completion: the energy spread is similar for all terrains, so the risk premium hardly changes routes.

### 8.3 Goal navigation

Every variant uses **LSS-LRTA\*** (Koenig & Sun 2009); [2.8](#28-route-search-without-a-map) gives the idea. `h` starts
as the hex distance to the goal. Before every step the rover

1. searches `lrta_lookahead = 100` cells around itself with A\* over the terrain it knows (unknown cells cost 1, known
   obstacles are never entered);
2. raises `h` of all searched cells to the cheapest cost of leaving them (Dijkstra from the search frontier);
3. takes the first move towards the frontier cell with the lowest `g + h`.

The cost of entering a cell is its terrain cost plus `fear_cost` (anxious rover) or the fuzzy caution (fuzzy rover), so
cells that stressed the rover are avoided while a way around exists. `lrta_lookahead = 1` is the classic LRTA\* of Korf
(1990): it also gets around a 17-cell wall of steep slope, but in about 700 steps instead of 30, beyond the 500-step
limit of a mission.

A goal mission has 3 goals (`goal_waypoints`). The goals lie on safe ground behind hazardous terrain that can be avoided
by a detour, where the map allows it.

### 8.4 Exploration

Every variant explores with the same rule (`src/navigation/exploration.py`):

- The rover drives to the **nearest cell it has not seen yet**, by the cheapest route through the terrain it knows. The
  explored area therefore grows outwards from the start.
- Unseen cells up to 4 cells (`explore_home_slack`) farther from the start than the nearest unseen one cost nothing
  extra; each cell beyond that costs 1 (`explore_home_weight`). So the rover works its way around the explored disc.
  With weight 0 it drifts away on open ground.
- The route cost is the terrain cost plus the variant's extra cost: nothing (plain), `fear_cost` (anxiety) or the fuzzy
  caution. Fear is a cost, not a ban: the rover prefers a detour.
- Exploration is optional, so a route may cross at most one fully feared cell (`explore_max_aversion = 1`), enough to
  leave a pocket surrounded by feared terrain. When all the remaining unseen terrain lies behind more than that, the
  rover stops exploring and stays where it is.
- **Look before step** (`look_before_step`, also in goal navigation): before driving onto a neighbour it has never seen,
  the rover turns in place to look at it (one step, no terrain effect).

### 8.5 Fuzzy rules

The fuzzy rover uses the same control as the plain one. It has no fear memory and learns nothing. Nine expert rules
(`src/navigation/fuzzy.py`) give every known cell a caution between 0 and 1:

| IF | THEN caution |
|---|---|
| risk is low AND slope is gentle | none (0) |
| risk is medium | moderate (0.35) |
| risk is high | extreme (1) |
| slope is steep | extreme (1) |
| risk is medium AND rover condition is poor | extreme (1) |
| risk is low AND rover condition is poor | slight (0.15) |
| risk is medium AND stress is alarming | high (0.8) |
| terrain is energy-costly AND battery is low | high (0.8) |
| terrain is energy-costly AND battery drains fast | extreme (1) |

The terms are piecewise linear memberships:

| Input | Term | Membership |
|---|---|---|
| A-priori damage risk of the terrain | low | 1 up to 0.05, 0 from 0.20 |
| | medium | triangle 0.10 – 0.25 – 0.40 |
| | high | 0 up to 0.30, 1 from 0.50 |
| Slope [°] | gentle | 1 up to 15, 0 from 25 |
| | steep | 0 up to 24, 1 from 32 |
| Energy cost of the terrain | costly | 0 up to 1.2, 1 from 2.0 |
| Battery used in the last step [%] | drains fast | 0 up to 3, 1 from 7 |
| Condition (the worse of hull and wheels) [%] | poor | 1 up to 30, 0 from 60 |
| Battery [%] | low | 1 up to 30, 0 from 55 |
| Stress | alarming | 0 up to 25, 1 from 50 |

The a-priori risk (`terrain_risk`) is the expert knowledge the rules start from: safe regolith 0, loose sand 0.15, dust
storm 0.15, deep shadow 0.2, ventifacts 0.35, steep slope 0.5, boulders 1.

The caution is used in two ways:

- **Direction:** `fuzzy_weight · caution` (`fuzzy_weight = 30`) is the extra route cost in LRTA\* and in exploration,
  like `fear_cost`.
- **Retreat:** the rover steps back (only onto cells it has driven on) when the cell it stands on is very risky, or
  risky while its stress is alarming (`fuzzy_retreat_level = 0.5`).

The rules know all terrain types in advance; the anxious rover knows nothing and has to pay for every lesson with an
accident. The comparison shows the price of learning from experience.

### 8.6 Known and unexpected hazards

The target model gives each mechanism the hazards it is good at:

| | Known hazards (terrain) | Unexpected hazards (meteor shower) |
|---|---|---|
| `fuzzy` | expert rules | none: the rules know nothing of the sign; shelters only from falling meteors |
| `emotional`, `swarm_emotional` | learned fear | learned fear |
| **`hybrid`** | **expert rules** | **learned fear** |

The results support this division. On the terrain the rules are far better than learning, because the first lesson about
a steep slope can end the mission (94–97% of fuzzy rovers survive exploration, 37–47% of anxious ones). Rules cannot
cover a hazard nobody thought of, which is the argument of Bielecki & Bielecki (2025) for conditioning; and a learned
fear can be unlearned when the sign stops predicting anything, while a fixed rule would keep reacting. In meteor
showers, with the same fuzzy rules for the terrain, the learnt reaction to the sign kept 7–9 percentage points more
rovers alive than the innate reaction alone, which is all the `fuzzy` rover has
([9.3](#93-meteor-showers-and-conditioned-fear), computed under the earlier rules).

Reactions, in this order: an event in the sky (meteors within reach or a learnt sign) → charging → retreat from
dangerous terrain → the mission. So far the sky holds the only unexpected hazard of the simulation; the dust storm with
lightning, the rock avalanche and the collapse of a ravine edge are demonstrations in the viewer
([9.6](#96-hazard-scenarios)). What is left is in [TODO.md](TODO.md).

### 8.7 Comparing strategies

Variants are compared on the same seeds, so they drive on the same maps. Four commands run the experiments; all accept
`--workers` for parallel processes.

#### `uv run analyze`: main experiment

Runs the plain algorithm, the anxiety mechanism and the fuzzy rules (1 rover each) and the swarm (3 rovers) in two
tests, terrain exploration and goal navigation, and writes tables, significance tests and figures.

```bash
uv run analyze -n 500 --workers 15 --map mars                                    # results/analysis
uv run analyze -n 500 --workers 15 --map atacama --output results/analysis_atacama
```

| Parameter | Default | Meaning |
|---|---|---|
| `-n`, `--runs` | `30` | Simulations per variant and test. |
| `--workers` | `1` | Parallel processes. |
| `--map`, `--cell-m`, `--gorges`, `--gorge-extent` | `mars`, map default, off, `full` | Terrain ([6.11](#611-generated-terrain-and-gorge-map)). |
| `--tests` | both | `exploration` and/or `goal_navigation`. |
| `--base-seed` | `0` | First seed; seeds `base … base+n−1` pick the parts of the map. |
| `--width`, `--height` | `50`, `50` | Map window in hex cells. |
| `--max-steps` | `500` | Step limit per simulation. |
| `--waypoints` | `3` | Route points in the goal test. |
| `--s-crit` | `55` | Stress threshold that triggers a fear imprint. |
| `--charging` / `--no-charging` | on | Solar charging on safe ground. |
| `--rgb-noise` | `5` | Camera noise (std per RGB channel); `0` = perfect recognition. |
| `--traction` / `--no-traction` | on | Terrain physics from the literature; `--no-traction` = simplified physics without the traction, sand-slope and dust-charging models. |
| `--relief` / `--no-relief` | on | Landforms smaller than the mapped units; `--no-relief` = map classes only. |
| `--map-seed` | base seed | Seed of the simulation drawn on the swarm stress map. |
| `--no-plots` | off | Skip the figures. |
| `--output` | `results/analysis` | Output directory. |

#### `uv run study`: publication study

Runs on **held-out maps** (seeds from 1000; the parameters were checked on seeds 0–99) with the default parameters. Its
parts:

- `swarm`: plain, anxiety and fuzzy rovers, and controls that separate the effect of more rovers, a shared map and
  shared fear;
- `ablation`: the full anxiety model against versions without each element;
- `sensitivity`: `S_crit`, fear weight, fear decay and the safe slope `alpha_safe`, one at a time;
- `noise`: survival as a function of camera noise;
- `conditioning` (only on request): meteor showers announced by the sky sign, with acquisition, response and extinction;
- `meteors` (only on request): survival against the number of meteorites (1–8 per shower step) for three reactions
  to the sky on the same fuzzy terrain rules: none, the innate response and conditioned fear, in two protocols (5
  showers and 5 false alarms; 10 showers).

```bash
uv run study --workers 15 --map mars                                     # results/study
uv run study --workers 15 --map atacama --output results/study_atacama
uv run study --parts conditioning -n 60 --workers 8 --output results/study_conditioning
uv run study --parts meteors -n 200 --workers 14 --output results/study_meteors
```

| Parameter | Default | Meaning |
|---|---|---|
| `-n`, `--runs` | `100` | Simulations per condition and test. |
| `--sens-runs` | `50` | Simulations per sensitivity point. |
| `--parts` | `swarm ablation sensitivity noise` | Parts to run; `conditioning` and `meteors` must be named. |
| `--map`, `--cell-m`, `--gorges`, `--gorge-extent` | `mars`, map default, off, `full` | Terrain. |
| `--base-seed` | `1000` | First held-out seed. |
| `--workers` | `4` | Parallel processes. |
| `--max-steps` | `500` | Step limit per simulation. |
| `--output` | `results/study` | Output directory. |
| `--report-only` | off | Rebuild tables, figures and the report from the saved `episodes.csv` (seeds and runs from the episodes, run time from `run.json`), without simulations. |

#### `uv run batch-run`: general Monte Carlo experiment

Compares any variants and mission modes, all with the same number of rovers, and writes figures and a Markdown report.

| Parameter | Default | Meaning |
|---|---|---|
| `--variants` | `online emotional swarm_emotional` | Navigation modes to compare. |
| `--mission-modes` | both | `exploration` and/or `goal_navigation`. |
| `--seed-count` | `30` | Seeds (parts of the map) per variant. |
| `--base-seed` | `0` | First seed. |
| `--rovers` | `3` | Rovers in every variant. |
| `--map`, `--cell-m`, `--gorges`, `--gorge-extent` | config default | Terrain. |
| `--workers` | `1` | Parallel processes. |
| `--width`, `--height`, `--max-steps` | `50`, `50`, `500` | Map window and step limit. |
| `--config` | – | JSON file with a saved configuration. |
| `--smoke` | off | Quick check of the pipeline with the non-scientific walker. |
| `--output` | `results/main` | Output directory. |

#### `uv run tune`: parameter check

Grid of `S_crit` × `fear_weight` × `alpha_safe` for the anxious rover on both maps, on the calibration seeds 0–99, never
on the held-out seeds of `study`. Parameters: `-n` (100), `--base-seed` (0), `--workers` (4), `--max-steps` (500),
`--output` (`results/tuning`).

## 9. Results and Viewer

The results of this chapter were computed on 15 December 2026 with the present code and use the real maps, the terrain
physics of chapter 6 and the default parameters of chapters 7 and 8. Survival and route completion are per rover,
brackets are 95% confidence intervals and p-values are paired (the same maps for every variant). A goal run ends when
every rover has reached all 3 route points. 9.1 and 9.2 run without meteor showers, 9.3 with them and under earlier
rules of the meteor model (see there). The full reports are written to `results/`, which is not in git; run the
commands of [8.7](#87-comparing-strategies) to get them.

**Parameter choice.** A grid search on seeds 0–99 (`S_crit` ∈ {30, 40, 50}, `fear_weight` ∈ {20, 30, 50}, `alpha_safe` ∈
{18, 20, 22}) found no combination better than the noise of 100 maps. `S_crit` was later raised from 40 to 55 and
`w_wheel` lowered from 8 to 4, so that only larger dangers are recorded as stress. These two changes were not tuned; the
sensitivity analysis in 9.2 shows what they cost.

### 9.1 Main experiment

`uv run analyze -n 500`, seeds 0–499: 4,000 simulations per map (500 windows × 4 variants × 2 tests).

Mars (Jezero crater):

| Variant | Rovers | Exploration: survival | Exploration: terrain discovered | Goal: route completed |
|---|---:|---|---|---|
| Plain algorithm | 1 | 3.6% [2–6] | 24.4% | 52.4% [48–57] |
| Anxiety mechanism | 1 | 42.4% [38–47] | 39.7% | 69.8% [66–74] |
| Fuzzy rules | 1 | **94.0%** [92–96] | 53.3% | **82.0%** [78–85] |
| Rover swarm | 3 | 65.7% [62–69] | **62.2%** | 77.5% [75–80] |

Atacama Desert:

| Variant | Rovers | Exploration: survival | Exploration: terrain discovered | Goal: route completed |
|---|---:|---|---|---|
| Plain algorithm | 1 | 2.4% [1–4] | 26.1% | 57.6% [53–62] |
| Anxiety mechanism | 1 | 47.4% [43–52] | 35.5% | 55.6% [51–60] |
| Fuzzy rules | 1 | **94.4%** [92–96] | 50.3% | **76.6%** [73–80] |
| Rover swarm | 3 | 72.2% [69–75] | **54.4%** | 61.4% [58–64] |

- **Anxiety against no anxiety:** the anxious rover survives exploration far more often than the plain one on both maps
  and discovers more terrain (all p < 0.001). In the goal test it completes more routes on Mars (p < 0.001) but not in
  the Atacama (57.6% vs 55.6%, p = 0.47).
- **Why rovers are lost:** of the 500 anxious rovers in exploration on Mars, 204 were destroyed (battery, hull or wheels
  at 0) and 128 lie overturned (a rover can be both); 180 times a rover recovered after an overturn. A steep slope
  overturns the rover on 65% of entries, so a rover often meets its first slope with a 30% chance of being lost before
  it can learn anything from it.
- **Why the Atacama goal test does not improve:** the anxious rover overturns more often than the plain one there (0.26
  vs 0.18 overturned rovers per run) and needs more steps for a completed route (236 vs 178). Its detours around feared
  sand and sharp rocks lead it along the narrow ravines, whose walls are steep slopes; on Mars, where steep ground lies
  mostly on crater rims, the same detours cost nothing. 18 anxious rovers were still alive but had not finished the
  route when the run ended (3 on Mars).
- **What the charging rule changed:** against the results of 20 November, the anxious rover discovers more terrain
  (Mars 37.4% → 39.7%, Atacama 34.2% → 35.5%) but survives exploration less often (48.6% → 42.4%, 57.2% → 47.4%); its
  route completion did not change (69.6% → 69.8%, 55.2% → 55.6%). Since then a rover does not charge next to a dust
  storm while its battery covers the way out ([7.7](#77-overturn-charging-and-turning)), so it spends less of the 500
  steps standing and drives more; at equal distance driven its survival is about the same. In the regression runs
  without meteors only the runs whose charging changed differ. The fuzzy rover (94.2% → 94.0%, 96.4% → 94.4%) and the
  swarm (68.1% → 65.7%, 75.0% → 72.2%) changed less.

### 9.2 Held-out study

`uv run study`, seeds 1000–1099, n = 100: 8,800 simulations per map. The parameters were never checked on these windows.

| Condition | Mars: expl. survival | Mars: discovered | Mars: route completed | Atacama: expl. survival | Atacama: discovered | Atacama: route completed |
|---|---|---|---|---|---|---|
| Plain ×1 | 2% | 24.1% | 38% | 4% | 27.9% | 57% |
| Anxiety ×1 | 37% | 38.5% | 61% | 44% | 37.2% | 45% |
| Fuzzy rules ×1 | **96%** | 53.1% | **75%** | **97%** | 52.2% | **72%** |
| Plain ×3 | 4% | 48.6% | 41% | 4% | 54.5% | 56% |
| Anxiety ×3 (no radio) | 36% | **63.6%** | 63% | 50% | **64.5%** | 46% |
| Swarm: shared map only | 49% | 61.6% | 67% | 57% | 55.7% | 52% |
| Swarm: map + fear | 63% | 61.4% | 71% | 66% | 53.7% | 52% |

What holds and what does not:

- **The anxiety mechanism keeps rovers alive much more often than no anxiety.** Exploration survival rises from 2% to
  37% on Mars and from 4% to 44% in the Atacama (p < 0.001), and the rover discovers more terrain (+14.5 and +9.3
  percentage points). With three rovers the gain is the same (4% → 36%, 4% → 50%).
- **But learned fear is clearly worse than expert rules.** The fuzzy rover survives 96–97% of explorations and
  completes the most routes on both maps (exploration p < 0.001 on both maps; goal test 75% vs 61% on Mars, p = 0.021
  after Holm, and 72% vs 45% in the Atacama, p < 0.001). The rules know in advance that steep slopes overturn the
  rover; the anxious rover has to learn it from an overturn, and 30% of overturns end the mission. In an earlier
  model, where every overturn ended with the rover back on its wheels, the anxious rover survived 99% and matched the
  rules: the result depends on whether the first lesson about a danger can be lethal.
- **Goal test:** on Mars the anxious rover completes more routes than the plain one (38% → 61%, p < 0.001; 52% → 70% on
  500 maps). In the Atacama it does not (57% vs 45%, p = 0.34 after Holm; 58% vs 56% on 500 maps).
- **Swarm:** sharing fear by radio raises exploration survival on Mars (shared map only 49% → map + fear 63%, p = 0.002
  after Holm), and there sharing the map alone helps as well (36% → 49%, p = 0.013). In the Atacama the radio step
  (57% → 66%) is not significant after Holm (p = 0.11), but the whole communication together beats three anxious
  rovers without radio (50% → 66%, p = 0.005). On Mars the whole communication also raises route completion (63% →
  71%, p = 0.013); in the Atacama no difference in route completion is significant. Sharing the map *lowers*
  discovered terrain in the Atacama (64.5% → 55.7%, p < 0.001; Mars 63.6% → 61.6%, not significant) because rovers keep
  within radio range.
- **Ablations:** the key elements are the damage-based homeostat (with the specification homeostat survival falls to 5%
  on Mars and 6% in the Atacama) and the instantaneous-stress trigger (9% / 8%); both p < 0.001. On Mars both also
  lower route completion (61% → 43%, p ≤ 0.011). No other element changes survival or route completion significantly
  after Holm correction.
- **Sensitivity (first 50 held-out maps):** in the Atacama a more sensitive homeostat survives more often (60% at
  `S_crit` 30 vs 46% at 55 and 34% at 75); on Mars there is no clear trend (32–50%). Fear that decays slowly helps on
  both maps (decay 0.005: 34% / 46%; 0.05 per step: 12% / 10%). A higher fear weight helps exploration (Mars 20% at 5 →
  38% at 100, Atacama 36% → 48%). `alpha_safe` (14–25°) has almost no effect: gentle ground has at most 15°, steep
  slopes at least 30°. Route completion changes little with any parameter. The choice of `S_crit` is a trade-off, not
  an optimum.
- **Camera noise:** the anxious rover keeps 33–37% (Mars) and 44–46% (Atacama) survival up to σ = 10, then falls to
  18% / 32% at σ = 15 and 8% / 9% at σ = 30; the swarm stays above the single rover at every σ.
- **Panic is rare:** on 500 maps, 2 anxious rovers in exploration and 2 in the goal test fear safe regolith on Mars (7
  and 12 in the Atacama).

For comparison, the papers report survival of 42% → 73% (2017) and 33% → 77% (2025) without and with anxiety.

### 9.3 Meteor showers and conditioned fear

**Earlier rules.** These runs were made under three rules that have changed since. Safe regolith next to a steep slope
also counted as a shelter (now only large boulders give cover), the fragments of a meteorite reached 2 cells (now 3,
[6.10](#610-meteor-showers)), and the `fuzzy` rover sheltered at every sky sign by a fixed rule (now its rules know
nothing of the sign, so it reacts like the innate response, [8.6](#86-known-and-unexpected-hazards)). On seeds
1000–1009 the new shelter rule leaves 89% of the shelter cells on Mars, 71% in the Atacama and 49% on procedural maps
with gorges. The numbers below, the fixed-rule rows included, are from the earlier rules until the studies are run
again.

#### Conditioning study

`uv run study --parts conditioning -n 60` on each map, seeds 1000–1059, run on 15 December 2026. Exploration with four
showers announced by the sign (steps 30, 80, 130, 180), five signs without a shower (230–430) and a last shower at 480,
each around a rover, with 2 meteorites per step and the impact field of [6.10](#610-meteor-showers). *Exposed steps*
are steps out of shelter with meteors within reach, per shower a rover faced while it was operational.

| Condition | Mars: survival | Mars: exposed, sign learnt | Mars: exposed, after extinction | Mars: shelter steps per false alarm | Atacama: survival | Atacama: exposed, sign learnt | Atacama: exposed, after extinction | Atacama: shelter steps per false alarm |
|---|---|---:|---:|---:|---|---:|---:|---:|
| Plain ×1 | 0% | 6.95 | – | 0 | 2% | 6.94 | 7.00 | 0 |
| Fuzzy rules ×1 | 93% | 0.99 | 0.88 | 2.43 | 82% | 1.94 | 2.03 | 2.36 |
| Anxiety ×1, innate response only | 15% | 2.18 | 1.78 | 0 | 27% | 2.97 | 3.08 | 0 |
| Anxiety ×1 + conditioning | 25% | 1.51 | 2.87 | 1.58 | 22% | 1.56 | 2.00 | 1.44 |
| Swarm ×3 + conditioning | 50% | 1.46 | 1.62 | 1.16 | 54% | 1.51 | 0.90 | 0.98 |

- **The sign is learnt and unlearnt:** among the conditioned rovers still operational, the mean association V rises to
  about 0.8 after four showers and falls to about 0.2 after five false alarms (0.83 → 0.21 on Mars, 0.79 → 0.24 in the
  Atacama). A destroyed rover keeps its last V, so it is left out of this mean.
- **A learnt sign protects:** with the sign learnt, the conditioned rover is out of shelter for 1.51 steps per shower
  instead of 2.18 on Mars (paired −0.57, p = 0.020 after Holm) and 1.56 instead of 2.97 in the Atacama (−1.40,
  p < 0.001). After extinction the advantage is gone (n.s.), as expected.
- **It costs less than a fixed rule:** per false alarm the conditioned rover spends 1.4–1.6 steps in shelter, the fuzzy
  rover, which shelters at every sign, 2.4 (p < 0.001 on both maps). In return the fuzzy rover is less exposed on Mars
  (0.76 vs 1.54 steps per shower, p = 0.020); in the Atacama the difference is not significant.
- **Survival is low, mostly because of the terrain:** a meteorite can now destroy a rover, yet of the anxious rovers
  lost only 20–38% fell to meteorites, the others to the terrain, which they learn from accidents. The fuzzy rover is
  lost rarely, and then mostly to meteorites (3 of 4 on Mars, 9 of 11 in the Atacama). 60 maps are too few to compare
  the survival of the conditioned rover with the innate response; the study below does it on 200 maps, with the same
  terrain rules for every reaction.

#### Survival against the number of meteorites

`uv run study --parts meteors -n 200` on each map, seeds 1000–1199, run on 15 December 2026: 9,600 simulations per map.
One rover explores with 1, 2, 3, 4, 6 or 8 meteorites per shower step (8 to 64 per shower), each shower around it and
announced by the sign. Two protocols: the one above (5 showers and 5 false alarms) and 10 showers without false alarms.
All four conditions judge the terrain by the same fuzzy rules and differ only in the reaction to the sky: none, the
innate response (shelter while meteors fall within reach), conditioned fear (`hybrid`: also on the learnt sign) and the
fixed rule of `fuzzy` (shelter at every sign).

Survival at the default 2 meteorites per step, and averaged over all six densities (Mars / Atacama):

| Reaction to the sky | 5 showers + 5 false alarms, 2 per step | 10 showers, 2 per step | 5 + 5, mean of 1–8 | 10 showers, mean of 1–8 |
|---|---|---|---|---|
| None | 61.0% / 49.5% | 28.0% / 25.0% | 34.2% / 30.3% | 21.5% / 19.6% |
| Innate response only | 73.0% / 71.5% | 38.5% / 44.5% | 50.3% / 47.1% | 30.8% / 31.2% |
| Conditioned fear (`hybrid`) | 83.0% / 80.0% | 60.5% / 62.0% | 58.2% / 54.8% | 39.5% / 38.5% |
| Fixed rule (`fuzzy`) | **88.5%** / **84.5%** | **62.0%** / **62.5%** | **64.8%** / **62.7%** | **42.3%** / **41.2%** |

- **Every reaction helps, and conditioned fear more than the innate one.** Averaged over the densities (Wilcoxon over
  the maps, Holm within each protocol), the innate response adds 9–17 percentage points to no reaction, and conditioned
  fear another 8 (5 + 5) and 7–9 (10 showers), all p < 0.001. Under falling meteors the conditioned rover is out of
  shelter for 1.7–2.1 steps per shower, against 2.2–2.5 with the innate response and 6.6–6.9 with none.
- **With showers only, conditioned fear matches the fixed rule** (+3 points for the rule, not significant on either
  map). After the false alarms the rule wins by 7–8 points (p < 0.001): the signs alone extinguish the fear before the
  last shower, and a rule does not unlearn.
- **The price of the rule:** at each false alarm the fixed rule spends 2.3–2.6 steps in shelter, the conditioned rover
  1.2–1.8.
- **Denser showers do not separate the reactions better:** at 6–8 meteorites per step every reaction loses most rovers
  (at most 44% survive). The largest gap between conditioned fear and the innate response is at 2 per step with 10
  showers (+22 points on Mars, +17.5 in the Atacama), so 2 stays the default (`MeteorConfig.intensity`).

### 9.4 Output files

`uv run analyze` writes to `results/analysis/`:

| File | Contents |
|---|---|
| `report.md` | Tables per test, details, significance tests, figures, column reference. |
| `summary.csv` | One row per variant and test (rates with 95% CI, means). |
| `simulations.csv` | One row per simulation, with the map and the coordinates of the window. |
| `significance.csv` | Paired tests against the plain algorithm. |
| `plots/survival.png` | Rover survival per test with 95% CI. |
| `plots/goal_completion.png` | Route completion in the goal test. |
| `plots/coverage.png` | Terrain discovered per simulation (exploration). |
| `plots/time_series_<test>.png` | Rovers still operational, mean stress and discovered terrain over time. |
| `plots/swarm_stress_map_<test>.png` | Swarm stress map: routes coloured by stress, the highest stress per cell, fear imprints and lost rovers. |

The other commands:

- `study`: `results/study/` with `report.md`, `episodes.csv`, `run.json` (number of simulations and run time), one
  table and one figure per part (`meteors.csv`, `meteor_tests.csv` and `plots/meteors.png` for the part `meteors`).
- `batch-run`: `results/main/` with `report.md`, `episodes.csv`, `steps.csv`, `agent_steps.csv`, `summary.csv`, the
  configuration (`config.json`), the versions and the commit (`environment.json`) and figures.
- `tune`: `results/tuning/` with `report.md`, `episodes.csv`, `per_map.csv` and `grid.csv`.
- `validate`: `results/validation/` with `report.md`, a table per check and figures.
- `simulate`: `results/single_seed_<seed>/episode.json` with the final snapshot, all events, the history of the sky and
  the conditioning trials of every rover.

Measures of the meteor showers, per rover and per episode: `meteor_hits`, `central_meteor_hits` (direct hits),
`lost_to_meteors`, `damage_during_shower`, `shelter_steps`, `false_alarm_shelter_steps`, `exposed_shower_steps`,
`paired_trials` and `unpaired_trials`; in `study` also per event a rover faced: `damage_per_shower`,
`shelter_per_false_alarm`, `exposed_per_shower` and the exposed steps of every shower. Every rover has a `loss_cause`
(`meteor`, `hull`, `wheels`, `battery` or `overturned`; none while it is operational), and `dust_shaded_charging_steps`
counts the steps it charged within 2 cells of a dust storm.

### 9.5 The viewer

The page served by `uv run server` needs WebGL and an internet connection (three.js is loaded from a CDN).

- **Camera:** drag to orbit, scroll to zoom, right-drag to pan; *View* shows the whole terrain. A click on a rover in
  the panel follows it.
- **Panel:** play, pause, single step, reset and speed; for every rover its status, battery, stress, wheels, hull and
  number of fears.
- **Tooltips:** the terrain of a cell; for a rover its state, sensors, own and received fears, the last action with its
  reason, and its association with the sky sign.
- **Rover statuses:** `active`, `charging`, `recovering`, `digging_out`, `overturned`, `destroyed`, `goal_reached`,
  `exploration_complete`, `no_path`, `blocked`.

- **Gorges** (only on a gorge map): an overlay of floor, walls and ramps and a vertical exaggeration of 1–3×.

Meteor showers are on in the viewer unless it was started with `--no-meteors`
([4.3](#43-meteor-showers-and-conditioned-fear)):

- The hazard panel starts a shower, or the sign alone, around the selected rover ([9.6](#96-hazard-scenarios)).
- The sky changes colour and flashes during the warning, and the bolides of the simulated impacts fall in the scene.
  Each impact shows its impact field on the ground for a moment: red for the cell hit, orange one cell away, yellow two
  cells away and pale yellow three cells away ([6.10](#610-meteor-showers)).
- **Shelters** (on by default) outlines every shelter cell in blue. A rover driving to a shelter gets a dashed line to
  the chosen cell, a rover waiting in it a filled blue hexagon, and a rover with no shelter in reach, which drives on,
  an orange one.
- A lost rover shows its cause in the panel: meteorite, hull, wheels, battery or overturned.

### 9.6 Hazard scenarios

The panel **HAZARDS · CONDITIONED FEAR** at the bottom left (`server/js/hazards/`) has two parts.

**In the simulation.** *Meteor shower* starts a warning followed by a shower around the rover selected in the simulation
panel, *Sign only (false alarm)* the warning alone. Both act on the Python simulation: the rover reacts by its mode,
without any scripting. While the event lasts the panel follows that rover:

| Row | Shows |
|---|---|
| Short-term memory | what the rover reads in the sky now: the usual sky, the sign, or meteors falling within reach |
| Fear memory | the association V with the sign, with a mark at the response threshold 0.5 |
| Response | what the rover does: none, slows down (fear 0.25–0.5), drives to a shelter, waits in it, drives on without a shelter |
| Hull | the hull and the meteor hits of this event |

A log under it lists the events: warning, shower, hits with their distance, the imprint of the sign (one act, paired
or by radio) and its extinction. The buttons are disabled while a sky event is under way, after the run has finished
and with `--no-meteors`.

**Demonstrations.** Three scripted accidents with a rover of its own, display only: they do not change the simulation.

| Demonstration | Signs before the accident | Accident |
|---|---|---|
| Dust storm with lightning | the sky darkens, dust thickens, the solar current falls | lightning strikes the mast |
| Ravine edge collapse | cracks on the rim, the ground tilts towards the gorge | the rim gives way under the wheels |
| Rock avalanche in the ravine | the ground trembles, dust trickles from the walls | boulders fall from the walls |

The rover follows the algorithm of [2.1](#21-conditioned-anxiety) (`ConditionedFear.js`): the first accident costs 30
hull; the stress (4 per hull point, 120) is above `S_crit` = 55, so the alarm stores the signs that were in short-term
memory. The next time the same signs appear, the rover recognises them and withdraws before the accident: it turns
back out of the storm, moves away from the rim or reverses out of the gorge. *No fear (control)* is the same rover
without learning: every accident hits it, and the fourth one destroys it. *Carve ravine* cuts a gorge into the terrain
next to the rover; the two ravine demonstrations carve it by themselves. *Stop* ends a demonstration, *Reset* also
fills the ravine and clears what was learnt.

The scenarios, and five more that are only described (stuck in sand, salt marsh, sliding down a slope, deep shadow,
wheel damage), are in [docs/scenariusze_lek_warunkowy.md](docs/scenariusze_lek_warunkowy.md) (Polish).

### 9.7 Server API

| Request | Meaning |
|---|---|
| `GET /api/terrain` | Terrain of the window: classes, elevation, slopes. |
| `GET /api/simulation/state` | Snapshot of the current step: rovers, metrics, events, sky. |
| `GET /api/simulation/config` | Configuration and available strategies. |
| `POST /api/simulation/step` | Runs one step and returns the snapshot. |
| `POST /api/simulation/reset` | Starts again; `{"seed": 7}` changes the map window. |
| `POST /api/simulation/meteor` | Starts a warning followed by a shower; `{"rover_id": 0}` centres it on that rover. |
| `POST /api/simulation/false-alarm` | Starts a warning without a shower; `{"rover_id": 0}` as above. |

The last two answer 409 while a sky event is under way, when the run has finished or with `--no-meteors`, and 400 for an
unknown rover. A snapshot gives for every rover also `loss_cause`, `sees_shower` (meteors within reach) and
`sky_response` (`none`, `innate`, `conditioned` or `rule`), and for the sky the `response_threshold`, the
`slowdown_threshold` and the impact field (`impact_radius`, `direct_hull_damage`, `splash_hull_damage`,
`shelter_protection`). With gorges, `GET /api/terrain` also gives the height in metres and the part of the gorge of
every cell.

## 10. Testing and Validation

### 10.1 Tests

```bash
uv sync --extra dev
uv run pytest -q                                          # 350 tests, about 2 minutes
uv run ruff check src config server root tests
node --test server/js/rover/__tests__/*.test.js server/js/terrain/__tests__/*.test.js server/js/core/__tests__/*.test.js server/js/hazards/__tests__/*.test.js server/js/simulation/__tests__/*.test.js
```

The JavaScript tests (Node 18 or newer) check the viewer: rover placement, the gorge mesh, the hex distance against the
grid of the simulation, the conditioned fear of the demonstrations and the readout of a meteor event.

The Python test files cover, among others:

- the mechanisms of the papers (`test_paper_mechanisms.py`), homeostat, fear memory and graded fear;
- the real maps, rasterizer, traction, sand and dust (`test_real_maps_and_traction.py`);
- navigation: loops, exploration, fuzzy rules, swarm, the gap between boulders;
- meteor events, the impact field, sky readings, conditioning, the `hybrid` rover and the studies of both
  (`test_meteor_events.py`, `test_sky_signal.py`, `test_conditioned_fear*.py`, `test_conditioning_*.py`,
  `test_study_conditioning.py`);
- charging away from dust storms (`test_solar_charging.py`);
- the generated terrain and the gorges (`test_procedural_gorges.py` and others);
- unchanged behaviour with meteors off (`test_regression_baseline.py`), the server API and the constants the viewer
  shares with the simulation (`test_viewer_modules.py`).

### 10.2 Validation

`uv run validate` checks the parts of the model the experiments rely on, without mission simulations, and writes
`results/validation/report.md`:

- **Maps:** polygons → raster → windows (rasterization error at most 0.14 percentage points per class), the same seed
  gives the same window.
- **Traction** against independent data: climbing limit 19.7° (15.7–23.9°) against 21.8° from the manufacturer; ICR
  coefficient 1.4728 against the measured 1.4662.
- **Terrain effects** per entry, with the present and the earlier physics.
- **Sand and dust** against the field data of [5.4](#54-field-data-of-mars-rovers).
- **Gorge maps:** 200 generated maps (both extents) can be driven across in both directions. On 50×50 maps this holds
  for all of them except the south–north crossing of seeds 25 and 60 (`full`), where nearly all drivable ground is still
  connected. The whole run takes about 2.5 minutes.

Parameters: `--windows` (300 per map), `--draws` (20000 per terrain), `--no-plots`, `--output` (`results/validation`).

## 11. Assumptions and Limitations

The papers motivate the mechanism; their percentages are not claimed to be reproduced exactly.

### 11.1 Assumed values

- **Traction** coefficients were measured on a tiled lab floor and are used for all firm ground. The heading on a slope
  is random, the contact patch length is assumed, and the overturn rule (lateral grip exceeded) is a model choice.
- **Sand on slopes and dust** are calibrated to a few field data points (open sources; several primary papers are
  paywalled). Ventifact damage and the cold of deep shadow have no measured calibration.
- **Overturns** end the mission with probability 30%, which is not measured. Because steep slopes overturn the rover on
  65% of entries, the first lesson about a slope can be lethal; the results depend strongly on this probability.
- **`S_crit` = 55 and `w_wheel` = 4** were set by hand to make the homeostat less sensitive, not tuned; the sensitivity
  analysis shows that a lower `S_crit` gives higher survival in the Atacama.
- **Landforms, shadows and dust storms** are added to the maps, not mapped; their sizes and frequencies are typical
  values, not measured at these sites. Slopes of the gentle classes are drawn per place.
- **Meteor showers** are illustrative: warning length, number of meteorites, the impact field (a direct hit destroys
  the rover, 35/d² up to 2 cells) and the shelter protection are model values ([2.6](#26-impact-field-of-a-meteorite)).
- **Charging reserve:** `solar_reserve = 20` is set by hand; 10 gave the same behaviour.

### 11.2 Simplifications

- A discrete hex grid, not a physics simulation like CoppeliaSim. A terrain effect is applied once per entered cell; a
  rover that stands still (turning to look, waiting, done exploring) pays nothing for the terrain.
- The terrain does not change during an episode: impacts leave no craters, a dust storm stays in place, and there are no
  lightning strikes, avalanches or collapses in the simulation (only demonstrations in the viewer).
- The terrain has 5 mapped classes, and all cells of one class share one colour, so a fear generalises to the whole
  class. In the Atacama, where loose sand covers 30% of a window, the anxious rover avoids all sand, and its detours
  lead it into steep ravine walls ([9.1](#91-main-experiment)).
- The window rules reject parts of the maps; the results hold for the accepted windows. Windows of different seeds may
  overlap.
- The fuzzy rules have complete expert knowledge of the terrain and of the sky sign, while the anxious rover starts with
  none, so the two are not on equal terms.

## 12. References

- Arvidson R. E. et al. (2017). *Mars Science Laboratory Curiosity Rover Megaripple Crossings up to Sol 710 in Gale
  Crater*. Journal of Field Robotics 34(3), 495–518.
- Arvidson R. E. et al. (2017). *Relating geologic units and mobility system kinematics contributing to Curiosity wheel
  damage at Gale Crater, Mars*. Journal of Terramechanics 73, 73–93.
- Bielecki A., Bielecka M., Bielecki P. (2017). *Conditioned Anxiety Mechanism as a Basis for a Procedure of Control
  Module of an Autonomous Robot*. ICAISC 2017, LNAI 10246, 390–398 (`ICAISC_2017.pdf`).
- Bielecki A., Bielecki R. (2025). *Functional properties of the autonomous robot equipped with the model of conditioned
  anxiety* (`2025_Space_Konf_cor3.docx`).
- Daubar I. J., McEwen A. S., Byrne S., Kennedy M. R., Ivanov B. (2013). *The current martian cratering rate*. Icarus
  225, 506–516.
- DeStefano A. M. (2021). *Meteoroid Ejecta of Lunar Secondaries Engineering Model*. Applied Space Environments
  Conference 2021 (NASA NTRS 20210023025).
- Koenig S., Sun X. (2009). *Comparing real-time and incremental heuristic search for real-time situated agents*.
  Autonomous Agents and Multi-Agent Systems 18(3), 313–341.
- Korf R. E. (1990). *Real-time heuristic search*. Artificial Intelligence 42(2–3), 189–211.
- NASA/JPL (20 July 2007). Mars Exploration Rover status (Opportunity solar energy 700 → 148 Wh per sol in the 2007 dust
  storm).
- Pioneer 2/3 user manual, Appendix "Specifications": traversable slope max 40% grade (AT), 25% (DX).
- Rescorla R. A., Wagner A. R. (1972). *A theory of Pavlovian conditioning: variations in the effectiveness of
  reinforcement and nonreinforcement*. In: Classical Conditioning II: Current Research and Theory, 64–99.
- Rothrock B. et al. (2016). *SPOC: Deep Learning-based Terrain Classification for Mars Rover Missions*. AIAA SPACE 2016
  (slip vs slope of analog rovers on bedrock, cohesive soil and sand).
- Toupet O. et al. (2020). *Terrain-adaptive wheel speed control on the Curiosity Mars rover: Algorithm and flight
  results*. Journal of Field Robotics 37(5).
- Wang T., Wu Y., Liang J., Han C., Chen J., Zhao Q. (2015). *Analysis and Experimental Kinematics of a Skid-Steering
  Wheeled Robot Based on a Laser Scanner Sensor*. Sensors 15, 9681–9702, doi:10.3390/s150509681
  (`sensors-15-09681.pdf`).
