# Keep raw LightGBM risk scores

The temporal test set has a low late-delivery prevalence, so probability calibration was tested against the obvious alternative of isotonic calibration. Cross-fitted isotonic calibration worsened Brier score on the later-period test set, while the policy decision only needs a stable ordering for a capacity-constrained review list. ShopOps therefore keeps the raw LightGBM scores, treats them as ranking inputs rather than promised late probabilities, and reports ranking metrics together with capacity, precision and capture.

## Consequences

- Thresholds are tied to the current model output and must be recalibrated when the model or feature pipeline changes.
- The dashboard must not present scores as exact individual probabilities or use them for automatic decisions.
- A future model release can revisit calibration only when a temporal or online evaluation shows an improvement.
