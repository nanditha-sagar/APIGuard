# APIGuard Reproducible ML & Performance Benchmark Report

- **Generated At (UTC)**: `2026-12-18T16:27:47.032847+00:00`
- **Total Runtime**: `69.85s`
- **Feature Schema**: `v1_17f` (17 features)
- **Model Parameters**: `IsolationForest(n_estimators=200, contamination=0.05)`
- **Seeds**: `[11, 23, 37, 53, 71]`

## 1. Multi-Seed Held-Out Evaluation (`10%` Anomaly Rate, Overlapping Distributions)

| Strategy | Precision | Recall | F1 Score | PR-AUC | ROC-AUC | FPR |
|---|---:|---:|---:|---:|---:|---:|
| **Simple Heuristic** (`lat>1000 or 5xx`) | 0.8420 ± 0.0413 | 0.5675 ± 0.0322 | 0.6774 ± 0.0302 | N/A | N/A | 0.0119 ± 0.0036 |
| **ML Baseline (95th pct)** | 0.9466 ± 0.0310 | 0.4325 ± 0.0376 | 0.5925 ± 0.0370 | 0.8940 ± 0.0124 | 0.9879 ± 0.0013 | 0.0028 ± 0.0018 |
| **ML Optimized (Val-tuned)** | 0.7977 ± 0.0421 | 0.7500 ± 0.0602 | 0.7703 ± 0.0282 | 0.8940 ± 0.0124 | 0.9879 ± 0.0013 | 0.0217 ± 0.0062 |
| **Rules-Only (>=2 flags)** | 0.9104 ± 0.0234 | 0.6625 ± 0.0345 | 0.7666 ± 0.0300 | 0.7883 ± 0.0363 | 0.9743 ± 0.0105 | 0.0072 ± 0.0018 |
| **Hybrid (Opt ML + Rules)** | 0.7779 ± 0.0374 | 0.7850 ± 0.0320 | 0.7802 ± 0.0159 | 0.8964 ± 0.0119 | 0.9880 ± 0.0013 | 0.0253 ± 0.0057 |

## 2. Known vs. Unseen Anomaly Generalization (`10%` Rate, 5 Seeds)

| Subset & Strategy | Precision | Recall | F1 Score | PR-AUC |
|---|---:|---:|---:|---:|
| **Known Only — ML Optimized** | 0.7612 ± 0.0492 | 0.8963 ± 0.0626 | 0.8203 ± 0.0263 | 0.9050 ± 0.0189 |
| **Unseen Only — ML Optimized** | 0.4356 ± 0.0674 | 0.4462 ± 0.0828 | 0.4345 ± 0.0541 | 0.6284 ± 0.0203 |
| **Known Only — Hybrid** | 0.7408 ± 0.0433 | 0.9481 ± 0.0181 | 0.8306 ± 0.0213 | 0.9101 ± 0.0193 |
| **Unseen Only — Hybrid** | 0.3937 ± 0.0557 | 0.4462 ± 0.0828 | 0.4142 ± 0.0553 | 0.6281 ± 0.0205 |

## 3. Threshold Stability

- **Across Seeds (`10%` rate)**: `mean = -0.06734`, `std = 0.00392`, range `[-0.07351, -0.06277]`
- **Across Anomaly Rates (`1%–20%`)**: `mean = -0.02542`, `std = 0.06539`, range `[-0.10288, 0.06166]`

## 4. Performance & Scalability Benchmarks

| Sample Size | Feature Eng (ms) | Train (ms) | Peak Train Mem (MB) | Single Predict (ms) | Batch Predict (ms) | Throughput (logs/s) | Artifact Load (ms) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 6.96 | 1636.98 | 0.675 | 5.354 | 17.45 | 5729.7 | 73.56 |
| 1000 | 44.96 | 1793.76 | 0.935 | 5.096 | 64.66 | 15465.8 | 84.03 |
| 5000 | 198.49 | 1820.67 | 1.435 | 4.951 | 262.55 | 19043.8 | 98.83 |

## 5. Limitations
- Offline synthetic benchmarks evaluate controlled distributions and cannot guarantee identical precision/recall on unseen production traffic.
- Unseen subtle anomalies (e.g. `200 OK` GET-with-body or stealth 4xx floods) yield lower recall (`~44.6%`) than known patterns.
- Per-user threshold calibration is required when anomaly prevalence varies across tenants.
