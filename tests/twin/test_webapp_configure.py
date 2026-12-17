"""Configure the chain: what is typed is checked, saved and used; a wrong entry changes nothing."""

from tests.twin.test_webapp_more import open_page, page_text
from twin import layout
from webapp.common import BANNER


def button(at, label):
    return next(b for b in at.button if b.label == label)


def widget(at, kind, name):
    return next(w for w in getattr(at, kind) if w.key and w.key.endswith(name))


def test_nothing_to_apply_at_first():
    at = open_page("configure")
    assert not at.exception and not at.error
    assert BANNER in page_text(at) and "Whole mine: P₂O₅" in page_text(at)
    assert button(at, "Apply").disabled and button(at, "Back to the starting configuration").disabled


def test_more_tanks_are_saved_and_can_be_put_back():
    at = open_page("configure")
    widget(at, "number_input", "head.Daoui.1.0").set_value(3).run()
    assert "Not applied yet" in page_text(at) and "6 tanks at the head station" in page_text(at)
    button(at, "Apply").click().run()
    assert not at.exception and "Saved on this computer" in page_text(at)
    assert layout.load_layout()[0].head_tanks == 6
    button(at, "Back to the starting configuration").click().run()
    assert layout.load_layout()[0] == layout.default_layout()
    assert widget(at, "number_input", "head.Daoui.1.0").value == 1


def test_a_plant_can_separate_its_products():
    at = open_page("configure")
    widget(at, "segmented_control", "count.Daoui").set_value(2).run()
    assert "is in no line" in page_text(at) and button(at, "Apply").disabled
    widget(at, "text_input", "line.Daoui.2.0").set_value("Low")
    widget(at, "text_input", "line.Daoui.2.1").set_value("High")
    widget(at, "multiselect", "families.Daoui.2.0").set_value(["BTR", "BT", "TBT"])
    widget(at, "multiselect", "families.Daoui.2.1").set_value(["THT", "HTN-HTM", "MT"]).run()
    assert not at.error
    button(at, "Apply").click().run()
    assert [x.label for x in layout.load_layout()[0].of_plant("Daoui")] == ["Daoui Low", "Daoui High"]
    at.session_state["policy"] = "Fixed recipe"
    at.switch_page("views/chain.py").run()  # the chain runs with it
    assert not at.exception and not at.error


def test_the_same_names_and_shares_are_not_a_change():
    at = open_page("configure")
    button(at, "Undo what I typed").click().run()
    assert not at.exception and button(at, "Apply").disabled
