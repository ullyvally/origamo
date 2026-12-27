#include "quest_text.h"

namespace {
struct QuestTextEntry { QuestTextId id; const char* key; const char* english; };
const QuestTextEntry entries[] = {
  {QuestTextId::OrbRequired,"orb_required","You can not leave without the orb of time!"},
  {QuestTextId::MadHatterTea,"mad_hatter_tea","The Mad Hatter's tea is AWESOME!"},
  {QuestTextId::SkullRequired,"skull_required","You need a skull to house the Great One!"},
  {QuestTextId::BlindWarning,"blind_warning","You will be blinded if you enter!"},
  {QuestTextId::SpiritFromPast,"spirit_from_past","Bring us a spirit from the past."},
  {QuestTextId::HajiNoFood,"haji_no_food","You have no food for Haji.  Go away!"},
  {QuestTextId::SpiritsPassage,"spirits_passage","The spirits must grant you passage"},
  {QuestTextId::AskHajiFuture,"ask_haji_future","Ask Haji for permission to enter the world of the future"},
  {QuestTextId::OrbGranted,"orb_granted","Congratulations!  The orb of time is yours."},
  {QuestTextId::TutRisen,"tut_risen","Tut has risen.  Join us in a potlatch celebration."},
  {QuestTextId::SydneyTea,"sydney_tea","Thanks for the tea, dude.  You want my shades?"},
  {QuestTextId::HajiFriend,"haji_friend","You Haji's friend now!"},
  {QuestTextId::ResurrectGreatOne,"resurrect_great_one","Can you resurrect the Great One?"},
  {QuestTextId::SkullCompanion,"skull_companion","Hey, can I come with ya?"},
  {QuestTextId::FoodGift,"food_gift","Mine is yours friend.  Take some food with you."},
  {QuestTextId::TeaForSydney,"tea_for_sydney","Could you bring this tea to Sydney?"}
};
}
const char* quest_text_key(QuestTextId id){for(const auto&e:entries)if(e.id==id)return e.key;return "";}
const char* quest_text_english(QuestTextId id){for(const auto&e:entries)if(e.id==id)return e.english;return "";}
