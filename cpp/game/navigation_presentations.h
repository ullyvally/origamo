#pragma once
#include "resources.h"
#include "quest_text.h"
#include <cstdint>
#include <string>
#include <vector>

enum class NavigationPresentationPattern { SequenceHold, SequenceLoop, SequenceThenTwoLoop, PotlatchRandom, TutRandom, BurialRandom, Ending };

struct NavigationPresentationFrame {
  std::string key;
  Image image;
  int x=0,y=0;
};

struct NavigationPresentationDefinition {
  int event_id=0,story_source=-1,unlock_target=-1;
  QuestTextId quest_text_id=QuestTextId::None;
  std::string message,archive,member;
  std::vector<NavigationPresentationFrame> frames;
  std::vector<unsigned> initial_layers;
  NavigationPresentationPattern pattern=NavigationPresentationPattern::SequenceHold;
  int extra_height=0,wait_argument=10,initial_iterations=0,subsequent_iterations=1;
  int dialog_x=220,dialog_y=150,dialog_width=210,dialog_height=0;
  int clear_x=0,clear_y=0,clear_width=0,clear_height=0;
  bool restores_resume=false,final_stays=true;
};

std::vector<NavigationPresentationDefinition> load_navigation_presentations(const std::string& root);
const NavigationPresentationDefinition* find_event_presentation(const std::vector<NavigationPresentationDefinition>&,int event_id);
const NavigationPresentationDefinition* find_story_presentation(const std::vector<NavigationPresentationDefinition>&,int source);
uint32_t navigation_presentation_rng_step(uint32_t& state);
