# ml/

Price-per-m² model: LightGBM on log(€/m²) with 10th/90th percentile quantile models for a price range, a time-based split (train 2021–2024, test 2025), a commune-median baseline to beat, SHAP explanations and `MODEL_CARD.md`.

Built in Phase 6. Run with `make train`.
