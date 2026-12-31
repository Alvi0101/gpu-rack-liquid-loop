# How slowly can the pump of a liquid cooled GPU rack run?

This project models the liquid cooling of a 24 kW GPU rack in Python. It finds the lowest pump
speed that keeps every GPU cool enough, first when the rack is healthy and then when one server
is partly blocked.

![The cooling loop: heat exchanger, pump, two manifolds and six servers in parallel](figures/rack.png)

*The rack studied here: 6 servers with 4 GPUs each, 1 kW per GPU. A pump pushes coolant through a
cold plate on every GPU, and a heat exchanger passes the heat to the building's water.*

## The problem

Running the pump at full speed is safe but wastes power. Slowing it down saves power, but the
coolant gets hotter, and a server with a partial blockage gets less of it than the others. In
this study the rack is safe when both of these hold:

- every GPU stays at or below 87 °C
- the coolant returning to the heat exchanger stays at or below 60 °C

## Main result

**What limits a healthy rack is not what limits a rack with a fault.** A healthy rack is limited
by the temperature of the returning coolant. When one server is partly blocked, its GPUs become
the limit, and the answer becomes sensitive to small errors in the cold plate model.

![Hottest GPU and return coolant temperature against pump speed for four cases](figures/pump_speed.png)

*Predicted temperatures. Each dot marks the lowest safe pump speed of one case, on the chart of
the limit that sets it.*

| Building water | Rack | Lowest safe speed | Set by | If the cold plates are 10% worse |
|---|---|---|---|---|
| 40 °C | healthy | 48% | return coolant | 48% |
| 40 °C | one server blocked | 51% | GPU | 60% |
| 45 °C | healthy | 70% | return coolant | 70% |
| 45 °C | one server blocked | 83% | GPU | no safe speed |

"Blocked" means that the flow resistance inside one server is 10 times higher. That server still
gets about half of its normal flow, because pressure drop rises roughly with the square of the
flow and because the losses at its manifold ports do not change.

With 40 °C water, the healthy rack needs 9 W of hydraulic pumping power at 48% speed, against
81 W at full speed. The electric power of a real pump is higher.

## Can the model be trusted?

Two parts of the model are checked against published tests.

![Model against published tests of a cold plate and a rack manifold](figures/validation.png)

*Left: cold plate test of Pinkus et al. [1]. Right: rack manifold test of Shahi et al. [2].*

- **Cold plate.** The predicted thermal resistance is 4 to 10% below the test at five flows, with
  nothing adjusted to fit it. The error is always on the low side and is largest at the lowest
  flow, which is why the table above includes a 10% worse plate.
- **Manifold.** A curve fitted to the two end points predicts the three points in between within
  about 2%.
- **Heat balance.** At every pump speed, the heat transfer found from the log-mean temperature
  difference agrees with the 24 kW of the GPUs within 0.1%.

**The full loop is not checked against any test.** It is a model of a rack like this, not of a
real product.

## What the result depends on

The table shows the lowest safe pump speed when one uncertain input changes.

| Change | 40 °C, healthy | 40 °C, blocked | 45 °C, healthy | 45 °C, blocked |
|---|---|---|---|---|
| None | 48% | 51% | 70% | 83% |
| Cold plates 10% worse | 48% | 60% | 70% | none |
| Package resistance 0.010 instead of 0.020 K/W | 48% | 50% | 70% | 73% |
| Package resistance 0.030 instead of 0.020 K/W | none | none | none | none |
| 50% of the manifold loss at the ports instead of 70% | 48% | 55% | 70% | 90% |
| 90% of the manifold loss at the ports instead of 70% | 48% | 50% | 70% | 78% |

**The resistance inside the GPU package matters most.** Each 0.010 K/W moves every GPU by 10 °C.
At 0.030 K/W no pump speed is safe, even for a healthy rack, so this value has to be known before
the model is used for a real rack.

**Some answers lie outside the tested flows.** The cold plate was tested from 0.97 to 3.89 L/min.
At 51% pump speed the plates of the blocked server get only 0.54 L/min each, so that answer is
probably too optimistic. The plates are also slightly below the tested range in the healthy case
with 40 °C water (0.93 L/min) and in the blocked case with 45 °C water (0.91 L/min).

## What is published and what is assumed

| Published | Assumed |
|---|---|
| Size and test data of the cold plate [1] | Properties of the coolant, water with 25% propylene glycol (PG25), near 45 °C |
| Pressure drop of the manifold [2] | How the manifold loss is split, and the losses inside a server |
| One operating point of the heat exchanger [3] | That its coolant is PG25, and how it performs at other flows |
| GPU limit of 87 °C for the H100 PCIe [4] | That the same limit fits a 1 kW GPU |
| | Pump curve, package resistance and the 60 °C return limit |

The cold plate values and the three middle points of the manifold test were read from charts in
the papers, to about ±0.2 K/kW and ±0.1 psi.

## How the model works

1. **Cold plate.** Laminar channel flow with an entrance correction, fin efficiency, and four
   thermal resistances in series.
2. **Six servers in parallel.** The flows adjust until every branch has the same pressure drop.
3. **Loop.** The pump curve and the rack's pressure drop set the flow. The
   effectiveness-NTU method gives the coolant temperatures, and each server's own flow gives the
   temperature of its GPUs.
4. **Search.** A root finder locates the speed at which each limit is reached. The higher of the
   two is the lowest safe speed.

The model covers pump speeds from 36% to 100% and steady operation only.

## What is in this repository

| Path | Contents |
|---|---|
| `loop.py` | The model. Prints the results on this page |
| `test_loop.py` | Checks against the published tests and for extreme cases |
| `scripts/make_plots.py` | Rebuilds the images. Uses LaTeX for the text if it is installed |
| `figures/` | The images on this page |

```bash
pip install -r requirements.txt
python loop.py
python test_loop.py
python scripts/make_plots.py
```

## References

1. I. Pinkus et al., "Ultra-low thermal resistance and pressure drop copper and copper-tungsten
   diamond-shaped pin fin cold plates for liquid cooling of electronics," *International Journal
   of Heat and Mass Transfer*, 256, 128080, 2026.
   [Open copy](https://www.osti.gov/pages/servlets/purl/3375134). Design 4, the straight fin plate.
2. P. Shahi et al., "Experimental and CFD analysis of a rack manifold for high power density
   liquid-cooled rack," *Proceedings of ASME InterPACK 2023*, IPACK2023-114351.
   [Open copy](https://par.nsf.gov/servlets/purl/10537453).
3. C. Turner, CoolIT Systems, "Direct contact liquid cooling on a Project Olympus server," Open
   Compute Project.
   [Slides](https://www.opencompute.org/wp-content/uploads/2026/07/a9657be0589027f6463375904b737de229429b22.pdf).
   Operating point of the CHx80.
4. NVIDIA, product brief for the H100 PCIe, PB-11133-001. GPU temperature limit.

## About

I am Alvi Ahmmed, a Ph.D. candidate in Mechanical Engineering at The University of Texas at
Arlington, where I work on cooling electronics by boiling.

© 2026 Alvi Ahmmed. Please contact me before reusing this work.
