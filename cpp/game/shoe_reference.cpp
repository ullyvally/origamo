#include "shoe_game.h"
#include <iostream>
int main(int argc,char**argv){try{if(argc!=2){std::cerr<<"usage: shoe_reference DATA\n";return 2;}ShoeGame game(argv[1],1,255,false);game.render();game.dump_state();return 0;}catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
