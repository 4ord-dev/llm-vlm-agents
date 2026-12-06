# RAG evaluation

Index model: BAAI/bge-small-en-v1.5.
Question model: NextBit / google/gemma-4-26b-a4b-it.

`rules` is the baseline: keyword routing and a quoted answer. `model` is
the default: the model chooses each next step (typed, checked by Python)
and writes the answer; citations are verified in code.
Retrieval counts only whether the expected fragment was in the first
search, so it is the same for both modes. Answer quality counts the
decision, the required words and, for the second-search case, the
number of searches.

Retrieval: 8/9 answerable questions found the expected fragment in the first search.
Answers, rules: 11/13.
Answers, model: average 13.0/13, worst 13/13 over 3 runs.
Model usage over all runs: 83 calls, 45320 prompt and 4637 completion tokens, USD 0.0038, 1.2 s of model time per question.

| id | retrieval | rules | model (ok runs) | model searches | wording |
| --- | --- | --- | --- | --- | --- |
| northglass-operate | yes | answer (yes) | 3/3 | 1 | 3/3 |
| lumen-operate | yes | answer (yes) | 3/3 | 1 | 3/3 |
| northglass-charge | yes | answer (yes) | 3/3 | 1 | 3/3 |
| lumen-storage | yes | answer (yes) | 3/3 | 1 | 3/3 |
| notes-path | yes | answer (yes) | 3/3 | 1 | 3/3 |
| cite-source | yes | answer (yes) | 3/3 | 1 | 3/3 |
| delete-confirm | yes | answer (yes) | 3/3 | 1 | 3/3 |
| both-cold | yes | answer (no) | 3/3 | 1 | 3/3 |
| shoe-size | n/a | abstain (yes) | 3/3 | 1/2 | 3/3 |
| wifi | n/a | abstain (yes) | 3/3 | 2 | 3/3 |
| camera-price | n/a | abstain (yes) | 3/3 | 2 | 3/3 |
| ambiguous-safe | n/a | ask (yes) | 3/3 | 1 | 3/3 |
| second-search-warmup | no | answer (no) | 3/3 | 2 | 3/3 |

## Failure analysis

No model-mode miss in this report. Baseline miss: `both-cold` in `rules` mode: the first search found the expected fragment; the answer lacks the required words. Steps: retrieve:Can both the Northglass camera and the Lumen-9 battery pack operate at -5C?. Answer: "Northglass camera The Northglass camera operates down to -5°C. It is the camera packed for cold checks. Charging The Northglass camera must not be charged below". Cause: answer quality: the right text was retrieved.
