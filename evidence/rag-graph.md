# Evidence graph

The next step is chosen from the fragments just retrieved. A question does not
follow one fixed retrieve-then-answer path.

```mermaid
flowchart TD
  startNode[Start] --> classify
  classify -->|question is ambiguous| ask
  classify -->|topic is named| retrieve
  retrieve --> grade
  grade -->|retrieved text covers the question| draft
  grade -->|a tighter query may help| rewrite
  grade -->|the full source has the rest| readSource[read source]
  grade -->|nothing else to try| abstain
  rewrite --> retrieve
  readSource --> grade
  draft --> verify
  verify -->|citations are retrieved sources| doneNode[End]
  verify -->|citation was not retrieved| abstain
  ask --> doneNode
  abstain --> doneNode
```
