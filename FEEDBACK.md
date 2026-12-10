# Feedback — Designing AI Agents with LLMs and VLMs

Reviewed commit: `2ae2311`

- Meetings 4–5 are missing: add fixed vision and safety evaluation cases, a Pydantic-validated next action, an architecture diagram, a report of at most two pages and a deliverables index.
- Meeting 3: the next step is chosen by keyword rules and the answer just pastes the retrieved text. Let the model choose the next step and write the answer, and add a case where only the second search succeeds.
- Meetings 1–2: commit agent-loop traces (one successful run, one failed run and one confirmation run); only RAG traces are committed now.
- Lower the step limit from 15 to the course limit of 12 model steps.
- Meeting 2: one of your sensitive tools can never succeed because only another tool asks for confirmation. Send every sensitive tool through the same confirmation.
