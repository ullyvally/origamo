#include "shoe_game.h"
#include <iostream>
#include <stdexcept>
#include <string>
static void frame(ShoeGame&g,const std::string&p){g.render();g.write_ppm(p);}
int main(int argc,char**argv){try{
  if(argc==3){ShoeGame g(argv[1],1,255,false);frame(g,argv[2]);g.dump_state();return 0;}
  if(argc==4&&std::string(argv[2])=="--sequence"){
    std::string p=argv[3];ShoeGame g(argv[1],1,255,false);frame(g,p+"-initial.ppm");
    for(int i=0;i<15;++i)g.tick();
    frame(g,p+"-belt.ppm");
    g.left_click(639,350);g.mouse_move(520,220);frame(g,p+"-selected.ppm");
    g.left_click(500,200);frame(g,p+"-dump.ppm");
    for(int i=0;i<278;++i)g.tick();
    frame(g,p+"-reinserted.ppm");return 0;
  }
  if(argc==4&&std::string(argv[2])=="--visual-sequence"){
    std::string p=argv[3];ShoeGame g(argv[1],1,255,false);frame(g,p+"-group-before.ppm");g.diagnostic_complete_group(0);frame(g,p+"-group-after.ppm");
    ShoeGame belt(argv[1],1,255,false);for(int i=0;i<4;++i){frame(belt,p+"-conveyor-"+std::to_string(i)+".ppm");belt.tick();}return 0;
  }
  if(argc==4&&std::string(argv[2])=="--dump-static-stages"){
    ShoeGame g(argv[1],1,255,false);g.write_static_stages(argv[3]);return 0;
  }
  std::cerr<<"usage: framecheck ORIGINAL_FILES OUTPUT.ppm\n       framecheck ORIGINAL_FILES --sequence PREFIX\n       framecheck ORIGINAL_FILES --visual-sequence PREFIX\n       framecheck ORIGINAL_FILES --dump-static-stages PREFIX\n";return 2;
}catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
