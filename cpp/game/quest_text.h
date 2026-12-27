#pragma once

enum class QuestTextId {
  None,
  OrbRequired, MadHatterTea, SkullRequired, BlindWarning,
  SpiritFromPast, HajiNoFood, SpiritsPassage, AskHajiFuture,
  OrbGranted, TutRisen, SydneyTea, HajiFriend,
  ResurrectGreatOne, SkullCompanion, FoodGift, TeaForSydney
};

const char* quest_text_key(QuestTextId id);
const char* quest_text_english(QuestTextId id);
