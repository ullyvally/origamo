#include "original_exe_data.h"
#include <stdexcept>

namespace {
const OriginalLevelData kOriginalLevels[119] = {
  {"tut3", "arrow", "Arrow", "origam5.xmi"}, // 0
  {"tut1", "diamond", "Diamond", "origam6.xmi"}, // 1
  {"tut2", "square", "Crate", "origam7.xmi"}, // 2
  {"demon1", "square2", "Painting", "origam8.xmi"}, // 3
  {"demon2", "t", "'T'", "origam9.xmi"}, // 4
  {"demon3", "wild1", "Wild One", "origam10.xmi"}, // 5
  {"alice1", "chicken", "Chicken", "origam4.xmi"}, // 6
  {"alice2", "cat", "Cat", "origam12.xmi"}, // 7
  {"alice3", "ufo", "U.F.O.", "origam4.xmi"}, // 8
  {"demon3", "mask", "Mask", "origam9.xmi"}, // 9
  {"demon2", "wrench", "Wrench", "origam8.xmi"}, // 10
  {"demon3", "happy", "Happy", "origam7.xmi"}, // 11
  {"elep1", "trees", "Trees", "origam5.xmi"}, // 12
  {"buddha1", "pig", "Pig", "origam6.xmi"}, // 13
  {"buddha2", "shoe", "Shoe", "origam10.xmi"}, // 14
  {"buddha3", "a", "'A'", "origam12.xmi"}, // 15
  {"dragon1", "bronto", "Brontosaurus", "origam7.xmi"}, // 16
  {"dragon2", "snake", "Snake", "origam5.xmi"}, // 17
  {"dragon3", "question", "Question", "origam6.xmi"}, // 18
  {"elep1", "transfrm", "Transform", "origam10.xmi"}, // 19
  {"elep2", "jump", "Jump", "origam12.xmi"}, // 20
  {"elep3", "bricks", "Bricks", "origam4.xmi"}, // 21
  {"fish3", "bug", "Bug", "origam8.xmi"}, // 22
  {"fish2", "yinyan", "Yin and Yan", "origam9.xmi"}, // 23
  {"fish3", "ninja", "Ninja", "origam12.xmi"}, // 24
  {"vul1", "crosword", "Crossword", "origam4.xmi"}, // 25
  {"vul2", "eye", "Eye", "origam5.xmi"}, // 26
  {"vul3", "fish", "Fish", "origam10.xmi"}, // 27
  {"brain1", "space", "Space", "origam9.xmi"}, // 28
  {"brain2", "gulls", "Gulls", "origam6.xmi"}, // 29
  {"brain3", "rooster", "Rooster", "origam7.xmi"}, // 30
  {"viper1", "fishes", "Fishes", "origam8.xmi"}, // 31
  {"viper2", "pork", "Porcupine", "origam12.xmi"}, // 32
  {"viper3", "pyra", "Pyra", "origam5.xmi"}, // 33
  {"lung1", "usflag", "Flag", "origam8.xmi"}, // 34
  {"lung2", "dragon", "Dragon", "origam10.xmi"}, // 35
  {"lung3", "diams2", "Diamonds", "origam6.xmi"}, // 36
  {"pyr1", "snake2", "Serpent", "origam9.xmi"}, // 37
  {"pyr2", "godseye", "God's Eye", "origam7.xmi"}, // 38
  {"pyr3", "cat2", "Felix", "origam4.xmi"}, // 39
  {"elcas1", "barn", "Barn", "origam4.xmi"}, // 40
  {"elcas2", "puz1", "Puzzle 1", "origam9.xmi"}, // 41
  {"elcas3", "puz2", "Puzzle 2", "origam8.xmi"}, // 42
  {"eyes1", "puz3", "Puzzle 3", "origam7.xmi"}, // 43
  {"eyes2", "veryhard", "Difficult", "origam5.xmi"}, // 44
  {"eyes3", "puz4", "Puzzle 4", "origam6.xmi"}, // 45
  {"heart1", "puz5", "Puzzle 5", "origam10.xmi"}, // 46
  {"heart2", "puz6", "Puzzle 6", "origam12.xmi"}, // 47
  {"heart3", "trident", "Trident", "origam5.xmi"}, // 48
  {"sha1", "ship1", "Ship", "origam6.xmi"}, // 49
  {"sha2", "frame1", "Framed", "origam7.xmi"}, // 50
  {"sha3", "rubik", "Rubik's Cube", "origam8.xmi"}, // 51
  {"cs7a", "teeth", "Teeth", "origam9.xmi"}, // 52
  {"cs7b", "teepees", "Tee Pees", "origam10.xmi"}, // 53
  {"cs7c", "snow", "Snow", "origam4.xmi"}, // 54
  {"cs5a", "lines", "Lines", "origam12.xmi"}, // 55
  {"cs5b", "wom_sun", "Woman in Sun", "origam4.xmi"}, // 56
  {"cs5c", "dsrtstrm", "Desert Storm", "origam9.xmi"}, // 57
  {"cs6a", "r", "'R'", "origam8.xmi"}, // 58
  {"cs6b", "photos", "Photos", "origam7.xmi"}, // 59
  {"cs6c", "c", "'C'", "origam5.xmi"}, // 60
  {"tod1", "spcman", "Space Man", "origam6.xmi"}, // 61
  {"tod2", "WISE", "Wise Men", "origam10.xmi"}, // 62
  {"tod3", "TREE", "Forest", "origam12.xmi"}, // 63
  {"tol1", "SNAKE", "Snake", "origam7.xmi"}, // 64
  {"tol2", "GUN", "Gun", "origam5.xmi"}, // 65
  {"tol3", "PORT", "Port", "origam6.xmi"}, // 66
  {"sis1", "PYRAMID", "Pyramid", "origam10.xmi"}, // 67
  {"sis2", "BASIC", "Basics", "origam12.xmi"}, // 68
  {"sis3", "STORM", "Storm", "origam4.xmi"}, // 69
  {"for1", "WELL", "Well", "origam8.xmi"}, // 70
  {"for2", "EZ", "Very Easy", "origam9.xmi"}, // 71
  {"for3", "LEGS", "Legs", "origam12.xmi"}, // 72
  {"sphynx1", "MOEBIUS", "Moebius", "origam4.xmi"}, // 73
  {"sphynx2", "GIRAF", "Giraffe", "origam5.xmi"}, // 74
  {"sphynx3", "UP", "Up", "origam10.xmi"}, // 75
  {"drag1", "GOLF", "Golf", "origam9.xmi"}, // 76
  {"drag2", "SETI", "S.E.T.I.", "origam6.xmi"}, // 77
  {"drag3", "PAC", "Pac Man", "origam7.xmi"}, // 78
  {"drag4", "HEAVEN", "Heaven", "origam8.xmi"}, // 79
  {"drag5", "LEFT", "Left", "origam12.xmi"}, // 80
  {"drag6", "RIGHT", "Right", "origam5.xmi"}, // 81
  {"sheba1", "PAIN", "Pain", "origam8.xmi"}, // 82
  {"sheba2", "FIRE", "Fire", "origam10.xmi"}, // 83
  {"sheba3", "TADPOLE", "Tadpole", "origam6.xmi"}, // 84
  {"story1", "SERPENT", "Serpent", "origam9.xmi"}, // 85
  {"story2", "JACOB", "Ladder", "origam7.xmi"}, // 86
  {"story3", "GULLS", "Gulls", "origam4.xmi"}, // 87
  {"mummy1", "ALIEN", "Alien", "origam4.xmi"}, // 88
  {"mummy2", "SIDEWALK", "Sidewalk", "origam9.xmi"}, // 89
  {"mummy3", "SPRAY", "Spray", "origam8.xmi"}, // 90
  {"know1", "SKIER", "Skier", "origam7.xmi"}, // 91
  {"know2", "BABEL", "Babel", "origam5.xmi"}, // 92
  {"know3", "YORK", "Sky Line", "origam6.xmi"}, // 93
  {"ignore1", "CLICK", "Click", "origam10.xmi"}, // 94
  {"ignore2", "FRACTAL", "Fractal", "origam12.xmi"}, // 95
  {"ignore3", "TEETH", "Teeth", "origam7.xmi"}, // 96
  {"elron1", "PEACE", "Peace", "origam5.xmi"}, // 97
  {"elron2", "ORIGAMO", "Origamo", "origam6.xmi"}, // 98
  {"elron3", "PEGS", "Pegs", "origam10.xmi"}, // 99
  {"story1", "OLYMPIC", "Olympic", "origam12.xmi"}, // 100
  {"story2", "TRUE", "Truth", "origam4.xmi"}, // 101
  {"story3", "CURL", "Curling", "origam8.xmi"}, // 102
  {"totem1", "APPLE", "Apple", "origam9.xmi"}, // 103
  {"totem2", "YOU", "You", "origam12.xmi"}, // 104
  {"totem3", "TRIANGLE", "Triangle", "origam4.xmi"}, // 105
  {"out1", "STOP", "Stop", "origam5.xmi"}, // 106
  {"out2", "FALSE", "False", "origam10.xmi"}, // 107
  {"out3", "VAN", "Mini Van", "origam9.xmi"}, // 108
  {"out1", "SEVEN", "Seven", "origam6.xmi"}, // 109
  {"out2", "CIG", "Cigarette", "origam7.xmi"}, // 110
  {"out3", "DIZZY", "Dizzy", "origam8.xmi"}, // 111
  {"totem3", "TILE", "Tile", "origam12.xmi"}, // 112
  {"arrow", "NOTE", "Note", "origam5.xmi"}, // 113
  {"diamond", "STAIR", "Stair", "origam8.xmi"}, // 114
  {"square", "DESTINY", "Destiny", "origam10.xmi"}, // 115
  {"square2", "PENCIL", "Pencil", "origam6.xmi"}, // 116
  {"t", "JEWEL", "Jewel", "origam9.xmi"}, // 117
  {"wild1", "NAMBUT", "Nambut", "origam7.xmi"}, // 118
};

const OriginalNavigationRecord kInitialNavigationRecords[50] = {
  {5, 0, 2, 0, 14, 0, 0, 0}, // 0
  {18, 6, 0, 0, 1, 0, 0, 0}, // 1
  {16, 3, 0, 0, 2, 14, 16, 1}, // 2
  {2, 4, 5, 0, 3, 80, 0, 1}, // 3
  {3, 0, 0, 0, 4, 26, 28, 5}, // 4
  {8, 0, 6, 3, 5, 17, 19, 1}, // 5
  {1, 7, 0, 5, 6, 77, 0, 1}, // 6
  {6, 0, 0, 0, 7, 59, 0, 10}, // 7
  {20, 5, 0, 0, 8, 10, 12, 1}, // 8
  {25, 12, 0, 0, 1, 0, 0, 0}, // 9
  {0, 0, 0, 17, 2, 71, 0, 1}, // 10
  {23, 17, 0, 15, 3, 53, 0, 8}, // 11
  {9, 18, 0, 19, 4, 104, 0, 1}, // 12
  {0, 0, 0, 0, 5, 0, 0, 0}, // 13
  {22, 15, 0, 0, 6, 86, 0, 1}, // 14
  {14, 16, 11, 0, 7, 44, 46, 1}, // 15
  {15, 2, 0, 0, 8, 56, 0, 6}, // 16
  {11, 19, 10, 0, 9, 0, 0, 0}, // 17
  {12, 1, 0, 0, 10, 0, 0, 0}, // 18
  {17, 20, 12, 0, 11, 68, 0, 1}, // 19
  {19, 8, 0, 0, 12, 0, 0, 0}, // 20
  {29, 22, 31, 0, 1, 89, 0, 1}, // 21
  {21, 14, 24, 0, 2, 29, 31, 4}, // 22
  {24, 11, 0, 0, 3, 0, 0, 0}, // 23
  {31, 23, 0, 22, 4, 32, 34, 1}, // 24
  {26, 9, 0, 0, 5, 38, 40, 1}, // 25
  {27, 25, 0, 31, 6, 1, 3, 1}, // 26
  {33, 26, 0, 0, 7, 0, 0, 0}, // 27
  {30, 31, 0, 29, 8, 47, 49, 1}, // 28
  {0, 21, 28, 0, 9, 35, 37, 1}, // 29
  {36, 28, 0, 22, 10, 0, 0, 0}, // 30
  {28, 24, 26, 21, 11, 74, 0, 1}, // 31
  {0, 0, 0, 0, 12, 0, 0, 0}, // 32
  {34, 27, 0, 0, 1, 0, 0, 0}, // 33
  {37, 33, 0, 35, 2, 83, 0, 1}, // 34
  {38, 36, 34, 39, 3, 0, 0, 0}, // 35
  {35, 30, 0, 0, 4, 92, 0, 1}, // 36
  {48, 34, 0, 0, 5, 98, 0, 1}, // 37
  {42, 35, 0, 0, 6, 95, 0, 1}, // 38
  {41, 40, 35, 0, 7, 20, 0, 1}, // 39
  {39, 0, 0, 0, 8, 62, 0, 1}, // 40
  {43, 39, 0, 0, 9, 65, 0, 1}, // 41
  {47, 38, 0, 0, 1, 23, 0, 1}, // 42
  {0, 41, 0, 0, 2, 4, 9, 3}, // 43
  {45, 0, 0, 49, 3, 0, 0, 0}, // 44
  {46, 44, 47, 0, 4, 0, 0, 0}, // 45
  {0, 45, 0, 0, 5, 7, 6, 1}, // 46
  {0, 42, 48, 45, 6, 50, 0, 7}, // 47
  {0, 37, 0, 47, 7, 41, 0, 1}, // 48
  {0, 0, 0, 0, 8, 107, 0, 2}, // 49
};

const char* const kOriginalRoomTitles[50] = {
  "", // 0
  "", // 1
  "Happy Buddha", // 2
  "Dragon's Head", // 3
  "Mound of Evil", // 4
  "Puff and Stuff", // 5
  "Dragon's Den", // 6
  "Future World", // 7
  "Gatekeeper", // 8
  "", // 9
  "Ancient Forests", // 10
  "Long House", // 11
  "Totems", // 12
  "", // 13
  "Story Teller", // 14
  "Overseers", // 15
  "Burial Ground", // 16
  "", // 17
  "", // 18
  "Two Sisters", // 19
  "", // 20
  "Mummy", // 21
  "Tut's Brain", // 22
  "Egyptian Dreams", // 23
  "Vicious Vipers", // 24
  "Pyramids", // 25
  "Pharoh's Curse", // 26
  "", // 27
  "Tut's Lung", // 28
  "Tut's Heart", // 29
  "", // 30
  "Sphynx", // 31
  "", // 32
  "", // 33
  "Sheba's Wish", // 34
  "", // 35
  "Knowledge", // 36
  "Elronian Pillager", // 37
  "Ignorance", // 38
  "Wise One", // 39
  "Fruit of Death", // 40
  "Fruit of Life", // 41
  "Breathing Water", // 42
  "Sydney's World", // 43
  "", // 44
  "Cosmic Dreaming", // 45
  "Wonderland", // 46
  "Haji's Hungry", // 47
  "Mentor's Castle", // 48
  "Last", // 49
};
}

std::size_t original_level_data_count(){return sizeof(kOriginalLevels)/sizeof(kOriginalLevels[0]);}
const OriginalLevelData& original_level_data(unsigned ordinal){if(ordinal>=original_level_data_count())throw std::out_of_range("original level ordinal");return kOriginalLevels[ordinal];}
std::size_t original_navigation_record_count(){return sizeof(kInitialNavigationRecords)/sizeof(kInitialNavigationRecords[0]);}
const OriginalNavigationRecord& original_navigation_record(unsigned index){if(index>=original_navigation_record_count())throw std::out_of_range("original navigation record");return kInitialNavigationRecords[index];}
std::size_t original_room_title_count(){return sizeof(kOriginalRoomTitles)/sizeof(kOriginalRoomTitles[0]);}
const char* original_room_title(unsigned room){if(room>=original_room_title_count())throw std::out_of_range("original room title");return kOriginalRoomTitles[room];}
