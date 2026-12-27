#include "simulation.h"
#include <cstdlib>
#include <iostream>
#include <set>
#include <sstream>

using namespace origamo;

static std::string board_effect(const DiagnosticState& before,
                                const DiagnosticState& after) {
  std::ostringstream out;
  bool changed = false;
  for (size_t i = 0; i < before.items.size(); ++i) {
    const RuntimeItem& a = before.items[i];
    const RuntimeItem& b = after.items[i];
    if (a.field_08 != b.field_08 || a.field_0a != b.field_0a) {
      changed = true;
      out << i << ':' << b.field_08 << ':' << b.field_0a << ';';
    }
  }
  out << "complete=" << after.completed;
  return changed ? out.str() : std::string();
}

static bool pick_first(SimulationInstance& sim) {
  const DiagnosticState state = sim.debug_state();
  for (size_t object_id = 0; object_id < state.moving.size(); ++object_id) {
    if (!state.moving[object_id].active || state.moving[object_id].dumped) continue;
    SimulationInstance trial = sim;
    SemanticAction pick;
    pick.kind = SemanticActionKind::Pick;
    pick.object_id = static_cast<uint32_t>(object_id);
    if (trial.semantic_step(pick).outcome == SemanticOutcome::Picked) {
      sim = trial;
      return true;
    }
  }
  return false;
}

static void examine(unsigned level, unsigned seed,
                    const std::shared_ptr<const SimulationResources>& resources,
                    uint64_t& raw_points, uint64_t& raw_accepted,
                    uint64_t& raw_rejected, uint64_t& raw_nonplacement,
                    uint64_t& raw_effects, uint64_t& semantic_effects,
                    uint64_t& missing_effects, uint64_t& inadequate) {
  SimulationInstance selected(resources);
  selected.reset(level, seed, Difficulty::Standard);
  if (!pick_first(selected)) { ++inadequate; return; }
  for (unsigned rotation = 0; rotation != 4; ++rotation) {
    if (rotation) {
      SemanticAction action; action.kind = SemanticActionKind::Rotate;
      selected.semantic_step(action);
    }
    const DiagnosticState before = selected.debug_state();
    std::set<std::string> semantic;
    const AgentObservation observation = selected.observe();
    for (size_t i = 0; i < observation.targets.size(); ++i) {
      for (unsigned anchor = 0; anchor != 4; ++anchor) {
        SimulationInstance trial = selected;
        SemanticAction action; action.kind = SemanticActionKind::Place;
        action.object_id = static_cast<uint32_t>(i); action.parameter = anchor;
        if (trial.semantic_step(action).outcome == SemanticOutcome::PlacementAccepted) {
          const std::string effect = board_effect(before, trial.debug_state());
          if (!effect.empty()) semantic.insert(effect);
        }
      }
    }
    semantic_effects += semantic.size();
    std::set<std::string> raw;
    for (int y = 0; y != 400; ++y) for (int x = 0; x != 640; ++x) {
      ++raw_points;
      SimulationInstance trial = selected;
      trial.step(Action::left(x, y));
      const std::string effect = board_effect(before, trial.debug_state());
      if (effect.empty()) {
        if (trial.debug_state().selected.active) ++raw_rejected;
        else ++raw_nonplacement;
        continue;
      }
      ++raw_accepted; raw.insert(effect);
    }
    raw_effects += raw.size();
    for (const std::string& effect : raw) if (!semantic.count(effect)) {
      ++missing_effects;
      std::cout << "missing level=" << level << " seed=" << seed
                << " rotation=" << rotation << " effect=" << effect << '\n';
    }
  }
}

int main(int argc, char** argv) {
  const std::string root = argc > 1 ? argv[1] : "../../original_files";
  std::shared_ptr<const SimulationResources> resources(new SimulationResources(root));
  const unsigned levels[] = {0, 62, 71, 79, 112};
  uint64_t points=0, accepted=0, rejected=0, nonplacement=0;
  uint64_t raw_effects=0, semantic=0, missing=0, inadequate=0;
  for (unsigned level : levels) for (unsigned seed : {5u, 17u})
    examine(level, seed, resources, points, accepted, rejected, nonplacement, raw_effects,
            semantic, missing, inadequate);
  std::cout << "states=10 raw_points=" << points << " raw_accepted_pixels=" << accepted
            << " raw_rejected_pixels=" << rejected
            << " raw_nonplacement_pixels=" << nonplacement
            << " raw_unique_effects=" << raw_effects
            << " semantic_unique_effects=" << semantic
            << " missing_unique_effects=" << missing << " inadequate_states=" << inadequate << '\n';
  return missing ? EXIT_FAILURE : EXIT_SUCCESS;
}
