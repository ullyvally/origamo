#include "level_definition.h"
#include <iostream>
int main(int argc,char**argv){if(argc!=2){std::cerr<<"usage: levelcheck DATA\n";return 2;}LevelValidation v=validate_common_levels(argv[1]);for(const auto&f:v.failures)std::cout<<f<<"\n";std::cout<<"common-level-resources passed="<<v.passed<<" total="<<v.total<<" failed="<<v.failures.size()<<"\n";return v.failures.empty()?0:1;}
