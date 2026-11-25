"""Steady nodal energy balance solvers and Newton verification."""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares


RESIDUAL_TOL_W = 1e-7
STEP_TOL_K = 1e-7
MAX_NEWTON = 36
STEADY_BALANCE_TOL_W = 1e-7


@dataclass
class NewtonResult:
    state_K: np.ndarray
    backtracks: int
    iterations: int
    max_residual_W: float
    correction_K: float
    history: list[dict]


def norm_inf(vector: np.ndarray) -> float:
    return float(np.max(np.abs(vector)))


def damped_newton(balance, analytic_jacobian, initial_K: np.ndarray, label: str,
                  record: bool=False) -> NewtonResult:
    """Solve J delta = -r and halve the trial step until the residual decreases."""
    t=initial_K.copy()
    history=[]
    backtracks=0
    for iteration in range(MAX_NEWTON):
        residual=balance(t)
        error=norm_inf(residual)
        delta=np.linalg.solve(analytic_jacobian(t),-residual)
        correction=norm_inf(delta)
        if error<=RESIDUAL_TOL_W and correction<=STEP_TOL_K:
            if record:
                history.append(dict(iteration=iteration,residual_W=error,
                                    correction_K=correction,damping=0.))
            return NewtonResult(t,backtracks,iteration,error,correction,history)
        damping=1.
        for attempt in range(25):
            trial=t+damping*delta
            if (np.all(np.isfinite(trial)) and np.min(trial)>0 and
                    norm_inf(balance(trial))<error):
                if record:
                    history.append(dict(iteration=iteration,residual_W=error,
                                        correction_K=correction,damping=damping))
                backtracks+=attempt
                t=trial
                break
            damping*=.5
        else:
            raise RuntimeError(f"{label}: Newton line search stalled at {error:.3g} W.")
    raise RuntimeError(f"{label}: No Newton convergence within {MAX_NEWTON} iterations.")


def equilibrium(balance, jacobian, initial_K, label):
    """Fit the nodal heat balances with the analytic Jacobian and positive kelvins."""
    evaluations = []

    def objective(t):
        net_W = balance(t)
        evaluations.append({
            "evaluation": len(evaluations)+1,
            "max_abs_residual_W": norm_inf(net_W),
        })
        return net_W

    solution = least_squares(
        objective, initial_K, jac=jacobian, bounds=(0., np.inf),
        method="trf", x_scale="jac", ftol=1e-12, xtol=1e-12, gtol=1e-12,
        max_nfev=300,
    )
    error_W = norm_inf(solution.fun)
    if not solution.success or not np.isfinite(error_W) or error_W > STEADY_BALANCE_TOL_W:
        raise RuntimeError(f"{label}: {error_W:.3e} W maximum imbalance. {solution.message}")
    return solution, evaluations
