"""1D thermal and flow model of a liquid cooled GPU rack.

Finds the lowest pump speed that keeps every GPU and the return coolant within
their limits, for a healthy rack and for a rack with one partly blocked server.

Run: python loop.py
"""

import math

import numpy as np
from scipy.optimize import brentq

# ---------------------------------------------------------------- published
# Cold plate: straight fin copper plate of Pinkus et al. (2026), sizes in m
L = W = 0.075
tb, t, b, H = 0.002, 0.0005, 0.0005, 0.004
N = 75
kc = 380.0        # copper, W/m.K
R_int = 0.0012    # interface layer in the test, K/W

# (flow in L/min, thermal resistance in K/kW), read from their Figure 12
PLATE_TEST = [(0.97, 16.7), (1.51, 13.1), (1.99, 11.75), (2.95, 10.3), (3.89, 9.55)]

# Rack manifold test of Shahi et al. (2023): (flow in L/min, pressure drop in psi)
MANIFOLD_TEST = [(16.4, 1.8), (23.0, 3.0), (31.9, 5.0), (39.4, 7.1), (50.4, 10.5)]
PSI_TO_KPA = 6.895

# Heat exchanger: one operating point published by CoolIT for its CHx80
HX_HEAT = 25000                    # W
HX_COOLANT, HX_WATER = 42, 65      # L/min
HX_WATER_IN, HX_APPROACH = 45, 5   # °C

GPU_LIMIT = 87                     # °C, NVIDIA's limit for the H100 PCIe

# ------------------------------------------------------------------ assumed
R_PACKAGE = 0.020                  # inside the GPU package, K/W
PORT_SHARE = 0.7                   # part of the manifold loss at the ports
SERVER_LOSS = 0.278                # tubes inside a server, kPa per (L/min)^2
PUMP_HEAD, PUMP_FLOW = 160, 80     # pump at full speed: kPa at no flow, L/min at no pressure
UA_EXPONENT = 0.7                  # how the heat exchanger weakens at low flow
RETURN_LIMIT = 60                  # °C

# --------------------------------------------------------------------- rack
SERVERS, GPUS, GPU_POWER = 6, 4, 1000   # power in W
HEAT = SERVERS * GPUS * GPU_POWER

# Fluid properties: water near 30 °C, PG25 (25% propylene glycol) near 45 °C
WATER = dict(rho=996, cp=4180, k=0.615, mu=0.00080)
PG25 = dict(rho=1010, cp=3930, k=0.48, mu=0.0012)

CLEAN = [1] * SERVERS
BLOCKED = [10] + [1] * (SERVERS - 1)    # server 1 has 10 times the flow resistance


# ------------------------------------------------------- step 1: cold plate
def plate(flow, fluid, K):
    """flow in L/min -> (R in K/kW, pressure drop in kPa)"""
    rho, cp, k, mu = fluid["rho"], fluid["cp"], fluid["k"], fluid["mu"]

    V = flow / 60000                      # m^3/s
    u = V / (N * b * H)
    D = 2 * b * H / (b + H)
    a = b / H

    Re = rho * u * D / mu
    Pr = mu * cp / k
    X = (L / D) / (Re * Pr)

    # laminar channel flow (Shah and London) plus Stephan's entrance term
    Nu0 = 8.235 * (1 - 2.0421*a + 3.0853*a**2 - 2.4765*a**3
                   + 1.0578*a**4 - 0.1861*a**5)
    Nu = Nu0 + 0.024 * X**-1.14 / (1 + 0.0358 * X**-0.64 * Pr**0.17)
    h = Nu * k / D

    m = math.sqrt(2 * h / (kc * t))
    eta = math.tanh(m * H) / (m * H)
    h_eff = h * (b + 2 * H * eta) / (b + t)

    # resistance at the center of the plate, where the coolant has half the heat
    A = L * W
    R = 1/(2*rho*V*cp) + 1/(h_eff*A) + tb/(kc*A) + R_int

    f = (96 / Re) * (1 - 1.3553*a + 1.9467*a**2 - 1.7012*a**3
                     + 0.9564*a**4 - 0.2537*a**5)
    dP = (f * L / D + K) * 0.5 * rho * u**2

    return R * 1000, dP / 1000


def find_K(flow=3.89, dP_measured=3.5, fluid=WATER):
    """Inlet and outlet loss of the plate, from its one published pressure drop."""
    u = flow / 60000 / (N * b * H)
    q = 0.5 * fluid["rho"] * u**2                     # Pa
    _, dP_channel = plate(flow, fluid, K=0)           # kPa
    return (dP_measured - dP_channel) * 1000 / q


K = find_K()

# ------------------------------------------- step 2: manifold and flow split
# dP/Q = c1 + c2*Q, fitted to the two end points only
(Q1, P1), (Q2, P2) = MANIFOLD_TEST[0], MANIFOLD_TEST[-1]
c2 = (P2/Q2 - P1/Q1) / (Q2 - Q1)
c1 = P1/Q1 - c2*Q1


def manifold(Q):
    """Q in L/min -> pressure drop in kPa"""
    return (c1*Q + c2*Q**2) * PSI_TO_KPA


def branch(Qi, xi, port_share=PORT_SHARE):
    """Pressure drop of one server branch, kPa. Qi in L/min, xi = blockage factor."""
    _, dP_plate = plate(Qi / GPUS, PG25, K)
    return port_share * manifold(SERVERS * Qi) + xi * (SERVER_LOSS * Qi**2 + dP_plate)


def solve_rack(Q, xi, port_share=PORT_SHARE):
    """Q = total flow in L/min, xi = list of blockage factors.

    Every branch sees the same pressure drop, and the flows add up to Q.
    """
    # flow through one branch at a given branch pressure
    def flow(dP, x):
        return brentq(lambda q: branch(q, x, port_share) - dP, 1e-6, Q)

    # The branch pressure lies between these two values. It can never be higher
    # than the pressure that pushes all of Q through the least blocked server.
    guesses = [branch(Q / SERVERS, x, port_share) for x in xi]
    lo = 0.99 * min(guesses)
    hi = min(1.01 * max(guesses), branch(Q, min(xi), port_share))

    # find the pressure at which the flows add up to Q
    dP_branch = brentq(lambda dP: sum(flow(dP, x) for x in xi) - Q, lo, hi)

    flows = np.array([flow(dP_branch, x) for x in xi])
    dP_rack = (1 - port_share) * manifold(Q) + dP_branch
    return flows, dP_branch, dP_rack


# --------------------------------------- step 3: heat exchanger, pump, loop
def capacity(Q, fluid):
    """Heat capacity rate in W/K. Q in L/min."""
    return fluid["rho"] * Q / 60000 * fluid["cp"]


def effectiveness(NTU, Cr):
    """Counterflow heat exchanger."""
    e = np.exp(-NTU * (1 - Cr))
    return (1 - e) / (1 - Cr * e)


def size_exchanger():
    """UA in W/K from the published operating point."""
    Cc, Cb = capacity(HX_COOLANT, PG25), capacity(HX_WATER, WATER)
    T_return = HX_WATER_IN + HX_APPROACH + HX_HEAT / Cc
    eps = HX_HEAT / (min(Cc, Cb) * (T_return - HX_WATER_IN))
    Cr = min(Cc, Cb) / max(Cc, Cb)
    NTU = np.log((1 - eps * Cr) / (1 - eps)) / (1 - Cr)
    return NTU * min(Cc, Cb)


UA0 = size_exchanger()


def pump_flow(s, xi, port_share=PORT_SHARE):
    """Flow where pump pressure equals rack pressure, L/min. s = speed, 0 to 1."""
    gap = lambda Q: (PUMP_HEAD * (s**2 - (Q / PUMP_FLOW)**2)
                     - solve_rack(Q, xi, port_share)[2])
    return brentq(gap, 5, PUMP_FLOW * s)


def run(s, xi, T_b, R_factor=1.0, r_package=R_PACKAGE, port_share=PORT_SHARE):
    """State of the rack at pump speed s with building water at T_b (°C)."""
    Q = pump_flow(s, xi, port_share)
    flows, _, dP = solve_rack(Q, xi, port_share)

    Cc, Cb = capacity(Q, PG25), capacity(HX_WATER, WATER)
    Cmin, Cmax = min(Cc, Cb), max(Cc, Cb)
    UA = 2 * UA0 / ((HX_COOLANT / Q)**UA_EXPONENT + 1)    # water side stays at 65 L/min
    eps = effectiveness(UA / Cmin, Cmin / Cmax)

    T_return = T_b + HEAT / (eps * Cmin)
    T_supply = T_return - HEAT / Cc
    T_out = T_b + HEAT / Cb

    # independent check: UA x log-mean temperature difference = heat
    d1, d2 = T_return - T_out, T_supply - T_b
    Q_hx = UA * (d1 - d2) / np.log(d1 / d2)
    assert abs(Q_hx - HEAT) / HEAT < 0.001

    R = np.array([plate(q / GPUS, PG25, K)[0] for q in flows]) / 1000 * R_factor   # K/W
    T_gpu = T_supply + GPU_POWER * (R + r_package)      # one value per server

    return dict(Q=Q, flows=flows, gpu=T_gpu.max(), ret=T_return, supply=T_supply,
                out=T_out, power=dP * Q / 60)           # power in W


# ----------------------------------------------- step 4: lowest safe speed
def speed_for(key, limit, args, lo=0.36, hi=1.0):
    """Speed at which run()[key] reaches its limit.

    0 if the limit is never reached between lo and hi, None if it is exceeded
    even at full speed.
    """
    f = lambda s: run(s, *args)[key] - limit
    if f(lo) <= 0:
        return 0
    if f(hi) > 0:
        return None
    return brentq(f, lo, hi)


def lowest_safe_speed(*args):
    """args as in run(), without s -> (speed or None, what sets it)"""
    s_gpu = speed_for("gpu", GPU_LIMIT, args)
    s_ret = speed_for("ret", RETURN_LIMIT, args)
    if s_gpu is None or s_ret is None:
        return None, "GPU" if s_gpu is None else "return"
    if s_gpu == s_ret == 0:
        return 0, "none"
    return (s_gpu, "GPU") if s_gpu > s_ret else (s_ret, "return")


def range_warnings(r):
    """Which flows fall outside the published tests."""
    q_man, q_plate = MANIFOLD_TEST, PLATE_TEST
    w = []
    if not q_man[0][0] <= r["Q"] <= q_man[-1][0]:
        w.append("total flow")
    if any(not q_man[0][0] <= SERVERS*q <= q_man[-1][0] for q in r["flows"]):
        w.append("branch manifold flow")
    if any(not q_plate[0][0] <= q/GPUS <= q_plate[-1][0] for q in r["flows"]):
        w.append("plate flow")
    return ", ".join(w) or "none"


CASES = {"40 °C water, healthy": (CLEAN, 40), "40 °C water, one blocked": (BLOCKED, 40),
         "45 °C water, healthy": (CLEAN, 45), "45 °C water, one blocked": (BLOCKED, 45)}

# changes to the uncertain inputs: name -> extra arguments of run()
CHANGES = {
    "baseline":                        (1.0, R_PACKAGE, PORT_SHARE),
    "cold plate 10% worse":            (1.1, R_PACKAGE, PORT_SHARE),
    "package resistance 0.010 K/W":    (1.0, 0.010, PORT_SHARE),
    "package resistance 0.030 K/W":    (1.0, 0.030, PORT_SHARE),
    "port share 0.5":                  (1.0, R_PACKAGE, 0.5),
    "port share 0.9":                  (1.0, R_PACKAGE, 0.9),
}


def show(s):
    return "never" if s is None else "≤36%" if s == 0 else f"{100*s:.1f}%"


def main():
    print(f"Cold plate against the test (K = {K:.1f})")
    for Q, R_test in PLATE_TEST:
        R, dP = plate(Q, WATER, K)
        print(f"  {Q:5.2f} L/min  R = {R:5.2f} K/kW  test = {R_test:5.2f}  "
              f"error = {100 * (R / R_test - 1):+.1f}%")

    print("\nManifold against the three points not used in the fit")
    for Q, measured in MANIFOLD_TEST[1:-1]:
        predicted = manifold(Q) / PSI_TO_KPA
        print(f"  {Q:5.1f} L/min  predicted = {predicted:.2f} psi  test = {measured:.1f}  "
              f"error = {100 * (predicted / measured - 1):+.1f}%")

    print("\nLowest safe pump speed")
    for name, case in CASES.items():
        s, limit = lowest_safe_speed(*case)
        r = run(s or 1.0, *case)
        print(f"  {name:25s} {show(s):>6s}  set by: {limit:6s}  Q = {r['Q']:.1f} L/min  "
              f"GPU = {r['gpu']:.1f} °C  return = {r['ret']:.1f} °C  power = {r['power']:.1f} W")
        print(f"  {'':25s} server flows {np.round(r['flows'], 2)}, "
              f"outside the tests: {range_warnings(r)}")
    print(f"  full speed, 40 °C water, healthy: {run(1.0, CLEAN, 40)['power']:.0f} W")

    print("\nLowest safe pump speed when an uncertain input changes")
    for change, extra in CHANGES.items():
        speeds = [show(lowest_safe_speed(*case, *extra)[0]) for case in CASES.values()]
        print(f"  {change:30s} " + "  ".join(f"{s:>6s}" for s in speeds))


if __name__ == "__main__":
    main()
