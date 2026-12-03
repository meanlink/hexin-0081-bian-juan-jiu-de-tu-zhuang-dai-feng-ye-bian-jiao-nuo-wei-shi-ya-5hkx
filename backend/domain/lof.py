"""Unsupervised local density comparison along the same physical fold edge."""
from sklearn.neighbors import LocalOutlierFactor

from core.errors import DomainError

NEGATIVE_THRESHOLD = -1.55


def detect(observed):
    if len(observed) < 8:
        raise DomainError(409, "Fold density needs at least eight measured stations on one edge")
    features = [[r["mark_cm"] / 25, float(r["shift_mm"]) / 1.5,
                 float(r["crease_width_mm"]) / 2, float(r["dark_fraction"]) * 2]
                for r in observed]
    local = LocalOutlierFactor(n_neighbors=5)
    local.fit_predict(features)
    return [(row["mark_cm"], float(score), bool(score <= NEGATIVE_THRESHOLD))
            for row, score in zip(observed, local.negative_outlier_factor_)]
