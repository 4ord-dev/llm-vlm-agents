"""Shared widget specs for tests."""

GUESS_SPEC = {
    "state": {"secret": 7, "guess": "", "hint": "Guess 1-10", "tries": 0},
    "root": {
        "type": "column",
        "children": [
            {"type": "text", "text": "{hint} (tries: {tries})"},
            {
                "type": "input",
                "bind": "guess",
                "on_submit": [
                    {"op": "add", "key": "tries", "expr": "1"},
                    {
                        "op": "if",
                        "cond": "int(guess) == secret",
                        "then": [{"op": "set", "key": "hint", "expr": "'Correct!'"}],
                        "else": [
                            {
                                "op": "set",
                                "key": "hint",
                                "expr": "'Higher' if int(guess) < secret else 'Lower'",
                            }
                        ],
                    },
                ],
            },
            {
                "type": "button",
                "label": "New game",
                "style": "primary",
                "on_click": [
                    {"op": "random_int", "key": "secret", "lo": 1, "hi": 10},
                    {"op": "set", "key": "tries", "expr": "0"},
                ],
            },
        ],
    },
}


NAIVE_SNAKE_SPEC = {
    "title": "Snake",
    "state": {"snake": [[5, 5], [5, 4]], "dir": "right", "score": 0},
    "timer": {"interval": 200, "action": "move"},
    "on_key": {"ArrowUp": "up"},
    "root": {
        "type": "column",
        "children": [
            {"type": "text", "content": "Score: {score}"},
            {
                "type": "grid",
                "rows": 10,
                "cols": 10,
                "content": "{r}",
                "onClick": [{"op": "set", "key": "dir", "expr": "'up'"}],
            },
            {"type": "button", "text": "Start", "on_click": []},
        ],
    },
}
