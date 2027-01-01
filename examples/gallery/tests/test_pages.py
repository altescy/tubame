from dataclasses import replace

import pytest
from tubame.core import Done, Key, KeyCode, Size
from tubame.testing import Pilot

from gallery.guide import GUIDES, PAGES
from gallery.main import THEMES, Action, Page, application, subscriptions
from gallery.pages import Draft, Pick, Preference, workflows


@pytest.mark.parametrize("width", [40, 80, 120, 160])
def test_live_and_source(width: int) -> None:
    app = application()
    size = Size(width, 24)
    for i, page in enumerate(PAGES):
        state = app.snapshot(replace(app.initial, page=i))
        assert page.__name__.title() in state.lines(size)[0]
        assert state.hit_test(size, 4, 1) == ("page",)
        for theme in range(len(THEMES)):
            assert state.model.theme == theme
            assert state.cells(size)[0][0].style.foreground == THEMES[theme].primary
            changed = app.send(state, Action.THEME)
            assert not isinstance(changed, Done)
            state = changed[0]
        source = app.send(state, Action.CODE)
        assert not isinstance(source, Done)
        assert not subscriptions(source[0].model)
        name = "task_editor" if page is workflows else page.__name__
        assert "def " + name in "\n".join(source[0].lines(size))


def test_events_and_subscription_ownership() -> None:
    app = application()
    state = app.start()
    for msg in (Page(3), False, Action.SYMBOLS):
        step = app.send(state, msg)
        assert not isinstance(step, Done)
        state = step[0]
    lines = "\n".join(state.lines(Size(80, 24)))
    assert "[ ] Alerts" in lines and "[OFF] Alerts" in lines
    assert [s.key for s in subscriptions(replace(state.model, page=6))] == ["frame"]
    assert not subscriptions(state.model)


def test_city_marks_are_shared_without_moving_focus() -> None:
    app = application()
    path = ("live", "collections", "list", "Tokyo")
    state = app.snapshot(replace(app.initial, page=4), focus=path)
    for selected in (True, False):
        step = app.key(state, "\r")
        assert not isinstance(step, Done)
        state = step[0]
        assert state.focus == path
        assert ("Tokyo" in state.model.sample.places) == selected
        assert "Osaka" in state.model.sample.places
        assert "".join(state.lines(Size(100, 24))).count("✓") == (6 if selected else 3)


def test_itinerary_and_page_picker() -> None:
    pilot = Pilot(application(), columns=40)
    pilot.expect_text("Next day")
    pilot.press(*([KeyCode.TAB] * 5), KeyCode.ENTER)
    pilot.expect_text("Day 2 of 5")
    pilot.press(Key("r", ctrl=True))
    pilot.expect_focus("browse", "pages", "0")
    pilot.press(KeyCode.TAB, KeyCode.ENTER)
    pilot.expect_focus("page")
    pilot.expect_text("Buttons")
    pilot.press(Key("r", ctrl=True))
    pilot.expect_focus("browse", "pages", "1")
    pilot.press(KeyCode.ESCAPE, Key("p", ctrl=True))
    assert pilot.state.model.sample.day == 1
    pilot.expect_text("Hakone")


def test_toolbar_and_display() -> None:
    pilot = Pilot(application(), columns=85, rows=21)
    toolbar = pilot.lines[1]
    pilot.click(toolbar.index("Next"), 1)
    pilot.expect_text("Buttons")
    pilot.click(toolbar.index("Prev"), 1)
    pilot.expect_text("Layouts")
    pilot.press(KeyCode.RIGHT, ">", KeyCode.LEFT, "<")
    pilot.expect_text("Layouts")
    pilot.click(toolbar.index("Display"), 1)
    pilot.expect_text("Display settings")
    pilot.press(Key("t", ctrl=True), KeyCode.TAB, KeyCode.ENTER, KeyCode.ESCAPE)
    assert pilot.state.model.ascii and pilot.state.model.theme == 1
    pilot.expect_text("Esc quit")


def test_preferences_preview_reset_and_apply() -> None:
    app = application()
    pilot = Pilot(replace(app, initial=replace(app.initial, page=8)), columns=85, rows=21)

    def click(text: str) -> None:
        y = next(i for i, line in enumerate(pilot.lines) if text in line)
        pilot.click(pilot.lines[y].index(text), y)

    click("Email alerts")
    assert pilot.state.model.sample.enabled
    pilot.expect_text("Unapplied edits")
    click("Reset edits")
    pilot.expect_text("Edits discarded")
    pilot.expect_focus("live", "preferences", "city")
    pilot.press(Key("a", ctrl=True))
    pilot.paste("Oslo")
    click("Air")
    click("Apply changes")
    pilot.expect_text("Trip updated: Oslo by Air")
    pilot.press(Key("n", ctrl=True))
    pilot.expect_text("Oslo")
    assert pilot.state.model.sample.draft is None


@pytest.mark.parametrize(("page", "label"), [(5, "Connected"), (8, "In use:"), (10, "Plan a route")])
def test_short_gallery_window(page: int, label: str) -> None:
    app = application()
    pilot = Pilot(replace(app, initial=replace(app.initial, page=page)), columns=85, rows=21)
    pilot.expect_text(label)
    pilot.expect_text("Esc quit")


@pytest.mark.parametrize("page", range(len(PAGES)))
def test_demo_shortcut_only_targets_interactive_pages(page: int) -> None:
    app = application()
    pilot = Pilot(replace(app, initial=replace(app.initial, page=page)))
    targets = [p for p in pilot.state.focus_paths() if p[0] == "live"]
    if targets:
        pilot.expect_text("Down")
        pilot.press(KeyCode.DOWN)
        expected = ("live", PAGES[page].__name__, *GUIDES[PAGES[page]].entry)
        assert expected in targets
        pilot.expect_focus(*expected)
    else:
        assert "Down" not in pilot.lines[-1]


def test_draft_follows_only_untouched_fields() -> None:
    pilot = Pilot(application())
    pilot.send(Page(8))
    pilot.send(Draft("Oslo", "Rail", True))
    pilot.send(Page(3))
    pilot.send(Pick("Air"))
    pilot.send(False)
    pilot.send(Page(8))
    assert pilot.state.model.sample.draft == Draft("Oslo", "Air", False)
    pilot.send(Preference.APPLY)
    assert pilot.state.model.sample.settings == Draft("Oslo", "Air", False)


def test_matching_changes_clear_pending_edits() -> None:
    pilot = Pilot(application())
    pilot.send(Draft("Tokyo", "Air", True))
    pilot.send(Pick("Air"))
    assert pilot.state.model.sample.draft is None
    assert pilot.state.model.sample.settings == Draft("Tokyo", "Air", True)


@pytest.mark.parametrize("width,height", [(40, 21), (80, 21), (85, 21), (120, 28)])
def test_each_exhibit_has_a_readable_guide(width: int, height: int) -> None:
    app = application()
    for index, (page, guide) in enumerate(GUIDES.items()):
        state = app.snapshot(replace(app.initial, page=index))
        lines = state.lines(Size(width, height))
        assert guide.insight in lines[-2]
        if width >= 80:
            copy = " ".join(" ".join(row[:28] for row in lines[3:-3]).split())
            for part in (
                guide.question,
                guide.explanation,
                "Try this",
                guide.experiment,
                "Built with",
                *guide.components,
            ):
                assert part in copy, (page.__name__, part, copy)
        else:
            assert page.__doc__ and any(page.__doc__ in line for line in lines)
            assert any(guide.experiment in line for line in lines)


def test_experiment_survives_resize_and_source_switch() -> None:
    pilot = Pilot(application(), columns=85, rows=21)
    pilot.send(Page(4))
    pilot.press(KeyCode.DOWN)
    pilot.expect_focus("live", "collections", "list", "Tokyo")
    pilot.press(KeyCode.ENTER)
    pilot.expect_text("Tokyo selected")
    pilot.expect_text("What links three views?")
    pilot.expect_text("Toggle Tokyo in the list.")
    pilot.resize(40, 21)
    pilot.expect_text("Three views share the same picks.")
    pilot.expect_text("Toggle Tokyo in the list.")
    pilot.press(Key("g", ctrl=True))
    pilot.expect_text("def collections")
    pilot.press(KeyCode.PAGE_DOWN)
    assert "def collections" not in "".join(pilot.lines)
    pilot.press(Key("g", ctrl=True))
    assert "Tokyo" in pilot.state.model.sample.places


def test_responsive_exhibit_reports_its_own_width() -> None:
    pilot = Pilot(application(), columns=84, rows=21)
    pilot.send(Page(9))
    pilot.expect_text("53 columns   /   Column")
    pilot.resize(85, 21)
    pilot.expect_text("54 columns   /   Row")
    assert any("Stop 1" in row and "Stop 3" in row for row in pilot.lines)


def test_choices_experiment_distinguishes_focus_from_selection() -> None:
    pilot = Pilot(application(), columns=85, rows=21)
    pilot.send(Page(3))
    pilot.press(KeyCode.DOWN, KeyCode.RIGHT, KeyCode.RIGHT)
    pilot.expect_focus("live", "choices", "tabs", "Air")
    assert pilot.state.model.sample.choice == "Rail"
    pilot.expect_text("Rail ✓")
    pilot.press(KeyCode.ENTER)
    pilot.expect_text("Air ✓")
    pilot.expect_text("Travel mode: Air")
    pilot.expect_text("When is a tab selected?")
