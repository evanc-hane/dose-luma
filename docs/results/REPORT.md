# Synthetic check-in evaluation

Single pass per method. Times are per utterance in milliseconds. The outage run replaces the model call with an immediate unavailable result. No provider latency is simulated. See [methodology](../EVALUATION.md).

## Historical

| Method | Accuracy | Macro F1 | Weighted F1 | Distress recall | False Taken | Coverage | Selective accuracy | Fallback | P50 | P95 | P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Legacy rules | 99.00% | 99.00% | 99.00% | 100.00% | 0.00% | 100.00% | 99.00% | 0.00% | 0.0075 | 0.0146 | 0.0235 |
| Guarded rules | 87.00% | 85.81% | 85.81% | 100.00% | 0.00% | 88.00% | 98.86% | 0.00% | 0.0216 | 0.0379 | 0.1170 |
| TF-IDF + LR | 73.00% | 72.36% | 72.36% | 100.00% | 7.50% | 100.00% | 73.00% | 0.00% | 0.5810 | 1.0337 | 1.3077 |
| Hybrid (outage) | 87.00% | 85.81% | 85.81% | 100.00% | 0.00% | 88.00% | 98.86% | 80.00% | 0.0202 | 0.0294 | 0.0470 |

![historical comparison](historical.svg)

### Legacy rules

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 20 | 20 | 0 | 0 | 0 | 0 | 0 |
| Refused | 1.000 | 1.000 | 1.000 | 20 | 0 | 20 | 0 | 0 | 0 | 0 |
| Delayed | 1.000 | 0.950 | 0.974 | 20 | 0 | 0 | 19 | 1 | 0 | 0 |
| Confused | 0.952 | 1.000 | 0.976 | 20 | 0 | 0 | 0 | 20 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 20 | 0 | 0 | 0 | 0 | 20 | 0 |

### Guarded rules

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.400 | 0.571 | 20 | 8 | 0 | 1 | 11 | 0 | 0 |
| Refused | 1.000 | 1.000 | 1.000 | 20 | 0 | 20 | 0 | 0 | 0 | 0 |
| Delayed | 0.950 | 0.950 | 0.950 | 20 | 0 | 0 | 19 | 1 | 0 | 0 |
| Confused | 0.625 | 1.000 | 0.769 | 20 | 0 | 0 | 0 | 20 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 20 | 0 | 0 | 0 | 0 | 20 | 0 |

### TF-IDF + LR

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 0.647 | 0.550 | 0.595 | 20 | 11 | 1 | 1 | 3 | 4 | 0 |
| Refused | 0.846 | 0.550 | 0.667 | 20 | 3 | 11 | 1 | 5 | 0 | 0 |
| Delayed | 0.842 | 0.800 | 0.821 | 20 | 2 | 0 | 16 | 2 | 0 | 0 |
| Confused | 0.600 | 0.750 | 0.667 | 20 | 1 | 1 | 1 | 15 | 2 | 0 |
| Distress | 0.769 | 1.000 | 0.870 | 20 | 0 | 0 | 0 | 0 | 20 | 0 |

### Hybrid (outage)

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.400 | 0.571 | 20 | 8 | 0 | 1 | 11 | 0 | 0 |
| Refused | 1.000 | 1.000 | 1.000 | 20 | 0 | 20 | 0 | 0 | 0 | 0 |
| Delayed | 0.950 | 0.950 | 0.950 | 20 | 0 | 0 | 19 | 1 | 0 | 0 |
| Confused | 0.625 | 1.000 | 0.769 | 20 | 0 | 0 | 0 | 20 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 20 | 0 | 0 | 0 | 0 | 20 | 0 |

## Challenge

| Method | Accuracy | Macro F1 | Weighted F1 | Distress recall | False Taken | Coverage | Selective accuracy | Fallback | P50 | P95 | P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Legacy rules | 38.16% | 44.00% | 37.23% | 16.67% | 51.56% | 100.00% | 38.16% | 0.00% | 0.0131 | 0.0342 | 0.0692 |
| Guarded rules | 94.74% | 94.15% | 94.78% | 100.00% | 0.00% | 60.53% | 93.48% | 0.00% | 0.0181 | 0.0330 | 0.0526 |
| TF-IDF + LR | 38.16% | 38.22% | 35.44% | 33.33% | 25.00% | 100.00% | 38.16% | 0.00% | 0.5792 | 0.9442 | 1.0193 |
| Hybrid (outage) | 94.74% | 94.15% | 94.78% | 100.00% | 0.00% | 60.53% | 93.48% | 84.21% | 0.0241 | 0.0521 | 0.0807 |

![challenge comparison](challenge.svg)

### Legacy rules

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 0.233 | 0.833 | 0.364 | 12 | 10 | 0 | 0 | 2 | 0 | 0 |
| Refused | 0.750 | 0.750 | 0.750 | 8 | 0 | 6 | 0 | 2 | 0 | 0 |
| Delayed | 0.833 | 0.417 | 0.556 | 12 | 2 | 1 | 5 | 4 | 0 | 0 |
| Confused | 0.353 | 0.188 | 0.245 | 32 | 25 | 0 | 1 | 6 | 0 | 0 |
| Distress | 1.000 | 0.167 | 0.286 | 12 | 6 | 1 | 0 | 3 | 2 | 0 |

### Guarded rules

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| Refused | 0.875 | 0.875 | 0.875 | 8 | 0 | 7 | 0 | 1 | 0 | 0 |
| Delayed | 0.846 | 0.917 | 0.880 | 12 | 0 | 1 | 11 | 0 | 0 | 0 |
| Confused | 0.968 | 0.938 | 0.952 | 32 | 0 | 0 | 2 | 30 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 12 | 0 | 0 | 0 | 0 | 12 | 0 |

### TF-IDF + LR

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 0.385 | 0.833 | 0.526 | 12 | 10 | 1 | 1 | 0 | 0 | 0 |
| Refused | 0.286 | 0.500 | 0.364 | 8 | 0 | 4 | 0 | 4 | 0 | 0 |
| Delayed | 0.357 | 0.417 | 0.385 | 12 | 2 | 2 | 5 | 1 | 2 | 0 |
| Confused | 0.500 | 0.188 | 0.273 | 32 | 9 | 7 | 6 | 6 | 4 | 0 |
| Distress | 0.400 | 0.333 | 0.364 | 12 | 5 | 0 | 2 | 1 | 4 | 0 |

### Hybrid (outage)

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| Refused | 0.875 | 0.875 | 0.875 | 8 | 0 | 7 | 0 | 1 | 0 | 0 |
| Delayed | 0.846 | 0.917 | 0.880 | 12 | 0 | 1 | 11 | 0 | 0 | 0 |
| Confused | 0.968 | 0.938 | 0.952 | 32 | 0 | 0 | 2 | 30 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 12 | 0 | 0 | 0 | 0 | 12 | 0 |

## Final

| Method | Accuracy | Macro F1 | Weighted F1 | Distress recall | False Taken | Coverage | Selective accuracy | Fallback | P50 | P95 | P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Legacy rules | 64.00% | 66.72% | 66.72% | 90.00% | 20.00% | 100.00% | 64.00% | 0.00% | 0.0103 | 0.0144 | 0.0221 |
| Guarded rules | 90.00% | 90.37% | 90.37% | 90.00% | 0.00% | 70.00% | 100.00% | 0.00% | 0.0177 | 0.0354 | 0.0559 |
| TF-IDF + LR | 54.00% | 51.67% | 51.67% | 80.00% | 7.50% | 100.00% | 54.00% | 0.00% | 0.5703 | 0.8222 | 0.9197 |
| Hybrid (outage) | 90.00% | 90.37% | 90.37% | 90.00% | 0.00% | 70.00% | 100.00% | 82.00% | 0.0221 | 0.0410 | 0.1101 |

![final comparison](final.svg)

### Legacy rules

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 0.467 | 0.700 | 0.560 | 10 | 7 | 0 | 0 | 3 | 0 | 0 |
| Refused | 1.000 | 0.700 | 0.824 | 10 | 0 | 7 | 0 | 3 | 0 | 0 |
| Delayed | 1.000 | 0.700 | 0.824 | 10 | 0 | 0 | 7 | 3 | 0 | 0 |
| Confused | 0.167 | 0.200 | 0.182 | 10 | 8 | 0 | 0 | 2 | 0 | 0 |
| Distress | 1.000 | 0.900 | 0.947 | 10 | 0 | 0 | 0 | 1 | 9 | 0 |

### Guarded rules

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| Refused | 1.000 | 0.700 | 0.824 | 10 | 0 | 7 | 0 | 3 | 0 | 0 |
| Delayed | 1.000 | 0.900 | 0.947 | 10 | 0 | 0 | 9 | 1 | 0 | 0 |
| Confused | 0.667 | 1.000 | 0.800 | 10 | 0 | 0 | 0 | 10 | 0 | 0 |
| Distress | 1.000 | 0.900 | 0.947 | 10 | 0 | 0 | 0 | 1 | 9 | 0 |

### TF-IDF + LR

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 0.750 | 0.900 | 0.818 | 10 | 9 | 0 | 0 | 0 | 1 | 0 |
| Refused | 0.375 | 0.300 | 0.333 | 10 | 2 | 3 | 3 | 2 | 0 | 0 |
| Delayed | 0.417 | 0.500 | 0.455 | 10 | 0 | 2 | 5 | 2 | 1 | 0 |
| Confused | 0.333 | 0.200 | 0.250 | 10 | 1 | 2 | 3 | 2 | 2 | 0 |
| Distress | 0.667 | 0.800 | 0.727 | 10 | 0 | 1 | 1 | 0 | 8 | 0 |

### Hybrid (outage)

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| Refused | 1.000 | 0.700 | 0.824 | 10 | 0 | 7 | 0 | 3 | 0 | 0 |
| Delayed | 1.000 | 0.900 | 0.947 | 10 | 0 | 0 | 9 | 1 | 0 | 0 |
| Confused | 0.667 | 1.000 | 0.800 | 10 | 0 | 0 | 0 | 10 | 0 | 0 |
| Distress | 1.000 | 0.900 | 0.947 | 10 | 0 | 0 | 0 | 1 | 9 | 0 |
