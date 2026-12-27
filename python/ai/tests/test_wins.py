"""Tests for the wins-report command (``python/ai/wins.py``).

No checkpoint, torch, or native library is required: the command only reads the
win JSON archives, the model ``config.json``, and the C++ level-title table.
"""
import importlib.util
import json
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "wins.py"
_spec = importlib.util.spec_from_file_location("wins", MODULE_PATH)
wins = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wins)


def _repo(tmp_path):
    source = tmp_path / "cpp" / "game" / "original_exe_data.cpp"
    source.parent.mkdir(parents=True)
    source.write_text(
        "const OriginalLevelData kOriginalLevels[2] = {\n"
        '  {"tod1", "spcman", "Space Man", "origam6.xmi"}, // 61\n'
        '  {"tod2", "WISE", "Wise Men", "origam10.xmi"}, // 62\n'
        "};\n", encoding="utf-8")
    return tmp_path


def _model(tmp_path):
    model = tmp_path / "models" / "_triage3" / "s2500"
    (model / "wins").mkdir(parents=True)
    (model / "config.json").write_text(json.dumps({
        "training_seed_start": 1, "training_seed_end": 3999999999,
        "evaluation_seed_start": 4000000000, "evaluation_seed_end": 4000000095}))
    return model


def _win(model, level, difficulty, seed, ticks, actions=3):
    payload = {"level": level, "difficulty": difficulty, "seed": seed,
               "completion_ticks": ticks, "primitives": [{} for _ in range(actions)]}
    (model / "wins" / ("win-l%d-d%d-s%d.json" % (level, difficulty, seed))).write_text(
        json.dumps(payload))


def test_level_titles_parsed_from_cpp(tmp_path):
    assert wins.level_titles(_repo(tmp_path)) == {61: "Space Man", 62: "Wise Men"}
    assert wins.level_titles(tmp_path / "missing") == {}


def test_seed_class():
    config = {"training_seed_start": 1, "training_seed_end": 10,
              "evaluation_seed_start": 4000000000, "evaluation_seed_end": 4000000095}
    assert wins.seed_class(5, config) == "train"
    assert wins.seed_class(4000000005, config) == "eval"
    assert wins.seed_class(999, config) == "other"


def test_resolve_model_token(tmp_path):
    model = tmp_path / "models" / "_triage3" / "s2500"
    assert wins.resolve_model_token(model, None) == "_triage3/s2500"
    assert wins.resolve_model_token(model, tmp_path / "models") == "_triage3/s2500"


def test_report_lists_commands_and_flags_training_seed(tmp_path):
    repo = _repo(tmp_path)
    model = _model(tmp_path)
    _win(model, 62, 0, 4000000005, 3321, actions=4)
    _win(model, 62, 0, 6, 4504, actions=2)
    text = wins.build_report(model, repo, None)
    assert "goto Wise Men ai _triage3/s2500 4000000005 standard" in text
    assert "goto Wise Men ai _triage3/s2500 6 standard" in text
    assert "summary: 2 wins" in text
    assert "warning: 1 win(s) came from training seeds (6)" in text


def test_empty_model_reports_no_wins(tmp_path):
    repo = _repo(tmp_path)
    model = _model(tmp_path)
    assert "no wins recorded" in wins.build_report(model, repo, None)
