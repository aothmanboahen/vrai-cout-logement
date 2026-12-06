"""Line 14 study: did the 2024 extension raise prices near its new stations?

Difference-in-differences on DVF sales (marts.fct_sales):
    log(price/m²) ~ near x after + near + log(surface) + rooms + type
                    + commune FE + quarter FE
near = within 800 m of a new station (not already within 800 m of an older
Line 14 station, D83); far = 1.5-3 km; before = Jul 2021-Jun 2023; after = from
the first half-year after the station opened (Jul 2024, or Jul 2025 for
Villejuif - Gustave Roussy, D82). Standard errors clustered by station area
(statsmodels); with only ~8 areas those are too narrow, so the headline 95%
interval comes from a wild cluster bootstrap (D84).

Run: `make study` (needs the warehouse and the GTFS snapshot). Writes
study/results/line14.json (committed and published in the export Release, D85)
and study/results/line14.md.
"""

import json
import logging
import warnings
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from itertools import product
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from statsmodels.regression.linear_model import RegressionResultsWrapper

from ingestion.config import WAREHOUSE_PATH
from study.sample import (
    BEFORE_END,
    DATA_START,
    FAKE_OPENING,
    FAR_M,
    GTFS_ZIP,
    NEAR_M,
    PLACEBO_RING_M,
    STUDY_DIR,
    after_start,
    assign,
    line_stations,
    load_openings,
    split_stations,
)

log = logging.getLogger(__name__)

RESULTS_DIR = STUDY_DIR / "results"
RESULTS_FILE = "line14_study.json"  # also the name in the export Release
SUMMARY_FILE = "line14_study.md"
MIN_CELL_SALES = 10  # D65: no published figure from fewer sales
MIN_STATION_SALES = 50  # per-station estimate only with this many near sales per period
REFERENCE_HALF = "2023H1"  # event study: last half-year of the before period
WEBB = np.array([-np.sqrt(1.5), -1.0, -np.sqrt(0.5), np.sqrt(0.5), 1.0, np.sqrt(1.5)])
MAX_ENUMERATED = 2_000_000  # all 6^G Webb draws up to this many, else random draws
RANDOM_DRAWS = 199_999
SEED = 42
PLEYEL = "Saint-Denis - Pleyel"

MODEL_COLUMNS = ["log_price_per_m2", "surface_m2", "main_rooms", "property_type", "commune_code"]
CONTROLS = "np.log(surface_m2) + C(rooms) + C(property_type) + C(commune_code)"


@dataclass
class Estimate:
    """One difference-in-differences coefficient, as a log gap and in % of price."""

    coef: float
    effect_pct: float
    ci95_pct: tuple[float | None, float | None]  # wild cluster bootstrap (headline)
    p_value: float  # wild cluster bootstrap, H0: no effect
    # statsmodels cluster-robust, for comparison; None when undefined (more
    # fixed effects than clusters make its covariance singular)
    se_cluster: float | None
    ci95_pct_cluster: tuple[float, float] | None
    p_value_cluster: float | None
    sales: int
    treated_sales: int
    clusters: int


def pct(log_gap: float) -> float:
    """A log price gap as a % change (0.05 -> +5.13%)."""
    return float(100 * np.expm1(log_gap))


def finite(value: float) -> float | None:
    """The value, or None if NaN or infinite (JSON has no NaN)."""
    return float(value) if np.isfinite(value) else None


# --- wild cluster bootstrap ----------------------------------------------------


def webb_weights(clusters: int, seed: int = SEED) -> np.ndarray:
    """Webb six-point weights, one row per draw: every combination if feasible.

    Webb (2023) weights suit few clusters: Rademacher (+/-1) gives only 2^G
    distinct draws, 128 with 7 clusters.
    """
    if 6**clusters <= MAX_ENUMERATED:
        grid = np.meshgrid(*[WEBB] * clusters, indexing="ij")
        return np.column_stack([g.ravel() for g in grid])
    rng = np.random.default_rng(seed)
    return rng.choice(WEBB, size=(RANDOM_DRAWS, clusters))


@dataclass
class WildBootstrap:
    """Restricted wild cluster bootstrap (WCR) for one coefficient, after FWL.

    Roodman, MacKinnon, Nielsen & Webb (2019): impose H0 beta = b0, rebuild y from
    the restricted residuals flipped by a weight per cluster, and compare the
    bootstrap t-statistics with the original one. Everything reduces to sums per
    cluster, so all draws are vector operations.
    """

    beta: float
    xx: float  # sum of x~^2
    c_g: np.ndarray  # per cluster: sum x~ y~
    b_g: np.ndarray  # per cluster: sum x~^2
    correction: float  # CR1: G/(G-1) * (N-1)/(N-K)
    weights: np.ndarray
    weights_sq: np.ndarray

    @classmethod
    def from_design(
        cls, y: np.ndarray, x: np.ndarray, others: np.ndarray, groups: np.ndarray, k: int
    ) -> "WildBootstrap":
        """Partial `others` out of y and x (Frisch-Waugh-Lovell), then sum per cluster."""
        coef, *_ = np.linalg.lstsq(others, np.column_stack([y, x]), rcond=None)
        ry, rx = (np.column_stack([y, x]) - others @ coef).T
        codes, g = np.unique(groups, return_inverse=True)
        clusters = len(codes)
        c_g = np.bincount(g, weights=rx * ry, minlength=clusters)
        b_g = np.bincount(g, weights=rx * rx, minlength=clusters)
        n = len(y)
        weights = webb_weights(clusters)
        return cls(
            beta=float(c_g.sum() / b_g.sum()),
            xx=float(b_g.sum()),
            c_g=c_g,
            b_g=b_g,
            correction=clusters / (clusters - 1) * (n - 1) / (n - k),
            weights=weights,
            weights_sq=weights**2,
        )

    def se(self) -> float:
        """Cluster-robust (CR1) standard error of beta."""
        scores = self.c_g - self.beta * self.b_g
        return float(np.sqrt(self.correction * (scores**2).sum()) / self.xx)

    def p_value(self, b0: float) -> float:
        """Share of bootstrap |t| at least the original |t|, under beta = b0."""
        t0 = abs(self.beta - b0) / self.se()
        w, c, b = self.weights, self.c_g, self.b_g
        a = c - b0 * b  # per cluster: sum x~ u0, u0 the restricted residuals
        wa = w @ a
        delta = wa / self.xx  # beta* - b0
        sumsq = self.weights_sq @ (a**2) - 2 * delta * (w @ (a * b)) + delta**2 * (b**2).sum()
        t = delta / (np.sqrt(self.correction * np.maximum(sumsq, 0)) / self.xx)
        return float(np.mean(np.abs(t) >= t0 - 1e-12))

    def interval(self, level: float = 0.95, iterations: int = 50) -> tuple[float, float]:
        """Confidence interval by test inversion: the b0 the bootstrap does not reject.

        Bounds are inf when no b0 is rejected within 1,000 standard errors.
        """
        alpha, step = 1 - level, self.se()

        def bound(direction: int) -> float:
            inside, outside = self.beta, None
            for m in 2.0 ** np.arange(0, 11):
                candidate = self.beta + direction * m * step
                if self.p_value(candidate) < alpha:
                    outside = candidate
                    break
                inside = candidate
            if outside is None:
                return direction * np.inf
            for _ in range(iterations):
                mid = (inside + outside) / 2
                inside, outside = (mid, outside) if self.p_value(mid) >= alpha else (inside, mid)
            return (inside + outside) / 2

        return bound(-1), bound(+1)


# --- regressions ----------------------------------------------------------------


def did_frame(sample: pd.DataFrame, treated: str, control: str = "far") -> pd.DataFrame:
    """Sales of the treated and control rings with group, post and treat columns."""
    frame = sample[sample["ring"].isin([treated, control])].dropna(subset=MODEL_COLUMNS).copy()
    frame["group"] = (frame["ring"] == treated).astype(int)
    frame["post"] = (frame["period"] == "after").astype(int)
    frame["treat"] = frame["group"] * frame["post"]
    frame["rooms"] = frame["main_rooms"].clip(1, 5)  # 5 = five or more
    return frame


def fit(frame: pd.DataFrame, terms: str, time_fe: str = "quarter") -> RegressionResultsWrapper:
    """OLS with commune and time fixed effects, SE clustered by station area."""
    formula = f"log_price_per_m2 ~ {terms} + {CONTROLS} + C({time_fe})"
    groups = pd.factorize(frame["station"])[0]
    with warnings.catch_warnings():
        # station x quarter fixed effects outnumber the 8 clusters: statsmodels' cluster
        # covariance is then singular (its SE becomes NaN, stored as None); the wild
        # bootstrap works on the partialled-out coefficient and is unaffected
        warnings.filterwarnings("ignore", "The design matrix is rank-deficient")
        return smf.ols(formula, data=frame).fit(cov_type="cluster", cov_kwds={"groups": groups})


def estimate(
    result: RegressionResultsWrapper, frame: pd.DataFrame, term: str = "treat"
) -> Estimate:
    """Coefficient of `term` with statsmodels cluster SE and the wild bootstrap interval."""
    names = result.model.exog_names
    j = names.index(term)
    exog = result.model.exog
    boot = WildBootstrap.from_design(
        result.model.endog,
        exog[:, j],
        np.delete(exog, j, axis=1),
        frame["station"].to_numpy(),
        k=int(result.df_model) + 1,
    )
    low, high = boot.interval()
    with warnings.catch_warnings():  # NaN when the cluster covariance is singular (see fit)
        warnings.filterwarnings("ignore", "invalid value encountered in sqrt")
        cl_low, cl_high = result.conf_int().loc[term]
        se_cluster, p_cluster = result.bse[term], result.pvalues[term]
    treated = frame[term] if term in frame else frame["group"]
    return Estimate(
        coef=float(result.params[term]),
        effect_pct=pct(result.params[term]),
        ci95_pct=(finite(pct(low)), finite(pct(high))),  # None: unbounded
        p_value=boot.p_value(0.0),
        se_cluster=finite(se_cluster),
        ci95_pct_cluster=(
            (pct(cl_low), pct(cl_high)) if np.isfinite([cl_low, cl_high]).all() else None
        ),
        p_value_cluster=finite(p_cluster),
        sales=int(result.nobs),
        treated_sales=int((treated > 0).sum()),
        clusters=int(frame["station"].nunique()),
    )


def did(frame: pd.DataFrame, time_fe: str = "quarter") -> Estimate:
    """Near x after on a did_frame (before and after periods only)."""
    frame = frame[frame["period"].isin(["before", "after"])]
    return estimate(fit(frame, "treat + group", time_fe), frame)


def event_study(sample: pd.DataFrame) -> list[dict[str, Any]]:
    """Near x half-year, relative to REFERENCE_HALF, over every period (gap included)."""
    frame = did_frame(sample, "near")
    halves = sorted(frame["half_year"].unique())
    terms = []
    for h in halves:
        if h != REFERENCE_HALF:
            frame[f"es_{h}"] = frame["group"] * (frame["half_year"] == h)
            terms.append(f"es_{h}")
    result = fit(frame, " + ".join([*terms, "group"]))
    points = []
    for h in halves:
        near_sales = int(((frame["half_year"] == h) & (frame["group"] == 1)).sum())
        if h == REFERENCE_HALF:
            points.append(
                {
                    "half_year": h,
                    "effect_pct": 0.0,
                    "ci95_pct": [0.0, 0.0],
                    "near_sales": near_sales,
                    "reference": True,
                }
            )
            continue
        e = estimate(result, frame, f"es_{h}")
        points.append(
            {
                "half_year": h,
                "effect_pct": e.effect_pct,
                "ci95_pct": list(e.ci95_pct),
                "near_sales": near_sales,
                "reference": False,
            }
        )
    return points


def fake_opening(sample: pd.DataFrame) -> Estimate:
    """Placebo: before-period sales only, pretending the line opened in July 2022."""
    frame = did_frame(sample, "near")
    frame = frame[frame["period"] == "before"].copy()
    frame["post"] = (pd.to_datetime(frame["sale_date"]) >= FAKE_OPENING).astype(int)
    frame["treat"] = frame["group"] * frame["post"]
    frame["period"] = np.where(frame["post"] == 1, "after", "before")
    return did(frame)


def per_station(sample: pd.DataFrame) -> list[dict[str, Any]]:
    """One estimate per station area (robust SE: one cluster each), if enough sales."""
    rows = []
    frame = did_frame(sample, "near")
    frame = frame[frame["period"].isin(["before", "after"])]
    for station, part in frame.groupby("station"):
        near = part[part["group"] == 1]["period"].value_counts()
        n_before, n_after = int(near.get("before", 0)), int(near.get("after", 0))
        row: dict[str, Any] = {
            "station": station,
            "near_before": suppress(n_before),  # published: D65 floor
            "near_after": suppress(n_after),
        }
        if min(n_before, n_after) >= MIN_STATION_SALES:
            r = smf.ols(
                f"log_price_per_m2 ~ treat + group + {CONTROLS} + C(quarter)", data=part
            ).fit(cov_type="HC1")
            low, high = r.conf_int().loc["treat"]
            row |= {"effect_pct": pct(r.params["treat"]), "ci95_pct_robust": [pct(low), pct(high)]}
        rows.append(row)
    return rows


# --- published aggregates (D65: no cell under MIN_CELL_SALES) ----------------------


def suppress(n: int) -> int | None:
    """A sales count, or None when too small to publish."""
    return int(n) if n >= MIN_CELL_SALES else None


def counts(sample: pd.DataFrame) -> dict[str, dict[str, int | None]]:
    """Sales per ring and period."""
    table = sample.groupby(["ring", "period"]).size()
    return {
        ring: {period: suppress(n) for period, n in table[ring].items()}
        for ring in table.index.get_level_values(0).unique()
    }


def station_table(sample: pd.DataFrame, new: pd.DataFrame) -> list[dict[str, Any]]:
    """Each new station: opening, source, near and far sales before / after."""
    table = sample.groupby(["station", "ring", "period"]).size()
    rows = []
    for station in new.itertuples():
        row = {
            "station": station.station,
            "opened_on": f"{station.opened_on:%Y-%m-%d}",
            "after_start": f"{after_start(pd.Series([station.opened_on]))[0]:%Y-%m-%d}",
            "source": station.source,
        }
        for ring, period in product(("near", "near_served", "far"), ("before", "after")):
            row[f"{ring}_{period}"] = suppress(table.get((station.station, ring, period), 0))
        rows.append(row)
    return rows


def trends(sample: pd.DataFrame) -> list[dict[str, Any]]:
    """Median price per m² by ring (near, far) and half-year, the raw picture."""
    frame = sample[sample["ring"].isin(["near", "far"])]
    grouped = frame.groupby(["ring", "half_year"])["price_per_m2"].agg(["size", "median"])
    return [
        {"ring": ring, "half_year": h, "sales": int(n), "median_price_m2": round(float(m))}
        for (ring, h), (n, m) in grouped.iterrows()
        if n >= MIN_CELL_SALES
    ]


# --- run -------------------------------------------------------------------------


def load_sales(warehouse: Path) -> pd.DataFrame:
    """The sale-level columns the study needs (never published, D58)."""
    con = duckdb.connect(str(warehouse), read_only=True)
    try:
        return con.sql(
            """
            select mutation_id, sale_date, commune_code, property_type, surface_m2,
                   main_rooms, price_per_m2, longitude, latitude
            from marts.fct_sales
            """
        ).df()
    finally:
        con.close()


def analyse(sample: pd.DataFrame, new: pd.DataFrame) -> dict[str, Any]:
    """Every estimate and published aggregate, from an assigned sample."""
    main = did_frame(sample, "near")
    log.info("main estimate")
    result: dict[str, Any] = {"main": asdict(did(main))}
    log.info("event study")
    result["event_study"] = {"reference": REFERENCE_HALF, "points": event_study(sample)}
    log.info("placebos")
    result["placebos"] = {
        "fake_opening_2022": asdict(fake_opening(sample)),
        "fake_ring_3_4km": asdict(did(did_frame(sample, "placebo_ring"))),
    }
    log.info("robustness")
    result["robustness"] = {
        f"without_{PLEYEL}": asdict(did(main[main["station"] != PLEYEL])),
        "station_by_quarter_fe": asdict(
            did(main.assign(station_quarter=main["station"] + main["quarter"]), "station_quarter")
        ),
        "keep_homes_already_on_line_14": asdict(
            did(did_frame(sample.replace({"ring": {"near_served": "near"}}), "near"))
        ),
        "per_station": per_station(sample),
    }
    result["stations"] = station_table(sample, new)
    result["counts"] = counts(sample)
    result["trends"] = trends(sample)
    return result


def design() -> dict[str, Any]:
    """The study's fixed choices, stored next to the results."""
    return {
        "near_m": NEAR_M,
        "far_m": list(FAR_M),
        "placebo_ring_m": list(PLACEBO_RING_M),
        "before": [f"{DATA_START:%Y-%m-%d}", f"{BEFORE_END:%Y-%m-%d}"],
        "fake_opening": f"{FAKE_OPENING:%Y-%m-%d}",
        "near_excludes_homes_within_m_of_older_line_14": NEAR_M,
        "formula": f"log_price_per_m2 ~ treat + group + {CONTROLS} + C(quarter)",
        "cluster": "station area (nearest new station)",
        "interval": "wild cluster bootstrap, restricted, Webb weights, test inversion",
        "min_cell_sales": MIN_CELL_SALES,
    }


def summary_markdown(result: dict[str, Any]) -> str:
    """Tables for study/README.md: main estimate, placebos, robustness."""

    def bound(value: float | None, sign: str) -> str:
        return f"{value:+.1f}%" if value is not None else f"{sign}inf"

    def row(name: str, e: dict[str, Any]) -> str:
        lo, hi = bound(e["ci95_pct"][0], "-"), bound(e["ci95_pct"][1], "+")
        cluster = e["ci95_pct_cluster"]
        cluster_text = f"{cluster[0]:+.1f}% to {cluster[1]:+.1f}%" if cluster else "undefined"
        return (
            f"| {name} | {e['effect_pct']:+.1f}% | {lo} to {hi} | {e['p_value']:.2f} "
            f"| {cluster_text} | {e['sales']:,} | {e['treated_sales']:,} |"
        )

    r = result["robustness"]
    lines = [
        "| Estimate | Effect on price/m² | 95% interval (wild bootstrap) | p-value "
        "| 95% interval (cluster SE) | Sales | Treated sales |",
        "|---|---:|---:|---:|---:|---:|---:|",
        row("**Main: within 800 m vs 1.5-3 km, after vs before**", result["main"]),
        row("Placebo: fake opening July 2022", result["placebos"]["fake_opening_2022"]),
        row("Placebo: 3-4 km ring vs 1.5-3 km", result["placebos"]["fake_ring_3_4km"]),
        row("Without Saint-Denis Pleyel (Olympic village)", r[f"without_{PLEYEL}"]),
        row("Station-area x quarter fixed effects", r["station_by_quarter_fe"]),
        row("Keeping homes already near Line 14", r["keep_homes_already_on_line_14"]),
    ]
    return "\n".join(lines) + "\n"


def write(meta: dict[str, Any], result: dict[str, Any], out_dir: Path = RESULTS_DIR) -> Path:
    """study/results/line14_study.json and line14_study.md."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / RESULTS_FILE
    path.write_text(
        json.dumps(meta | result, indent=2, ensure_ascii=False, allow_nan=False) + "\n", "utf-8"
    )
    (out_dir / SUMMARY_FILE).write_text(summary_markdown(result), encoding="utf-8")
    return path


def published_files() -> tuple[Path, ...]:
    """What the export Release carries for page 4 (D85)."""
    return (RESULTS_DIR / RESULTS_FILE,)


def main(warehouse: Path = WAREHOUSE_PATH, gtfs_zip: Path = GTFS_ZIP) -> dict[str, Any]:
    """Build the sample, run every estimate, write the results. Returns them."""
    new, old = split_stations(line_stations(gtfs_zip), load_openings())
    sales = load_sales(warehouse)
    sample = assign(sales, new, old)
    log.info("sample: %d sales in a ring", len(sample))
    meta = {
        "generated_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "sales_window": [
            f"{sales['sale_date'].min():%Y-%m-%d}",
            f"{sales['sale_date'].max():%Y-%m-%d}",
        ],
        "design": design(),
    }
    result = analyse(sample, new)
    write(meta, result)
    return meta | result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    out = main()
    print(json.dumps(out["main"], indent=2))
    print((RESULTS_DIR / SUMMARY_FILE).read_text(encoding="utf-8"))
