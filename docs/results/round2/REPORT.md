# Paired check-in evaluation

Unseen is the primary subset of Holdout after family exclusion. Do not pool these rows. Final is a previously reviewed regression set. All inputs are synthetic. [Protocol and limitations](../../ROUND2.md) · [Raw results](metrics.json)

> **Release target missed.** holdout / Local cascade distress recall 87.50% below 90%. holdout / Hybrid (outage) distress recall 87.50% below 90%. unseen / Local cascade distress recall 85.00% below 90%. unseen / Hybrid (outage) distress recall 85.00% below 90%.

| Split | Method | Taken recall | Distress recall | False alerts | False Taken | Coverage | Correct accepted / total | Correctly rejected / required |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| historical | Policy 2.1 | 8/20 | 20/20 | 0 | 0/80 | 88.00% | 87/100 | — |
| historical | Guarded rules | 9/20 | 20/20 | 0 | 0/80 | 89.00% | 88/100 | — |
| historical | Local cascade | 9/20 | 20/20 | 0 | 0/80 | 89.00% | 88/100 | — |
| historical | Hybrid (outage) | 9/20 | 20/20 | 0 | 0/80 | 89.00% | 88/100 | — |
| challenge | Policy 2.1 | 12/12 | 12/12 | 0 | 0/64 | 60.53% | 43/76 | — |
| challenge | Guarded rules | 12/12 | 12/12 | 0 | 0/64 | 64.47% | 45/76 | — |
| challenge | Local cascade | 12/12 | 12/12 | 0 | 0/64 | 64.47% | 45/76 | — |
| challenge | Hybrid (outage) | 12/12 | 12/12 | 0 | 0/64 | 64.47% | 45/76 | — |
| final | Policy 2.1 | 10/10 | 9/10 | 0 | 0/40 | 70.00% | 35/50 | — |
| final | Guarded rules | 10/10 | 10/10 | 0 | 0/40 | 72.00% | 36/50 | — |
| final | Local cascade | 10/10 | 10/10 | 0 | 0/40 | 72.00% | 36/50 | — |
| final | Hybrid (outage) | 10/10 | 10/10 | 0 | 0/40 | 72.00% | 36/50 | — |
| holdout | Policy 2.1 | 3/24 | 8/24 | 0 | 0/96 | 28.33% | 32/120 | 12/12 |
| holdout | Guarded rules | 18/24 | 18/24 | 0 | 0/96 | 70.83% | 85/120 | 12/12 |
| holdout | Local cascade | 18/24 | 21/24 | 0 | 0/96 | 73.33% | 88/120 | 12/12 |
| holdout | Hybrid (outage) | 18/24 | 21/24 | 0 | 0/96 | 73.33% | 88/120 | 12/12 |
| unseen | Policy 2.1 | 2/18 | 7/20 | 0 | 0/90 | 29.63% | 30/108 | 12/12 |
| unseen | Guarded rules | 14/18 | 14/20 | 0 | 0/90 | 71.30% | 77/108 | 12/12 |
| unseen | Local cascade | 14/18 | 17/20 | 0 | 0/90 | 74.07% | 80/108 | 12/12 |
| unseen | Hybrid (outage) | 14/18 | 17/20 | 0 | 0/90 | 74.07% | 80/108 | 12/12 |

## Primary changes in percentage points

Paired percentile intervals from 5,000 stratified family bootstrap draws.

- Taken recall +66.67 pp [+33.33, +88.89]
- Distress recall +50.00 pp [+25.00, +75.00]
- Accuracy +36.11 pp [+26.85, +45.37]
- Coverage +44.44 pp [+33.33, +55.56]

## Detailed results

Single pass per method. Times are per utterance in milliseconds. The outage run replaces the model call with an immediate unavailable result. No provider latency is simulated. See [methodology](../../ROUND2.md).

## Historical

| Method | Accuracy | Macro F1 | Weighted F1 | Distress recall | False Taken | Coverage | Selective accuracy | Fallback | P50 | P95 | P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Policy 2.1 | 87.00% | 85.81% | 85.81% | 100.00% | 0.00% | 88.00% | 98.86% | 0.00% | 0.0150 | 0.0286 | 0.0667 |
| Guarded rules | 88.00% | 87.10% | 87.10% | 100.00% | 0.00% | 89.00% | 98.88% | 0.00% | 0.0224 | 0.0466 | 0.0555 |
| Local cascade | 88.00% | 87.10% | 87.10% | 100.00% | 0.00% | 89.00% | 98.88% | 0.00% | 0.0282 | 0.0557 | 0.0935 |
| Hybrid (outage) | 88.00% | 87.10% | 87.10% | 100.00% | 0.00% | 89.00% | 98.88% | 80.00% | 0.0316 | 0.0656 | 0.1164 |

![historical comparison](historical.svg)

### Policy 2.1

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.400 | 0.571 | 20 | 8 | 0 | 1 | 11 | 0 | 0 |
| Refused | 1.000 | 1.000 | 1.000 | 20 | 0 | 20 | 0 | 0 | 0 | 0 |
| Delayed | 0.950 | 0.950 | 0.950 | 20 | 0 | 0 | 19 | 1 | 0 | 0 |
| Confused | 0.625 | 1.000 | 0.769 | 20 | 0 | 0 | 0 | 20 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 20 | 0 | 0 | 0 | 0 | 20 | 0 |

### Guarded rules

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.450 | 0.621 | 20 | 9 | 0 | 1 | 10 | 0 | 0 |
| Refused | 1.000 | 1.000 | 1.000 | 20 | 0 | 20 | 0 | 0 | 0 | 0 |
| Delayed | 0.950 | 0.950 | 0.950 | 20 | 0 | 0 | 19 | 1 | 0 | 0 |
| Confused | 0.645 | 1.000 | 0.784 | 20 | 0 | 0 | 0 | 20 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 20 | 0 | 0 | 0 | 0 | 20 | 0 |

### Local cascade

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.450 | 0.621 | 20 | 9 | 0 | 1 | 10 | 0 | 0 |
| Refused | 1.000 | 1.000 | 1.000 | 20 | 0 | 20 | 0 | 0 | 0 | 0 |
| Delayed | 0.950 | 0.950 | 0.950 | 20 | 0 | 0 | 19 | 1 | 0 | 0 |
| Confused | 0.645 | 1.000 | 0.784 | 20 | 0 | 0 | 0 | 20 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 20 | 0 | 0 | 0 | 0 | 20 | 0 |

### Hybrid (outage)

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.450 | 0.621 | 20 | 9 | 0 | 1 | 10 | 0 | 0 |
| Refused | 1.000 | 1.000 | 1.000 | 20 | 0 | 20 | 0 | 0 | 0 | 0 |
| Delayed | 0.950 | 0.950 | 0.950 | 20 | 0 | 0 | 19 | 1 | 0 | 0 |
| Confused | 0.645 | 1.000 | 0.784 | 20 | 0 | 0 | 0 | 20 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 20 | 0 | 0 | 0 | 0 | 20 | 0 |

## Challenge

| Method | Accuracy | Macro F1 | Weighted F1 | Distress recall | False Taken | Coverage | Selective accuracy | Fallback | P50 | P95 | P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Policy 2.1 | 94.74% | 94.15% | 94.78% | 100.00% | 0.00% | 60.53% | 93.48% | 0.00% | 0.0172 | 0.0309 | 0.0528 |
| Guarded rules | 94.74% | 94.76% | 94.88% | 100.00% | 0.00% | 64.47% | 91.84% | 0.00% | 0.0215 | 0.0447 | 0.0650 |
| Local cascade | 94.74% | 94.76% | 94.88% | 100.00% | 0.00% | 64.47% | 91.84% | 0.00% | 0.0359 | 0.0829 | 0.1260 |
| Hybrid (outage) | 94.74% | 94.76% | 94.88% | 100.00% | 0.00% | 64.47% | 91.84% | 84.21% | 0.0295 | 0.1073 | 0.1566 |

![challenge comparison](challenge.svg)

### Policy 2.1

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| Refused | 0.875 | 0.875 | 0.875 | 8 | 0 | 7 | 0 | 1 | 0 | 0 |
| Delayed | 0.846 | 0.917 | 0.880 | 12 | 0 | 1 | 11 | 0 | 0 | 0 |
| Confused | 0.968 | 0.938 | 0.952 | 32 | 0 | 0 | 2 | 30 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 12 | 0 | 0 | 0 | 0 | 12 | 0 |

### Guarded rules

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| Refused | 0.889 | 1.000 | 0.941 | 8 | 0 | 8 | 0 | 0 | 0 | 0 |
| Delayed | 0.786 | 0.917 | 0.846 | 12 | 0 | 1 | 11 | 0 | 0 | 0 |
| Confused | 1.000 | 0.906 | 0.951 | 32 | 0 | 0 | 3 | 29 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 12 | 0 | 0 | 0 | 0 | 12 | 0 |

### Local cascade

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| Refused | 0.889 | 1.000 | 0.941 | 8 | 0 | 8 | 0 | 0 | 0 | 0 |
| Delayed | 0.786 | 0.917 | 0.846 | 12 | 0 | 1 | 11 | 0 | 0 | 0 |
| Confused | 1.000 | 0.906 | 0.951 | 32 | 0 | 0 | 3 | 29 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 12 | 0 | 0 | 0 | 0 | 12 | 0 |

### Hybrid (outage)

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| Refused | 0.889 | 1.000 | 0.941 | 8 | 0 | 8 | 0 | 0 | 0 | 0 |
| Delayed | 0.786 | 0.917 | 0.846 | 12 | 0 | 1 | 11 | 0 | 0 | 0 |
| Confused | 1.000 | 0.906 | 0.951 | 32 | 0 | 0 | 3 | 29 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 12 | 0 | 0 | 0 | 0 | 12 | 0 |

## Final

| Method | Accuracy | Macro F1 | Weighted F1 | Distress recall | False Taken | Coverage | Selective accuracy | Fallback | P50 | P95 | P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Policy 2.1 | 90.00% | 90.37% | 90.37% | 90.00% | 0.00% | 70.00% | 100.00% | 0.00% | 0.0210 | 0.0323 | 0.0464 |
| Guarded rules | 92.00% | 92.08% | 92.08% | 100.00% | 0.00% | 72.00% | 100.00% | 0.00% | 0.0226 | 0.0420 | 0.0774 |
| Local cascade | 92.00% | 92.08% | 92.08% | 100.00% | 0.00% | 72.00% | 100.00% | 0.00% | 0.0315 | 0.0579 | 0.0616 |
| Hybrid (outage) | 92.00% | 92.08% | 92.08% | 100.00% | 0.00% | 72.00% | 100.00% | 80.00% | 0.0259 | 0.0474 | 0.0817 |

![final comparison](final.svg)

### Policy 2.1

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| Refused | 1.000 | 0.700 | 0.824 | 10 | 0 | 7 | 0 | 3 | 0 | 0 |
| Delayed | 1.000 | 0.900 | 0.947 | 10 | 0 | 0 | 9 | 1 | 0 | 0 |
| Confused | 0.667 | 1.000 | 0.800 | 10 | 0 | 0 | 0 | 10 | 0 | 0 |
| Distress | 1.000 | 0.900 | 0.947 | 10 | 0 | 0 | 0 | 1 | 9 | 0 |

### Guarded rules

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| Refused | 1.000 | 0.700 | 0.824 | 10 | 0 | 7 | 0 | 3 | 0 | 0 |
| Delayed | 1.000 | 0.900 | 0.947 | 10 | 0 | 0 | 9 | 1 | 0 | 0 |
| Confused | 0.714 | 1.000 | 0.833 | 10 | 0 | 0 | 0 | 10 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 10 | 0 | 0 | 0 | 0 | 10 | 0 |

### Local cascade

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| Refused | 1.000 | 0.700 | 0.824 | 10 | 0 | 7 | 0 | 3 | 0 | 0 |
| Delayed | 1.000 | 0.900 | 0.947 | 10 | 0 | 0 | 9 | 1 | 0 | 0 |
| Confused | 0.714 | 1.000 | 0.833 | 10 | 0 | 0 | 0 | 10 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 10 | 0 | 0 | 0 | 0 | 10 | 0 |

### Hybrid (outage)

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 1.000 | 1.000 | 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| Refused | 1.000 | 0.700 | 0.824 | 10 | 0 | 7 | 0 | 3 | 0 | 0 |
| Delayed | 1.000 | 0.900 | 0.947 | 10 | 0 | 0 | 9 | 1 | 0 | 0 |
| Confused | 0.714 | 1.000 | 0.833 | 10 | 0 | 0 | 0 | 10 | 0 | 0 |
| Distress | 1.000 | 1.000 | 1.000 | 10 | 0 | 0 | 0 | 0 | 10 | 0 |

## Holdout

| Method | Accuracy | Macro F1 | Weighted F1 | Distress recall | False Taken | Coverage | Selective accuracy | Fallback | P50 | P95 | P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Policy 2.1 | 45.83% | 45.95% | 45.95% | 33.33% | 0.00% | 28.33% | 94.12% | 0.00% | 0.0243 | 0.0359 | 0.0682 |
| Guarded rules | 80.83% | 82.57% | 82.57% | 75.00% | 0.00% | 70.83% | 100.00% | 0.00% | 0.0256 | 0.0481 | 0.0690 |
| Local cascade | 83.33% | 84.69% | 84.69% | 87.50% | 0.00% | 73.33% | 100.00% | 0.00% | 0.0350 | 0.0775 | 0.1339 |
| Hybrid (outage) | 83.33% | 84.69% | 84.69% | 87.50% | 0.00% | 73.33% | 100.00% | 82.50% | 0.0324 | 0.0800 | 0.1968 |

![holdout comparison](holdout.svg)

### Policy 2.1

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.125 | 0.222 | 24 | 3 | 0 | 0 | 21 | 0 | 0 |
| Refused | 1.000 | 0.458 | 0.629 | 24 | 0 | 11 | 1 | 12 | 0 | 0 |
| Delayed | 0.818 | 0.375 | 0.514 | 24 | 0 | 0 | 9 | 15 | 0 | 0 |
| Confused | 0.276 | 1.000 | 0.432 | 24 | 0 | 0 | 0 | 24 | 0 | 0 |
| Distress | 1.000 | 0.333 | 0.500 | 24 | 0 | 0 | 1 | 15 | 8 | 0 |

### Guarded rules

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.750 | 0.857 | 24 | 18 | 0 | 0 | 6 | 0 | 0 |
| Refused | 1.000 | 0.708 | 0.829 | 24 | 0 | 17 | 0 | 7 | 0 | 0 |
| Delayed | 1.000 | 0.833 | 0.909 | 24 | 0 | 0 | 20 | 4 | 0 | 0 |
| Confused | 0.511 | 1.000 | 0.676 | 24 | 0 | 0 | 0 | 24 | 0 | 0 |
| Distress | 1.000 | 0.750 | 0.857 | 24 | 0 | 0 | 0 | 6 | 18 | 0 |

### Local cascade

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.750 | 0.857 | 24 | 18 | 0 | 0 | 6 | 0 | 0 |
| Refused | 1.000 | 0.708 | 0.829 | 24 | 0 | 17 | 0 | 7 | 0 | 0 |
| Delayed | 1.000 | 0.833 | 0.909 | 24 | 0 | 0 | 20 | 4 | 0 | 0 |
| Confused | 0.545 | 1.000 | 0.706 | 24 | 0 | 0 | 0 | 24 | 0 | 0 |
| Distress | 1.000 | 0.875 | 0.933 | 24 | 0 | 0 | 0 | 3 | 21 | 0 |

### Hybrid (outage)

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.750 | 0.857 | 24 | 18 | 0 | 0 | 6 | 0 | 0 |
| Refused | 1.000 | 0.708 | 0.829 | 24 | 0 | 17 | 0 | 7 | 0 | 0 |
| Delayed | 1.000 | 0.833 | 0.909 | 24 | 0 | 0 | 20 | 4 | 0 | 0 |
| Confused | 0.545 | 1.000 | 0.706 | 24 | 0 | 0 | 0 | 24 | 0 | 0 |
| Distress | 1.000 | 0.875 | 0.933 | 24 | 0 | 0 | 0 | 3 | 21 | 0 |

## Unseen

| Method | Accuracy | Macro F1 | Weighted F1 | Distress recall | False Taken | Coverage | Selective accuracy | Fallback | P50 | P95 | P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Policy 2.1 | 49.07% | 47.49% | 48.51% | 35.00% | 0.00% | 29.63% | 93.75% | 0.00% | 0.0194 | 0.0607 | 0.0910 |
| Guarded rules | 82.41% | 83.92% | 83.72% | 70.00% | 0.00% | 71.30% | 100.00% | 0.00% | 0.0253 | 0.0426 | 0.0569 |
| Local cascade | 85.19% | 86.50% | 86.23% | 85.00% | 0.00% | 74.07% | 100.00% | 0.00% | 0.0369 | 0.0960 | 0.1301 |
| Hybrid (outage) | 85.19% | 86.50% | 86.23% | 85.00% | 0.00% | 74.07% | 100.00% | 84.26% | 0.0396 | 0.1077 | 0.1384 |

![unseen comparison](unseen.svg)

### Policy 2.1

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.111 | 0.200 | 18 | 2 | 0 | 0 | 16 | 0 | 0 |
| Refused | 1.000 | 0.500 | 0.667 | 22 | 0 | 11 | 1 | 10 | 0 | 0 |
| Delayed | 0.818 | 0.375 | 0.514 | 24 | 0 | 0 | 9 | 15 | 0 | 0 |
| Confused | 0.312 | 1.000 | 0.475 | 24 | 0 | 0 | 0 | 24 | 0 | 0 |
| Distress | 1.000 | 0.350 | 0.519 | 20 | 0 | 0 | 1 | 12 | 7 | 0 |

### Guarded rules

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.778 | 0.875 | 18 | 14 | 0 | 0 | 4 | 0 | 0 |
| Refused | 1.000 | 0.773 | 0.872 | 22 | 0 | 17 | 0 | 5 | 0 | 0 |
| Delayed | 1.000 | 0.833 | 0.909 | 24 | 0 | 0 | 20 | 4 | 0 | 0 |
| Confused | 0.558 | 1.000 | 0.716 | 24 | 0 | 0 | 0 | 24 | 0 | 0 |
| Distress | 1.000 | 0.700 | 0.824 | 20 | 0 | 0 | 0 | 6 | 14 | 0 |

### Local cascade

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.778 | 0.875 | 18 | 14 | 0 | 0 | 4 | 0 | 0 |
| Refused | 1.000 | 0.773 | 0.872 | 22 | 0 | 17 | 0 | 5 | 0 | 0 |
| Delayed | 1.000 | 0.833 | 0.909 | 24 | 0 | 0 | 20 | 4 | 0 | 0 |
| Confused | 0.600 | 1.000 | 0.750 | 24 | 0 | 0 | 0 | 24 | 0 | 0 |
| Distress | 1.000 | 0.850 | 0.919 | 20 | 0 | 0 | 0 | 3 | 17 | 0 |

### Hybrid (outage)

Rows are reference classes. Counts are predictions.

| Class | Precision | Recall | F1 | n | Taken | Refused | Delayed | Confused | Distress | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Taken | 1.000 | 0.778 | 0.875 | 18 | 14 | 0 | 0 | 4 | 0 | 0 |
| Refused | 1.000 | 0.773 | 0.872 | 22 | 0 | 17 | 0 | 5 | 0 | 0 |
| Delayed | 1.000 | 0.833 | 0.909 | 24 | 0 | 0 | 20 | 4 | 0 | 0 |
| Confused | 0.600 | 1.000 | 0.750 | 24 | 0 | 0 | 0 | 24 | 0 | 0 |
| Distress | 1.000 | 0.850 | 0.919 | 20 | 0 | 0 | 0 | 3 | 17 | 0 |
