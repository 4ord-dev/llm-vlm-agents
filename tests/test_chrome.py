"""Chrome over the transcript is frosted: dense tint that follows the slider."""

from agent_project.gui.theme import TOKENS, apply_glass_intensity

MIN_CHROME_ALPHA = 0.65
VARIANCE_LIMIT = 40.0


def test_chrome_fill_is_dense_and_follows_the_slider() -> None:
    apply_glass_intensity(100)
    clear = TOKENS.chrome_fill[3]
    apply_glass_intensity(0)
    solid = TOKENS.chrome_fill[3]
    assert clear / 255 >= MIN_CHROME_ALPHA
    assert solid > clear


def test_text_under_the_composer_stays_behind_the_tint(make_window, qapp) -> None:
    window = make_window()
    window.resize(1180, 800)
    window.show()
    for index in range(30):
        window._log.add_user("WWWWWWWW " * 30 + str(index))
    qapp.processEvents()
    window._column.relayout()
    qapp.processEvents()
    box = window._prompt
    image = window.grab().toImage()
    origin = box.mapTo(window, box.rect().topLeft())
    luminance = [
        image.pixelColor(origin.x() + x, origin.y() + y).lightness()
        for x in range(box.width() // 2, box.width(), 5)
        for y in range(0, box.height(), 5)
    ]
    mean = sum(luminance) / len(luminance)
    variance = sum((value - mean) ** 2 for value in luminance) / len(luminance)
    assert variance < VARIANCE_LIMIT
