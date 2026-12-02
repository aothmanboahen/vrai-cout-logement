"""DPE FIX, layer 3: estimate the energy class of sales without a matched DPE.

A small LightGBM multiclass classifier is trained on 2021-method DPEs
(features: property type, living area, construction period, heating energy,
commune, département) and applied to the unmatched sales.

The output stacks two kinds of rows, told apart by `role`:
- 'holdout': DPEs kept out of training, with their true class, so that the
  accuracy is computed transparently in SQL (int_dpe__classifier_metrics);
- 'sale'   : one estimate per unmatched sale (int_sales__dpe_estimated).

Missing features: for sales, construction period and heating come from BDNB
and are often missing, while DPEs always have them. A model trained only on
complete rows would meet missing values it never saw. So each feature is
blanked in training rows with the same probability as it is missing among the
sales to predict ("masking"), and LightGBM learns how to handle the gaps.
"""

import numpy as np
import pandas as pd

CLASSES = ["A", "B", "C", "D", "E", "F", "G"]
CATEGORICAL = [
    "property_type",
    "construction_period",
    "heating_category",
    "commune_code",
    "department_code",
]
FEATURES = ["surface_m2", *CATEGORICAL]


def model(dbt, session):
    """Train the classifier; return holdout and sale predictions (dbt entry point)."""
    dbt.config(materialized="table")
    import lightgbm as lgb

    seed = int(dbt.config.get("seed"))
    rng = np.random.default_rng(seed)
    # Sort before sampling: DuckDB returns rows in no guaranteed order (parallel
    # writes), so without it the same seed could sample different rows.
    frames = (
        dbt.ref("int_dpe__model_frames")
        .df()
        .sort_values(["frame", "row_id"], kind="mergesort")
        .reset_index(drop=True)
    )

    train_all = frames[frames["frame"] == "train"]
    predict = frames[frames["frame"] == "predict"].copy()

    # Sample for speed (classes are stable well below 3 M rows), then hold out a test share.
    n_rows = min(int(dbt.config.get("training_rows")), len(train_all))
    sample = train_all.sample(n=n_rows, random_state=seed)
    is_test = rng.random(len(sample)) < float(dbt.config.get("test_share"))
    train, test = sample[~is_test].copy(), sample[is_test].copy()

    # Masking: reproduce in training the missing-value rates of the rows to predict.
    for column in ("construction_period", "heating_category"):
        missing_rate = predict[column].isna().mean() if len(predict) else 0.0
        mask = rng.random(len(train)) < missing_rate
        train.loc[mask, column] = None

    # Same category levels everywhere, so codes mean the same in train and predict.
    for column in CATEGORICAL:
        levels = sorted(set(frames[column].dropna()))
        for frame in (train, test, predict):
            frame[column] = pd.Categorical(frame[column], categories=levels)

    y_train = train["energy_class"].map({c: i for i, c in enumerate(CLASSES)})
    classifier = lgb.LGBMClassifier(
        objective="multiclass",
        n_estimators=300,
        learning_rate=0.1,
        num_leaves=63,
        min_child_samples=50,
        random_state=seed,
        deterministic=True,  # same data + seed -> same model
        force_row_wise=True,
        verbose=-1,
    )
    classifier.fit(train[FEATURES], y_train, categorical_feature=CATEGORICAL)

    def predictions(frame: pd.DataFrame, role: str) -> pd.DataFrame:
        if frame.empty:
            return pd.DataFrame()
        proba = classifier.predict_proba(frame[FEATURES])
        best = proba.argmax(axis=1)
        out = pd.DataFrame(
            {
                "role": role,
                "row_id": frame["row_id"].to_numpy(),
                "true_class": frame["energy_class"].to_numpy() if role == "holdout" else None,
                "predicted_class": [CLASSES[i] for i in best],
                "predicted_probability": proba.max(axis=1),
                "probability_f_or_g": proba[:, 5] + proba[:, 6],
            }
        )
        return out

    frames_out = [predictions(test, "holdout"), predictions(predict, "sale")]
    return pd.concat(frames_out, ignore_index=True)
