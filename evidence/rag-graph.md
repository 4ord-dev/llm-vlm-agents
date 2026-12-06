# Evidence graph

The next step is chosen from the fragments just retrieved. A question does not
follow one fixed retrieve-then-answer path. In `model` mode (default) a planner
model returns a typed `NextStep` after every search and Python guards it; in
`rules` mode (offline baseline) the keyword rules below pick the step.

```mermaid
flowchart TD
  startNode[Start] --> classify
  classify -->|rules: question is ambiguous| ask
  classify -->|topic is named| retrieve
  retrieve --> grade
  grade -->|answer: fragments state the facts| draft
  grade -->|search_again: new query| retrieve
  grade -->|rules: a tighter query may help| rewrite
  grade -->|the full source has the rest| readSource[read source]
  grade -->|ask: question too vague| ask
  grade -->|abstain: nothing else to try| abstain
  rewrite --> retrieve
  readSource --> grade
  draft --> verify
  verify -->|citations are retrieved sources| doneNode[End]
  verify -->|citation was not retrieved| abstain
  ask --> doneNode
  abstain --> doneNode
```
