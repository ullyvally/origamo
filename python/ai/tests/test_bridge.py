"""Tests for the live AI bridge protocol marshalling.

These do not need a checkpoint.  They exercise the two pieces that must agree
with ``CandidateOptionEnvironment`` for the policy to see the same distribution
it was trained on: the STATE-block decoding and the option-history
reconstruction.
"""
import dataclasses

import pytest

from origamo_ai.bridge import (Bridge, BridgeError, PolicySession, SessionHistory,
                               parse_state, resolve_model)
from origamo_ai.candidate_options import (CandidateKind, CandidateOptionEnvironment,
                                          enumerate_candidates, visible_state)


def _serialize(state, have_outcome=False, last_native=0, aborted=False,
               inactive_target=None):
    """Render a ``VisibleState`` as the game's STATE block (see ai_bridge.cpp)."""
    lines = ["STATE",
             "LEVEL %d" % state.level,
             "DIFF %d" % state.difficulty,
             "TICKS %d" % state.ticks,
             "DUMPED %d" % state.dump_count,
             "STATUS %d" % state.status,
             "SELECTED %d %d %d" % (1 if state.selected_active else 0,
                                    state.selected_type, state.selected_orientation)]
    if inactive_target is not None:
        lines.append("TARGET " + " ".join(str(v) for v in inactive_target))
    for row in state.targets:
        lines.append("TARGET " + " ".join(str(v) for v in row))
    for area, rows in ((0, state.conveyor), (1, state.dump)):
        for row in rows:
            lines.append("PIECE " + " ".join(str(v) for v in row) + " %d" % area)
    lines.append("OUTCOME %d %d %d" % (1 if have_outcome else 0, last_native,
                                       1 if aborted else 0))
    lines.append("END")
    return lines


def _first(state, kind):
    return next((candidate for candidate in enumerate_candidates(state)
                 if candidate.kind == kind), None)


def _run(data_dir, library_path, sequence, seed=5, level=0, difficulty=0):
    """Replay ``sequence`` (a list of CandidateKind) through the env and the
    bridge's SessionHistory, and return both histories for comparison."""
    with CandidateOptionEnvironment(1, data_dir=data_dir,
                                    library_path=library_path) as env:
        env.reset(seed, level, difficulty)
        session = SessionHistory(history_length=32)
        for kind in sequence:
            start = visible_state(env.observation, 0)
            candidate = _first(start, kind)
            assert candidate is not None, "candidate kind %s not offered" % kind
            session.pending = (start, candidate)
            transition = env.execute([candidate])[0]
            assert not transition.aborted, "unexpected abort for %s" % kind
            last_native = int(transition.primitive_actions[-1].outcome)
            session.record(start, candidate, transition.end_observation,
                           last_native, transition.aborted)
        return list(session.history), list(env.history(0))


def _assert_event_matches(expected, produced):
    # The learner consumes every field except episode_id (see history_features);
    # the game has no episode counter, so the bridge reports a constant 0.
    expected_fields = dataclasses.asdict(expected)
    produced_fields = dataclasses.asdict(produced)
    expected_fields.pop("episode_id")
    produced_fields.pop("episode_id")
    assert produced_fields == expected_fields


@pytest.mark.parametrize("sequence", [
    [CandidateKind.TRY],
    [CandidateKind.WAIT],
    [CandidateKind.PICK_ONLY],
    [CandidateKind.PICK_DUMP],
    [CandidateKind.PICK_ONLY, CandidateKind.TRY_SELECTED],
    [CandidateKind.PICK_ONLY, CandidateKind.DUMP],
    [CandidateKind.WAIT, CandidateKind.TRY, CandidateKind.WAIT],
])
def test_history_reconstruction_matches_environment(data_dir, library_path, sequence):
    produced, expected = _run(data_dir, library_path, sequence)
    assert len(produced) == len(expected) == len(sequence)
    for expected_event, produced_event in zip(expected, produced):
        _assert_event_matches(expected_event, produced_event)


def test_parse_state_round_trips_and_filters_inactive_targets(data_dir, library_path):
    with CandidateOptionEnvironment(1, data_dir=data_dir,
                                    library_path=library_path) as env:
        observation = env.reset(5, 0, 0)
        start = visible_state(observation, 0)
        candidate = _first(start, CandidateKind.TRY)
        transition = env.execute([candidate])[0]
        last_native = int(transition.primitive_actions[-1].outcome)
        inactive = (-1, 0, 0, 0, 0, 0, 0xffff)
        block = _serialize(transition.end_observation, have_outcome=True,
                           last_native=last_native, aborted=transition.aborted,
                           inactive_target=inactive)
    state, have_outcome, parsed_native, aborted = parse_state(block)
    assert state == transition.end_observation
    assert have_outcome and not aborted and parsed_native == last_native
    # The inactive record with variant 0xffff is dropped, as learning_env.observe.
    assert all(row[6] != 0xffff for row in state.targets)


def test_policy_session_parse_state_delegates():
    block = ["STATE", "LEVEL 7", "DIFF 1", "TICKS 3", "DUMPED 0", "STATUS 0",
             "SELECTED 0 0 0", "OUTCOME 0 0 0", "END"]
    state, have_outcome, last_native, aborted = PolicySession.parse_state(block)
    assert (state.level, state.difficulty, state.ticks) == (7, 1, 3)
    assert not have_outcome and last_native == 0 and not aborted


def test_resolve_model_accepts_leaf_suffix_and_relative_path(tmp_path):
    (tmp_path / "solo").mkdir()
    (tmp_path / "solo" / "config.json").write_text("{}")
    nested = tmp_path / "_triage3" / "s2500"
    nested.mkdir(parents=True)
    (nested / "config.json").write_text("{}")
    assert resolve_model(tmp_path, "solo") == tmp_path / "solo"
    assert resolve_model(tmp_path, "s2500") == nested
    assert resolve_model(tmp_path, "_triage3/s2500") == nested
    assert resolve_model(tmp_path, "_triage3\\s2500") == nested


def test_resolve_model_rejects_missing_and_ambiguous(tmp_path):
    for parent in ("a", "b"):
        leaf = tmp_path / parent / "dup"
        leaf.mkdir(parents=True)
        (leaf / "config.json").write_text("{}")
    with pytest.raises(BridgeError):
        resolve_model(tmp_path, "dup")
    with pytest.raises(BridgeError):
        resolve_model(tmp_path, "absent")
    with pytest.raises(BridgeError):
        resolve_model(tmp_path, "")
    with pytest.raises(BridgeError):
        resolve_model(tmp_path / "missing-root", "solo")


def test_record_outcome_appends_history_without_private_helper():
    """Regression: record_outcome must not call SessionHistory._outcome."""
    from origamo_ai.candidate_options import (CandidateOption, OptionOutcome,
                                               VisibleState)
    from origamo_ai.learning_env import SemanticOutcome

    start = VisibleState(104, 0, 0, 0, 0, False, 0, 0,
                         ((20, 142, 106, 0, 0, 0, 1),),
                         ((0, 5, 0, 14, 344),), ())
    end = dataclasses.replace(start, ticks=8,
                              targets=((20, 142, 106, 0, 1, 0, 1),))
    candidate = CandidateOption(CandidateKind.TRY, 0, 0, 20, 0)
    policy = object.__new__(PolicySession)
    policy.grail = False
    policy.session = SessionHistory(32)
    policy.session.pending = (start, candidate)
    policy.record_outcome(end, True, int(SemanticOutcome.PLACEMENT_ACCEPTED), False)
    event = policy.session.history[-1]
    assert event.option_outcome == int(OptionOutcome.PLACEMENT_ACCEPTED)


class _ExplodingStream:
    """A buffered-stream stub whose close() fails like a reset connection."""

    def write(self, data):
        return len(data)

    def flush(self):
        pass

    def readline(self):
        return b""  # immediate EOF, like a client that vanished

    def close(self):
        raise ConnectionResetError("client went away")


class _FakeConnection:
    def makefile(self, mode):
        return _ExplodingStream()


def test_handle_survives_close_failure(tmp_path):
    bridge = Bridge(str(tmp_path), None, "cpu", greedy=True, temperature=None,
                    seed=0, logger=lambda *_: None)
    # Must not propagate the ConnectionResetError raised by stream.close().
    bridge.handle(_FakeConnection())


class _StubPolicy:
    name = "stub"

    def parameters(self):
        return [("architecture", "candidate_double_dqn_v3"), ("temperature", 0.1)]


def test_ready_block_reports_model_and_parameters(tmp_path):
    bridge = Bridge(str(tmp_path), None, "cpu", greedy=False, temperature=None,
                    seed=0, logger=lambda *_: None)
    # The greeting is a single line so a client that reads exactly one line
    # survives; only the USE reply is a block the client reads to END.
    assert bridge.greeting() == b"READY none\n"
    assert bridge.ready_block() == b"READY none\nEND\n"
    bridge.policy = _StubPolicy()
    assert bridge.greeting() == b"READY stub\n"
    assert bridge.ready_block().decode("utf-8") == (
        "READY stub\n"
        "PARAM architecture candidate_double_dqn_v3\n"
        "PARAM temperature 0.1\n"
        "END\n")
