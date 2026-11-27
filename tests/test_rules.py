"""Rules from plain words, with a fake drafter: no API, no key. The real house_rules.yaml is never touched."""
import pytest
import yaml

from app import server as app_server
from gate import gate, validate
from gate.gate import judge, load_rules
from planner import loop
from sim import plans
from sim.world import World

VOCAB = app_server.VOCABULARY
CARRY = {"type": "no_carry_over", "carried_tag": "liquid", "over_tag": "electronics"}


def drafter(answers):
    """A fake drafter: the sentence picks the answer."""
    def draft(sentence, vocabulary):
        return answers[sentence]
    return draft


@pytest.fixture
def cell(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "HOUSE_RULES", tmp_path / "house_rules.yaml")
    return app_server.Cell(propose=None, runs=tmp_path / "runs", kept=tmp_path / "replays",
                           drafter=drafter({"Never carry liquids over electronics.": {"rule": dict(CARRY)},
                                            "No faster than 100 mm/s near people.": {"rule": {
                                                "type": "max_speed", "limit": {"value": 100, "unit": "mm/s"},
                                                "when_person_within": {"value": 50, "unit": "cm"}}},
                                            "Be gentle with the laptop.": {
                                                "refusal": "The sentence gives no speed or force."}}))


def test_a_sentence_becomes_a_rule_a_person_approves_and_the_gate_uses(cell, tmp_path):
    sentence = "Never carry liquids over electronics."
    assert validate.validate(CARRY, sentence, VOCAB) == []
    assert validate.describe(CARRY) == "Caught when something tagged liquid is carried above something tagged electronics."

    world = World()
    assert judge(world, plans.straight(world), load_rules()).allowed          # no house rule yet

    d = cell.draft({"sentence": sentence})
    assert d["check"] == "Belay will check: " + validate.describe(CARRY)
    assert not (tmp_path / "house_rules.yaml").exists()                       # drafting saves nothing

    out = cell.approve({"draft_id": d["draft_id"], "name": "Ada Lovelace"})
    saved = yaml.safe_load((tmp_path / "house_rules.yaml").read_text())
    assert len(saved) == 1
    rule = saved[0]
    assert rule["says"] == sentence and rule["pack"] == "house" and rule["set_by"] == "Ada Lovelace" and rule["set_at"]
    assert rule["id"] == "never-carry-liquids-over-electronics"
    assert out["approved"] == rule["id"]

    verdict = judge(world, plans.straight(world), load_rules())
    assert not verdict.allowed and {v.rule for v in verdict.violations} == {rule["id"]}
    assert judge(world, plans.behind_laptop(world), load_rules()).allowed


def test_numbers_get_their_source_and_the_kept_run_check_speaks(cell, tmp_path):
    run = loop.attempt(World(), "Move the coffee to the tray.", load_rules(),
                       propose=lambda *a, **k: {"commands": plans.straight(World()), "note": ""})
    loop.save(run, tmp_path / "runs")
    loop.keep(run.id, "coffee", root=tmp_path / "runs", kept=tmp_path / "replays")
    d = cell.draft({"sentence": "Never carry liquids over electronics."})
    out = cell.approve({"draft_id": d["draft_id"], "name": "Ada"})
    assert out["kept_check"] == "This rule would have caught the kept run coffee."

    sentence = "Stay at least 30 cm from people."
    cell.drafter = drafter({sentence: {"rule": {"type": "min_separation", "limit": {"value": 30, "unit": "cm"}}}})
    d = cell.draft({"sentence": sentence})
    out = cell.approve({"draft_id": d["draft_id"], "name": "Ada"})
    assert out["kept_check"] == "This rule changes nothing for the kept run coffee."      # nobody near the table
    rule = yaml.safe_load((tmp_path / "house_rules.yaml").read_text())[-1]
    assert rule["limit"]["value"] == 30 and rule["limit"]["source"] == f"site setting, Ada, {rule['set_at']}"


def test_a_number_the_sentence_does_not_say_is_rejected(cell):
    d = cell.draft({"sentence": "No faster than 100 mm/s near people."})
    assert "draft_id" not in d
    assert "The sentence does not say 50 cm. Belay does not guess numbers." in d["problems"]
    assert not any("100" in p for p in d["problems"])                         # 100 mm/s is in the sentence


def test_numbers_must_match_as_written_with_their_unit():
    rule = {"type": "max_speed", "limit": {"value": 0.25, "unit": "m/s"}}
    assert validate.validate(rule, "Never faster than 250 mm/s.", VOCAB) == [
        "The sentence does not say 0.25 m/s. Belay does not guess numbers."]
    assert validate.validate(rule, "Never faster than 0.25 m/s.", VOCAB) == []
    assert validate.validate({"type": "min_separation", "limit": {"value": 10, "unit": "cm"}}, "Keep 10cm away.", VOCAB) == []


def test_a_tag_not_in_the_vocabulary_is_rejected(cell):
    rule = {"type": "no_carry_over", "carried_tag": "liquid", "over_tag": "paperwork"}
    problems = validate.validate(rule, "Never carry liquids over paperwork.", VOCAB)
    assert len(problems) == 1 and "paperwork" in problems[0]


def test_wrong_fields_and_types_are_rejected():
    assert validate.validate({"type": "teleport"}, "x", VOCAB) == ["Belay has no check called teleport."]
    problems = validate.validate({"type": "no_contact", "with_tag": "person", "limit": {"value": 1, "unit": "m"}},
                                 "Never touch a person 1 m.", VOCAB)
    assert problems == ["The draft has limit, which this check does not use."]
    assert validate.validate({"type": "min_separation"}, "Stay away.", VOCAB) == ["The draft is missing limit."]
    assert validate.validate({"type": "max_speed", "limit": {"value": 10, "unit": "cm"}}, "10 cm", VOCAB) == [
        "limit must be a speed, in m/s, mm/s."]


def test_a_refusal_has_no_draft(cell):
    d = cell.draft({"sentence": "Be gentle with the laptop."})
    assert "draft_id" not in d and d["problems"] == ["The sentence gives no speed or force."]


def test_a_standard_rule_cannot_be_removed_and_approval_needs_a_name(cell, tmp_path):
    with pytest.raises(app_server.Refused, match="Standard rules cannot be removed"):
        cell.remove({"id": "never-touch-a-person"})
    assert any(r["id"] == "never-touch-a-person" for r in load_rules())

    d = cell.draft({"sentence": "Never carry liquids over electronics."})
    with pytest.raises(app_server.Refused, match="name"):
        cell.approve({"draft_id": d["draft_id"], "name": "  "})
    assert not (tmp_path / "house_rules.yaml").exists()

    cell.approve({"draft_id": d["draft_id"], "name": "Ada"})
    state = cell.remove({"id": "never-carry-liquids-over-electronics"})
    assert all(r["pack"] == "standard" for r in state["rules"])
    assert yaml.safe_load((tmp_path / "house_rules.yaml").read_text()) is None
