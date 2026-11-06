from agent_project.markdown_tui import render_reply


def test_render_reply_headers_and_bold() -> None:
    rendered = render_reply("### **Files**\nHello **world**")
    assert "###" not in rendered
    assert "[bold]" in rendered
    assert "Files" in rendered
    assert "world" in rendered


def test_render_reply_lists_and_code() -> None:
    rendered = render_reply("- `/data/inbox.md`\n1. first")
    assert "•" in rendered
    assert "1." in rendered
    assert "reverse" in rendered
    assert "- `/data" not in rendered


def test_render_reply_escapes_markup_brackets() -> None:
    rendered = render_reply("See [link]")
    assert "\\[link]" in rendered


def test_render_reply_links_and_images() -> None:
    rendered = render_reply(
        "[Google](https://www.google.com)\n"
        "![Placeholder Image](https://via.placeholder.com/150)"
    )
    assert "[Google](https://www.google.com)" not in rendered
    assert "![" not in rendered
    assert "Google" in rendered
    assert "https://www.google.com" in rendered
    assert "Placeholder Image" in rendered
    assert "https://via.placeholder.com/150" in rendered
    assert "underline" in rendered


def test_render_reply_fenced_code() -> None:
    rendered = render_reply(
        "```python\ndef hello_world():\n    print(\"Hello, Markdown!\")\n```"
    )
    assert "```" not in rendered
    assert "python" in rendered
    assert "def hello_world():" in rendered
    assert "print" in rendered


def test_render_reply_tables() -> None:
    rendered = render_reply(
        "| Feature | Status | Notes |\n"
        "| :--- | :---: | ---: |\n"
        "| Markdown | Working | Left aligned |\n"
        "| Alignment | Testing | Center aligned |\n"
        "| Right Align | Done | Right aligned |"
    )
    assert "| :---" not in rendered
    assert "Feature" in rendered
    assert "Working" in rendered
    assert "Right aligned" in rendered
    assert "│" in rendered
