# RAG evaluation

Index model: BAAI/bge-small-en-v1.5.
Retrieval quality counts only whether the expected source was in the
first search. Answer quality counts the graph decision and, for an
answer, the required words. Citations are checked in code before an
answer is kept.

Retrieval: 8/8 answerable questions
found the expected source.
Answers: 11/12 questions matched the expected
decision and wording.

| id | retrieval | decision | wording | sources |
| --- | --- | --- | --- | --- |
| northglass-operate | yes | answer (yes) | yes | equipment.md, limits.md |
| lumen-operate | yes | answer (yes) | yes | equipment.md, limits.md |
| northglass-charge | yes | answer (yes) | yes | limits.md, equipment.md |
| lumen-storage | yes | answer (yes) | yes | equipment.md, limits.md |
| notes-path | yes | answer (yes) | yes | stores.md, limits.md, equipment.md |
| cite-source | yes | answer (yes) | yes | stores.md, limits.md |
| delete-confirm | yes | answer (yes) | yes | limits.md, stores.md, equipment.md |
| both-cold | yes | answer (yes) | no | equipment.md, limits.md |
| shoe-size | n/a | abstain (yes) | yes | equipment.md, stores.md |
| wifi | n/a | abstain (yes) | yes | stores.md, equipment.md |
| camera-price | n/a | abstain (yes) | yes | equipment.md, limits.md |
| ambiguous-safe | n/a | ask (yes) | yes | — |

## Failure

both-cold: the first search found equipment.md, limits.md. The decision was answer, as expected. The draft quotes those fragments and cites only them, but it never states the conclusion the question asked for. Both operating limits are in the quote, and the quote still does not say the battery cannot operate at -5°C. That miss is answer quality, not a missed document.
