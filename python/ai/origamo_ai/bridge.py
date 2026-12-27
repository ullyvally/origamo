"""Live place-play bridge between the native game and an AI007 checkpoint.

The game (``cpp/game``) never loads a model.  When the developer console starts
an AI preview it connects to this small TCP server, asks for a trained model by
name, streams a snapshot of its own visible ``PuzzleRuntime`` state, and
receives the option that the trained policy wants to play.  All AI logic stays
here: candidate enumeration, the ``candidate_double_dqn_v3`` forward pass, the
family-balanced acceptance proposal, and the ``softmax`` extraction that
produced the verified wins.

Protocol (UTF-8 text, one request block terminated by ``END``)::

    server -> client :  READY <model-name>       # one line, on connect

    client -> server :  USE <name>            # optional, selects a model
                        END
    server -> client :  READY <model-name>
                        PARAM <key> <value>   # optional model description
                        END

    client -> server :  STATE
                        LEVEL <int>
                        DIFF <int>
                        TICKS <int>
                        DUMPED <int>
                        STATUS <int>
                        SELECTED <active> <type> <orientation>
                        TARGET <id> <x> <y> <kind> <state> <group> <variant>
                        PIECE  <id> <type> <orientation> <x> <y> <area>
                        OUTCOME <have> <native_outcome> <aborted>
                        END
    server -> client :  ACTION <kind> <piece_id> <rotation> <target_id> <anchor> <duration>
                        INFO <q> <family>
                        END

``TARGET`` columns use the learning-environment board order
``(object_id, x, y, kind, state, group, variant)`` and ``PIECE`` columns use the
conveyor order ``(object_id, type, orientation, x, y)`` with ``area`` 0 = belt
and 1 = DUMP.  Everything else is reconstructed exactly as
``learning_env.observe`` would, so the checkpoint sees the same distribution it
was trained and evaluated on.  The bridge never queries hidden placement
validity; it only scores the visible state the game sends.

Run it next to the game (from the repository root)::

    python -m origamo_ai.bridge --models-dir python/ai/models --model _grail_r2e

then in the game press F12 and type ``goto 104 ai _grail_r2e 4000000300 0``.
"""
from __future__ import annotations

import argparse
import json
import random
import socket
import sys
from collections import deque
from pathlib import Path

import numpy as np

from .ai007 import propose_indices
from .ai007_train import _extract_index, restore
from .candidate_options import (SCHEMA_VERSION, CandidateKind, OptionHistoryEvent,
                                OptionOutcome, VisibleState, enumerate_candidates)
from .learning_env import SemanticOutcome, select_device

KIND_NAMES = {int(kind): kind.name for kind in CandidateKind}


class BridgeError(RuntimeError):
    pass


def resolve_model(models_dir, name):
    """Resolve a console model name to a model directory.

    Accepts an exact relative path, a unique relative suffix, or a unique leaf
    directory name, so ``s2500`` finds ``demo/s2500``.
    """
    if not name:
        raise BridgeError("no model requested")
    root = Path(models_dir)
    if not root.is_dir():
        raise BridgeError("models directory not found: %s" % root)
    direct = root / name
    if (direct / "config.json").is_file():
        return direct
    target = name.replace("\\", "/").strip("/")
    matches = []
    for config in root.rglob("config.json"):
        model = config.parent
        relative = model.relative_to(root).as_posix()
        if relative == target or model.name == target or relative.endswith("/" + target):
            matches.append(model)
    if not matches:
        raise BridgeError("model not found: %s" % name)
    if len(matches) > 1:
        raise BridgeError("ambiguous model name: %s (matches %d)" % (name, len(matches)))
    return matches[0]


def parse_state(block):
    """Rebuild a ``VisibleState`` (and the carried outcome) from a STATE block."""
    level = difficulty = ticks = dumped = status = 0
    selected = (0, 0, 0)
    targets = []
    pieces = []
    last_native = 0
    aborted = False
    have_outcome = False
    for line in block:
        parts = line.split()
        if not parts:
            continue
        tag = parts[0]
        if tag in ("STATE", "END"):
            continue
        if tag == "LEVEL":
            level = int(parts[1])
        elif tag == "DIFF":
            difficulty = int(parts[1])
        elif tag == "TICKS":
            ticks = int(parts[1])
        elif tag == "DUMPED":
            dumped = int(parts[1])
        elif tag == "STATUS":
            status = int(parts[1])
        elif tag == "SELECTED":
            selected = (int(parts[1]), int(parts[2]), int(parts[3]))
        elif tag == "TARGET":
            row = tuple(int(v) for v in parts[1:8])
            if row[6] != 0xffff:  # active ITM records only, as learning_env.observe
                targets.append(row)
        elif tag == "PIECE":
            pieces.append(tuple(int(v) for v in parts[1:7]))
        elif tag == "OUTCOME":
            have_outcome = int(parts[1]) != 0
            last_native = int(parts[2])
            aborted = int(parts[3]) != 0
        else:
            raise BridgeError("unknown state line: " + line)
    conveyor = tuple((p[0], p[1], p[2], p[3], p[4]) for p in pieces if p[5] == 0)
    dump = tuple((p[0], p[1], p[2], p[3], p[4]) for p in pieces if p[5] != 0)
    state = VisibleState(level, difficulty, ticks, status, dumped,
                         bool(selected[0]), selected[1], selected[2],
                         tuple(targets), conveyor, dump)
    return state, have_outcome, last_native, aborted


def history_outcome(candidate, last_native, aborted):
    from .candidate_options import OptionOutcome
    if aborted:
        return OptionOutcome.ABORTED
    if last_native == SemanticOutcome.PLACEMENT_ACCEPTED:
        return OptionOutcome.PLACEMENT_ACCEPTED
    if last_native == SemanticOutcome.PLACEMENT_REJECTED:
        return OptionOutcome.PLACEMENT_REJECTED
    if last_native == SemanticOutcome.PICKED:
        return OptionOutcome.PICKED
    if last_native == SemanticOutcome.DUMP_STARTED:
        return OptionOutcome.DUMP_STARTED
    if last_native == SemanticOutcome.DUMP_BLOCKED:
        return OptionOutcome.DUMP_BLOCKED
    return OptionOutcome.WAITED


class SessionHistory:
    """Reconstructs the learning-env option history from live protocol states.

    This is pure bookkeeping over visible state and reported native outcomes; it
    never touches the model, so it can be exercised and compared directly against
    ``CandidateOptionEnvironment.history``.
    """

    def __init__(self, history_length=32):
        self.history = deque(maxlen=int(history_length))
        self.sequence = 0
        self.pending = None  # (start_state, candidate)

    def reset(self):
        self.history.clear()
        self.sequence = 0
        self.pending = None

    def record(self, start, candidate, end_state, last_native, aborted):
        """Append the finished option, mirroring ``CandidateOptionEnvironment``."""
        piece_type, piece_orientation = start.selected_type, start.selected_orientation
        if candidate.kind in (CandidateKind.TRY, CandidateKind.PICK_ONLY, CandidateKind.PICK_DUMP):
            piece = next((row for row in start.conveyor if row[0] == candidate.piece_id), None)
            if piece:
                piece_type, piece_orientation = piece[1], piece[2]
        piece_orientation = (piece_orientation + candidate.rotation_delta) % 4
        target = next((row for row in start.targets if row[0] == candidate.target_id), None) or (-1, 0, 0, -1, -1, -1, -1)
        old = {row[0]: row[4] for row in start.targets}
        changes = tuple((row[0], old.get(row[0], -1), row[4]) for row in end_state.targets if old.get(row[0], -1) != row[4])
        outcome = history_outcome(candidate, last_native, aborted)
        event = OptionHistoryEvent(
            SCHEMA_VERSION, 0, self.sequence, int(candidate.kind),
            piece_type, piece_orientation,
            target[0], target[1], target[2], target[3], target[4], target[5], target[6],
            candidate.anchor, candidate.rotation_delta, last_native, int(outcome), aborted,
            end_state.progress() - start.progress(),
            end_state.ticks - start.ticks, start.ticks, changes)
        self.history.append(event)
        self.sequence += 1
        return event


class PolicySession:
    """Holds one loaded checkpoint and the option history for one game session."""

    def __init__(self, model_dir, device="cpu", greedy=False, temperature=None, seed=0):
        self.model_dir = str(model_dir)
        self.grail = json.loads((Path(model_dir) / "config.json").read_text()).get("architecture") == "grail_v1"
        self.device = device
        self.greedy = bool(greedy)
        self.rng = random.Random(seed)
        if self.grail:
            from .grail import MechanicsAdapter, candidate_features, state_features
            from .grail_train import restore as restore_grail
            self.config, self.model, self.counters = restore_grail(self.model_dir, device)
            self.model.eval()
            self.mech = MechanicsAdapter(self.config.mechanics_checkpoint, device=device,
                                         k_place=self.config.k_place,
                                         min_p_accept=self.config.min_p_accept,
                                         allow_pick_only=self.config.allow_pick_only)
            from .grid_mechanics import PhysicalRejectionTracker
            self.tracker = PhysicalRejectionTracker(1)
            self.tracker.reset(0)
            self.events = deque(maxlen=self.config.belief_burn_in)
            self.prev_positions: dict[int, float] = {}
            self.session = SessionHistory(32)
            self.temperature = float(temperature) if temperature else 0.05
            self.domain = (state_features, candidate_features)
            self.goal_group = -1
            self.goal_stale = 0
            self.goal_done = 0
            return
        self.config, self.learner, _, _ = restore(self.model_dir, device, load_replay=False)
        self.learner.online.eval()
        self.temperature = float(temperature) if temperature else float(self.config.extraction_temperature)
        self.session = SessionHistory(self.config.history_length)

    @property
    def name(self):
        return Path(self.model_dir).name

    @property
    def history(self):
        return self.session.history

    def reset_session(self):
        self.session.reset()
        if self.grail:
            self.events.clear()
            self.tracker.reset(0)
            self.prev_positions.clear()
            self.goal_group = -1
            self.goal_stale = 0
            self.goal_done = 0

    def parameters(self):
        """Descriptive model/policy parameters the game may display.

        Purely informational: the game only prints these in its developer
        window, so this never changes how the policy plays.
        """
        config = self.config
        def value(name, default="?"):
            return getattr(config, name, default)
        if self.grail:
            return [
                ("architecture", value("architecture")),
                ("hierarchical", value("hierarchical")),
                ("h_goal", value("h_goal")),
                ("extraction", "greedy" if self.greedy else "temperature"),
                ("temperature", self.temperature),
                ("hidden_dim", value("hidden_dim")),
                ("belief_hidden", value("belief_hidden")),
                ("belief_burn_in", value("belief_burn_in")),
                ("k_place", value("k_place")),
                ("device", self.device),
            ]
        return [
            ("architecture", value("architecture")),
            ("extraction", "greedy" if self.greedy else value("extraction")),
            ("temperature", self.temperature),
            ("hidden_dim", value("hidden_dim")),
            ("attention_layers", value("attention_layers")),
            ("attention_heads", value("attention_heads")),
            ("history_length", value("history_length")),
            ("acceptance_proposal", value("acceptance_proposal")),
            ("acceptance_blend", value("acceptance_blend")),
            ("rejection_mask", value("rejection_mask")),
            ("rejection_history_features", value("rejection_history_features")),
            ("gamma_per_tick", value("gamma_per_tick")),
            ("device", self.device),
        ]

    # -- state reconstruction ------------------------------------------------
    @staticmethod
    def parse_state(block):
        return parse_state(block)

    # -- option history ------------------------------------------------------
    def record_outcome(self, end_state, have_outcome, last_native, aborted):
        """Append the finished option to the history using its start/end states."""
        if self.session.pending is None:
            return
        start, candidate = self.session.pending
        self.session.pending = None
        if not have_outcome:
            return
        outcome = history_outcome(candidate, last_native, aborted)
        self.session.record(start, candidate, end_state, last_native, aborted)
        if self.grail:
            from .grid_mechanics import GridBoardView
            if candidate.kind in (CandidateKind.TRY, CandidateKind.TRY_SELECTED):
                key = GridBoardView(start).key_for(start, candidate)
                self.tracker.record(0, key, outcome == OptionOutcome.PLACEMENT_REJECTED)
            self.events.append(self._event_from_history(self.session.history[-1], start, end_state))
            # Store the start of this option so the next decision can compute real
            # belt movement (end - start).  Using end_state made velocity always 0.
            self.prev_positions = {int(r[0]): float(r[3]) for r in start.conveyor}

    def _event_from_history(self, event, start, end_state):
        from .grail import EVENT_DIM
        ev = np.zeros(EVENT_DIM, dtype=np.float32)
        if 0 <= int(event.option_kind) < 6:
            ev[int(event.option_kind)] = 1.0
        if 0 <= int(event.option_outcome) < 7:
            ev[6 + int(event.option_outcome)] = 1.0
        if 0 <= int(event.piece_type) < 7:
            ev[13 + int(event.piece_type)] = 1.0
        ev[20] = float(event.progress_delta)
        ev[21] = min(1.0, int(event.elapsed_ticks) / 64.0)
        ev[22] = 1.0 if int(event.option_outcome) == int(OptionOutcome.PLACEMENT_ACCEPTED) else 0.0
        ev[23] = 1.0 if int(event.option_outcome) == int(OptionOutcome.PLACEMENT_REJECTED) else 0.0
        ev[24] = 1.0 if any(old != new and new == 1 for _, old, new in event.board_changes) else 0.0
        ev[25] = 1.0 if end_state.dump_count > start.dump_count else 0.0
        return ev

    # -- decision ------------------------------------------------------------
    def decide(self, state):
        import torch
        if self.grail:
            from .grail import group_progress
            from .grail_train import (_pad_events, alive_goal, belt_velocity,
                                      forward_batch, sample_action)
            from .grid_mechanics import GridBoardView
            candidates = enumerate_candidates(state)
            if not candidates:
                return None, 0.0
            selection = self.mech.select(state, candidates, tracker=self.tracker, lane=0,
                                         exploring=False, k_place=self.config.k_place)
            chosen = list(selection.control) + list(selection.placements)
            if not chosen:
                return None, 0.0
            view = selection.info.get("view") or GridBoardView(state)
            placement_indices = [i for i, c in enumerate(chosen)
                                 if c.kind in (CandidateKind.TRY, CandidateKind.TRY_SELECTED)]
            after = self.mech.afterstate(view, [chosen[i] for i in placement_indices],
                                         tracker=self.tracker, lane=0)
            features, families, target_rc, _ = self.domain[1](
                state, chosen, view, after, placement_indices)
            sf = self.domain[0](state, self.config.max_episode_ticks,
                                velocity=belt_velocity(self.prev_positions, state.conveyor))
            record = {
                "grid": sf["grid"], "belt": sf["belt"], "global": sf["global"],
                "events": _pad_events(self.events, self.config.belief_burn_in),
                "cand": features, "family": families, "target_rc": target_rc,
                "goal_group": int(self.goal_group),
            }
            with torch.no_grad():
                out = forward_batch(self.model, [record], self.device,
                                    self.config.belief_burn_in)
            if getattr(self.config, "hierarchical", False):
                if self.goal_group >= 0:
                    done, _total = group_progress(state, self.goal_group)
                    self.goal_stale = 0 if done > self.goal_done else self.goal_stale + 1
                    self.goal_done = done
                else:
                    # BELT_RELIEF persists while the belt is under pressure.
                    # Do not age it out by stale count (matches
                    # grail_train.note_goal_stale); it ends when
                    # relief_available() returns False.
                    self.goal_stale = 0
                logits = out["goal_logits"][0].cpu().numpy()
                valid = logits > -1e8
                group, stale, _selected = alive_goal(
                    self.goal_group, self.goal_stale, state, logits, valid,
                    self.config.h_goal, greedy=True)
                if group != self.goal_group:
                    self.goal_group, self.goal_stale = group, stale
                    self.goal_done = group_progress(state, group)[0] if group >= 0 else 0
                    record["goal_group"] = int(group)
                    with torch.no_grad():
                        out = forward_batch(self.model, [record], self.device,
                                            self.config.belief_burn_in)
                else:
                    self.goal_stale = stale
            index, _ = sample_action(out, 0, self.temperature, self.greedy, self.rng)
            choice = chosen[index]
            self.session.pending = (state, choice)
            return choice, float(out["q"][0, index])
        candidates = enumerate_candidates(state)
        if not candidates:
            return None, 0.0
        with torch.no_grad():
            q, logits, _ = self.learner.online([state], [tuple(self.history)], [candidates])
        config = self.config
        if config.architecture in ("candidate_double_dqn_v3","candidate_double_dqn_v4") and config.acceptance_proposal > 0:
            keep = propose_indices(logits, candidates, config.acceptance_proposal)
            masked = torch.full_like(q, float("-inf"))
            masked[keep] = q[keep]
            q = masked
        if config.acceptance_blend:
            q = q + config.acceptance_blend * torch.sigmoid(logits)
        if self.greedy:
            index = int(torch.argmax(q))
        else:
            index = _extract_index(q, candidates, config, self.rng)
        choice = candidates[index]
        self.session.pending = (state, choice)
        return choice, float(q[index])

    def step(self, block):
        state, have_outcome, last_native, aborted = self.parse_state(block)
        self.record_outcome(state, have_outcome, last_native, aborted)
        if state.status != 0:
            return None, 0.0
        return self.decide(state)


def send_action(stream, choice, q):
    if choice is None:
        stream.write(b"ACTION -1 -1 0 -1 0 0\nINFO 0 none\nEND\n")
        stream.flush()
        return
    line = "ACTION %d %d %d %d %d %d\nINFO %.6f %s\nEND\n" % (
        int(choice.kind), choice.piece_id, choice.rotation_delta,
        choice.target_id, choice.anchor, choice.duration, q,
        KIND_NAMES.get(int(choice.kind), "?"))
    stream.write(line.encode("utf-8"))
    stream.flush()


def read_block(stream):
    lines = []
    while True:
        raw = stream.readline()
        if not raw:
            return None
        text = raw.decode("utf-8", "replace").strip()
        if text == "END":
            return lines
        if text in ("BYE", "QUIT"):
            return None
        if text:
            lines.append(text)


class Bridge:
    def __init__(self, models_dir, initial_model, device, greedy, temperature, seed, logger=print):
        self.models_dir = models_dir
        self.device = device
        self.greedy = greedy
        self.temperature = temperature
        self.seed = seed
        self.logger = logger
        self.policy = None
        if initial_model:
            self.policy = PolicySession(initial_model, device, greedy, temperature, seed)
            self.logger("origamo AI bridge: model=%s device=%s models=%s" % (self.policy.name, self.device, models_dir))

    def use(self, name):
        model_dir = resolve_model(self.models_dir, name)
        self.policy = PolicySession(model_dir, self.device, self.greedy, self.temperature, self.seed)
        self.logger("origamo AI bridge: loaded model=%s" % self.policy.name)
        return self.policy

    def greeting(self):
        """The one-line greeting sent when a client connects.

        Kept deliberately single-line and identical to the original protocol so
        a game built before the PARAM addition (which reads exactly one line
        here) still connects; the model description is sent only in response to
        USE, which always ends with END.
        """
        return ("READY %s\n" % (self.policy.name if self.policy else "none")).encode("utf-8")

    def ready_block(self):
        """The USE response: model name plus optional PARAM lines, then END."""
        lines = ["READY %s" % (self.policy.name if self.policy else "none")]
        if self.policy is not None:
            for key, value in self.policy.parameters():
                lines.append("PARAM %s %s" % (key, value))
        lines.append("END")
        return ("\n".join(lines) + "\n").encode("utf-8")

    def handle(self, connection):
        stream = connection.makefile("rwb")
        try:
            stream.write(self.greeting())
            stream.flush()
            while True:
                block = read_block(stream)
                if block is None:
                    break
                verb = block[0].split()[0] if block else ""
                try:
                    if verb == "USE":
                        parts = block[0].split()
                        self.use(parts[1] if len(parts) > 1 else "")
                        stream.write(self.ready_block())
                        stream.flush()
                    elif verb == "STATE":
                        if self.policy is None:
                            raise BridgeError("no model loaded; send USE <name> first")
                        choice, q = self.policy.step(block)
                        send_action(stream, choice, q)
                    else:
                        raise BridgeError("unknown request: " + verb)
                except Exception as exc:
                    # Report any failure to the client as an ERROR block instead
                    # of letting it escape and tear down the accept loop (which
                    # the game would only see as "connection closed").
                    stream.write(("ERROR %s\nEND\n" % exc).encode("utf-8"))
                    stream.flush()
        except (ConnectionError, OSError):
            pass
        finally:
            # A client that disconnects mid-write often leaves the buffered
            # stream in an error state; closing it can raise again.  That must
            # never escape and tear down the accept loop.
            try:
                stream.close()
            except OSError:
                pass


def serve(models_dir, model, host, port, device, greedy, temperature, seed):
    bridge = Bridge(models_dir, model, device, greedy, temperature, seed)
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((host, port))
    server.listen(1)
    print("origamo AI bridge: listening on %s:%d" % (host, port), flush=True)
    try:
        while True:
            connection, address = server.accept()
            print("origamo AI bridge: client %s:%d connected" % address, flush=True)
            if bridge.policy is not None:
                bridge.policy.reset_session()
            with connection:
                bridge.handle(connection)
            print("origamo AI bridge: client disconnected", flush=True)
    finally:
        server.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Origamo live AI play bridge")
    parser.add_argument("--model-dir", default=None, help="initial AI007 model directory (contains config.json)")
    parser.add_argument("--models-dir", default=None, help="root used to resolve model names sent by the game")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8752)
    parser.add_argument("--device", default="cpu", help="cpu, cuda, or auto")
    parser.add_argument("--greedy", action="store_true", help="use argmax extraction instead of the configured rule")
    parser.add_argument("--temperature", type=float, default=None, help="override the configured softmax temperature")
    parser.add_argument("--seed", type=int, default=0, help="sampling RNG seed for stochastic extraction")
    args = parser.parse_args(argv)
    model = Path(args.model_dir) if args.model_dir else None
    models_dir = args.models_dir
    if models_dir is None:
        models_dir = str(model.parent) if model is not None else None
    if models_dir is None:
        parser.error("provide --models-dir (or --model-dir) so the game can select a model")
    device = select_device(args.device)
    serve(models_dir, model, args.host, args.port, device, args.greedy, args.temperature, args.seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
