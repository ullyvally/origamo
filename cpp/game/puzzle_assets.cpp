#include "puzzle_assets.h"

namespace {
std::string join(const std::string&a,const std::string&b){return a+(a.empty()||a.back()=='/'||a.back()=='\\'?"":"/")+b;}
}

PuzzleArt load_puzzle_art(const std::string&root){
  Archive cep9(join(root,"GL00_CEP.009")),cep1(join(root,"GL00_CEP.001")),ctr(join(root,"GL00_CTR.000"));
  CepBundle pieces(cep9.load("PIECES.CEP")),outlines(cep9.load("OUTLINES.CEP")),crystals(cep1.load("CRYSTAL.CEP"));
  PuzzleArt art;
  const char*piece_keys[]={"1-a","1-b","1-c","1-d","2-c","2-d","2-a","2-b","3-a","3-b","3-c","3-d","4-a","4-b","4-c","4-d","5-a","5-b","5-c","5-d","6-a","6-b","6-c","6-d","7-a","7-b","7-c","7-d"};
  for(int n=0;n<28;++n){art.piece_keys[n]=piece_keys[n];art.pieces[n]=pieces.image(piece_keys[n]);}
  // Gameplay replaces type zero with PURPLE.CEP in selector order 1,2,4,3.
  CepBundle purple(ctr.load("PURPLE.CEP"));const char*purple_keys[]={"1","2","4","3"};
  for(int n=0;n<4;++n){art.piece_keys[n]=std::string("PURPLE:")+purple_keys[n];art.pieces[n]=purple.image(purple_keys[n]);}
  for(int group=0;group<6;++group)for(int variant=0;variant<5;++variant)art.outlines[group*5+variant]=outlines.image(std::to_string(group+1)+"-"+std::to_string(variant+1));
  for(int n=0;n<5;++n)art.crystals[n]=crystals.image(std::to_string(n));
  return art;
}
