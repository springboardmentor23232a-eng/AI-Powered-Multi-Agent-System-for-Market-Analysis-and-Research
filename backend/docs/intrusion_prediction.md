# Module 4 — Intrusion Prediction

Module 4 provides one frontend page at `/intrusion-prediction` with four tabs:
Threat Prediction, Attack Probability Analysis, Risk Scoring, and Intrusion
Forecasting. It reads stored `network_packets` and capture-session metadata; it
does not write to `network_alerts` or require a database migration.

## Dataset and model setup

The approved training input is the user-supplied **Kaggle CICIDS2017 Version 3**
archive containing eight no-metadata Parquet files. Its provenance is recorded
as Kaggle; it must never be attested as an official CIC portal download. The
application does not download the archive.

Save `archive (2).zip` outside the repository, by default at:

```text
%LOCALAPPDATA%\NetShieldAI\IntrusionPrediction\datasets\archive (2).zip
```

The archive is not bundled with the repository. To use another external path,
set `NETSHIELD_CICIDS2017_ARCHIVE`. Parquet support requires the declared
`pyarrow` dependency; package installation is separate from changing the
requirements manifest. First run the split-feasibility check, which does not
train a model:

```powershell
.\.venv\Scripts\python.exe .\scripts\train_intrusion_model.py `
  --archive "$env:LOCALAPPDATA\NetShieldAI\IntrusionPrediction\datasets\archive (2).zip" `
  --dataset-source kaggle_cicids2017_v3_user_supplied `
  --validate-only
```

Only after the split gate passes and training is separately approved, train with
the same archive and source argument, omitting `--validate-only`. Model artifacts
use a schema-versioned filename under the external model directory, by default:

```text
%LOCALAPPDATA%\NetShieldAI\IntrusionPrediction\models
```

Set `NETSHIELD_INTRUSION_MODEL_DIR` to use another external model directory.
The loader rejects legacy model files with an incompatible feature schema and
leaves those files untouched. Training records the dataset SHA-256, raw label
counts, feature schema, weekday groups, duplicate-removal counts, test metrics,
and validation threshold candidates. The loader also returns original raw label
strings row-aligned with the binary target; raw labels are not model inputs.
The model artifact preserves those labels as category strings plus per-row
codes, alongside binary targets, weekday group IDs, and split IDs. It refuses to
train if the archive schema or strict four-part split gate fails. Do not treat
test-fixture data as benchmark results.

## Feature compatibility

The initial binary target is `BENIGN` versus all non-benign CICIDS2017 labels.
Only the following six CICIDS2017 columns are model inputs. `Destination Port`
is absent from the approved Kaggle archive and is deliberately excluded from
both training and local prediction; no value is inferred. The observed port
may remain in flow details for operational context.

| CICIDS2017 feature | NetShield source/derivation | Caveat |
|---|---|---|
| `Protocol` | Stored numeric protocol or an explicit TCP/UDP/ICMP/ICMPv6 mapping | Application-layer names such as DNS or TLS are not used to infer transport protocol. |
| `Flow Duration` | First-to-last packet timestamp difference, in microseconds | Matches the CICIDS flow-duration unit; partial captures can truncate a flow. |
| `Total Fwd Packets` | Count in the direction of the first observed packet | The capture may not contain the actual beginning of a flow. |
| `Total Backward Packets` | Count in the reverse direction | Same partial-capture limitation. |
| `Flow Packets/s` | Total observed packets divided by observed duration in seconds | Zero-duration flows are excluded. |
| `Flow IAT Mean` | Mean interval between successive observed packet timestamps, in microseconds | Missing packets and partial captures affect the statistic. |

Flows are isolated by `capture_id`, protocol, and bidirectional endpoint tuple;
the first observed direction defines forward traffic. A 120-second idle timeout
ends a flow. These derivations match the CICIDS units and definitions for the
six selected inputs. Raw IPs, ports, capture IDs, frame numbers, and packet
sizes are not model inputs. In particular, stored `packet_size` is frame length
and is not assumed to equal CICFlowMeter packet/payload length. TCP flags,
window sizes, active/idle features, and other unavailable CICFlowMeter fields
are not synthesized.

The model probabilities are labeled `cicids2017_benchmark_estimate` and
`local_validation: not_validated`. Existing network alerts are not training
labels or prediction outputs.

## Evaluation and risk thresholds

The archive has no original capture IDs. Files are grouped by the weekday in
their names, not treated as eight independent captures. Weekday groups are
never merged. Exact duplicate six-feature rows that occur across weekdays are
handled before splitting: one canonical occurrence is retained when original
labels agree, while all copies are excluded when labels conflict. The
duplicate-removal counts are recorded in metadata. This prevents identical
model inputs from crossing partitions without collapsing entire weekdays.
Metadata identifies weekday grouping as a filename proxy, not verified
capture-level separation. If the remaining weekday groups cannot form distinct
training, calibration, validation, and test partitions each containing both
classes, the gate fails and training stops; row-level splitting is never used.

The trainer fits a class-weighted Logistic Regression pipeline and calibrates
probabilities with a sigmoid calibrator on the separate calibration partition.
It reports accuracy, balanced accuracy, precision, recall, F1-score, ROC-AUC,
PR-AUC, confusion matrix, class support, Brier score, input/usable/excluded row
counts, raw-label counts, split groups, and validation-derived candidate risk
bands. Metrics must be interpreted in light of class imbalance and the limited
number of day groups.

The numerical risk score returned for each evaluated flow is
`calibrated attack probability × 10`, on a 0–10 scale. For example, probability
`0.20` yields risk score `2.00/10`. Candidate Low/High cutoffs continue to use
the legacy probability-percentage scale (`probability × 100`) and are reported
with observed validation class fractions. They remain unfinalized until
reviewed. After that review, an owner may configure selected values outside the
API:

```powershell
.\.venv\Scripts\python.exe .\scripts\set_intrusion_risk_thresholds.py `
  --low-max <reviewed-probability-percent> `
  --high-min <reviewed-probability-percent> --confirm-review
```

Thresholds must satisfy `0 <= low-max < high-min <= 100`; these values are
probability percentages, not 0–10 numerical risk scores. Until configured,
scores are shown without a Low/Medium/High category and no high-risk forecast
is produced.

### Current archive limitations

The eight-file Kaggle archive has only five filename-derived weekday groups and
does not retain verified capture IDs. In the currently validated split,
training uses Monday and Tuesday (7,003 attack rows), calibration uses Thursday
(2,013 attack rows), validation uses Friday (129,499 attack rows), and test
uses Wednesday (189,844 attack rows). Attack prevalence is about 1.1% in
training, 1.2% in calibration, 36.3% in validation, and 49.9% in test. Attack
families are concentrated on different weekdays, so the resulting metrics and
calibration describe this benchmark split only and should not be interpreted as
representative of general network traffic or local deployment. Cross-day
feature deduplication also excludes a substantial number of rows; the exact
counts are recorded in the artifact metadata.

The current trained artifact performed poorly on its Wednesday test group:
ROC-AUC 0.3525, PR-AUC 0.4205, balanced accuracy 0.5000, and zero attack
precision/recall at the default 0.5 probability threshold. These are actual
held-out results, not local validation. Do not treat this model as a reliable
detector or use its scores for operational decisions.

## Forecasting

Forecasting aggregates model-scored High flows from fully covered live-capture
hours. It requires the latest 28 days to have continuous hourly
capture coverage. The forecaster is a Poisson regression using 1-hour, 24-hour,
and 168-hour lags, with a 24-hour rolling backtest and MAE/RMSE/Poisson-deviance
reporting. The forecast describes model-scored flow counts, not confirmed
attacks. Insufficient coverage or unreviewed thresholds produces an explicit
message and no charted forecast.

## API and access

- `GET /api/v1/intrusion/status`
- `GET /api/v1/intrusion/model/metrics`
- `GET /api/v1/intrusion/threats`
- `GET /api/v1/intrusion/probabilities`
- `GET /api/v1/intrusion/risk-scores`
- `GET /api/v1/intrusion/forecast`

The page uses existing `network.view` authorization and the existing
`network.behavior` clearance classification. No role permissions are added or
changed. Prediction endpoints are read-only; no Module 4 migration is required.
