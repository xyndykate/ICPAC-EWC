"""Forecast verification metrics and the release gate that blocks unskilled products."""
import numpy as np

from ml_risk.postprocess import QuantileMapper, exceedance_prob


class ReleaseGateError(RuntimeError):
    pass


def brier_score(p, o):
    p, o = np.asarray(p, float), np.asarray(o, float)
    return float(np.mean((p - o) ** 2))


def brier_skill_score(p, o):
    base = float(np.mean(o))
    ref = base * (1 - base)  # Brier score of a climatological forecast
    return 0.0 if ref == 0 else 1 - brier_score(p, o) / ref


def rmse(a, b):
    return float(np.sqrt(np.mean((np.asarray(a, float) - np.asarray(b, float)) ** 2)))


def contingency(pred, obs):
    pred, obs = np.asarray(pred, bool), np.asarray(obs, bool)
    hits = int(np.sum(pred & obs))
    misses = int(np.sum(~pred & obs))
    false_alarms = int(np.sum(pred & ~obs))

    def ratio(n, d):
        return round(n / d, 3) if d else None

    return {
        "pod": ratio(hits, hits + misses),
        "far": ratio(false_alarms, hits + false_alarms),
        "csi": ratio(hits, hits + misses + false_alarms),
    }


def holdout_verification(history, stations, train_n=300, prob_cut=0.5):
    """Fit on the first train_n days, verify q2-exceedance on the rest, pooled over gauges."""
    probs, events, raw_mean, corr_mean, obs_all = [], [], [], [], []
    for sid, st in stations.items():
        obs, ens = history[sid]
        mapper = QuantileMapper.fit(ens[:train_n].ravel(), obs[:train_n])
        corrected = mapper.apply(ens[train_n:])
        probs.append(exceedance_prob(corrected, st["q2"]))
        events.append(obs[train_n:] >= st["q2"])
        raw_mean.append(ens[train_n:].mean(axis=1))
        corr_mean.append(corrected.mean(axis=1))
        obs_all.append(obs[train_n:])
    p, o = np.concatenate(probs), np.concatenate(events)
    return {
        "n": int(o.size),
        "n_events": int(o.sum()),
        "brier": round(brier_score(p, o), 4),
        "bss": round(brier_skill_score(p, o), 4),
        "rmse_raw": round(rmse(np.concatenate(raw_mean), np.concatenate(obs_all)), 2),
        "rmse_corrected": round(rmse(np.concatenate(corr_mean), np.concatenate(obs_all)), 2),
        **contingency(p >= prob_cut, o),
    }


def release_gate(report, min_bss=0.0):
    if report["bss"] <= min_bss:
        raise ReleaseGateError(f"BSS {report['bss']} <= {min_bss}: no skill over climatology")
    if report["rmse_corrected"] > report["rmse_raw"]:
        raise ReleaseGateError("bias correction degraded RMSE; refusing to publish")
