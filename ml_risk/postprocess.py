"""Empirical quantile-mapping bias correction and ensemble exceedance probabilities."""
from dataclasses import dataclass

import numpy as np


@dataclass
class QuantileMapper:
    raw_q: np.ndarray
    obs_q: np.ndarray

    @classmethod
    def fit(cls, raw, obs, n=101):
        qs = np.linspace(0, 1, n)
        return cls(np.quantile(raw, qs), np.quantile(obs, qs))

    def apply(self, x):
        x = np.asarray(x, dtype=float)
        mapped = np.interp(x, self.raw_q, self.obs_q)
        # Flood peaks exceed the training range; clamping would cap them, so scale instead.
        return np.where(x > self.raw_q[-1], x * self.obs_q[-1] / self.raw_q[-1], mapped)


def exceedance_prob(members, threshold):
    """Fraction of ensemble members at or above threshold (last axis = members)."""
    return (np.asarray(members) >= threshold).mean(axis=-1)
