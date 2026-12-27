#include "blast.h"
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>
namespace {
uint16_t le16(const unsigned char *p) { return uint16_t(p[0] | uint16_t(p[1]) << 8); }
uint32_t le32(const unsigned char *p) { return uint32_t(p[0]) | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24; }
std::vector<unsigned char> readFile(const std::string &path) {
    std::ifstream f(path.c_str(), std::ios::binary); if (!f) throw std::runtime_error("cannot open " + path);
    f.seekg(0, std::ios::end); const std::streamoff n=f.tellg(); f.seekg(0);
    if (n < 0 || uint64_t(n) > std::numeric_limits<std::size_t>::max()) throw std::runtime_error("invalid file length");
    std::vector<unsigned char> b(static_cast<std::size_t>(n)); if (!b.empty()) f.read(reinterpret_cast<char*>(&b[0]),n);
    if (!f) throw std::runtime_error("cannot read " + path);
    return b;
}
std::string key(const std::string &s) {
    if (s.size()>12) throw std::runtime_error("member name exceeds 12 bytes");
    std::string k(12,'\0');
    for (std::size_t i=0;i<s.size();++i) k[i]=char(std::toupper(static_cast<unsigned char>(s[i])));
    return k;
}
std::vector<unsigned char> member(const std::string &path,const std::string &name) {
    const std::vector<unsigned char>b=readFile(path); if(b.size()<2)throw std::runtime_error("truncated archive");
    const uint16_t n=le16(&b[0]); if(b.size()<2u+std::size_t(n)*20u)throw std::runtime_error("truncated directory");
    const std::string wanted=key(name); for(uint16_t i=0;i<n;++i){const unsigned char*e=&b[2u+std::size_t(i)*20u];
      if(!std::equal(wanted.begin(),wanted.end(),e)) continue;
      const uint32_t z=le32(e+12),o=le32(e+16);
      if(o>b.size()||z>b.size()-o) throw std::runtime_error("member outside archive");
      return std::vector<unsigned char>(b.begin()+o,b.begin()+o+z);
    }
    throw std::runtime_error("member not found: "+name);
}
struct Input{const unsigned char*p;unsigned n;};
unsigned input(void*q,unsigned char**p){Input*i=static_cast<Input*>(q);*p=const_cast<unsigned char*>(i->p);unsigned n=i->n;i->p+=n;i->n=0;return n;}
int output(void*q,unsigned char*p,unsigned n){std::vector<unsigned char>*o=static_cast<std::vector<unsigned char>*>(q);o->insert(o->end(),p,p+n);return 0;}
std::vector<unsigned char> expand(const std::vector<unsigned char>&s){if(s.size()<6)throw std::runtime_error("DCL framing truncated");
 const uint32_t expected=le32(&s[0]); if(s.size()-4>std::numeric_limits<unsigned>::max())throw std::runtime_error("member too large");
 Input i={&s[4],static_cast<unsigned>(s.size()-4)};std::vector<unsigned char>o;o.reserve(expected);int r=blast(input,&i,output,&o,0,0);
 if(r||o.size()!=expected) throw std::runtime_error("DCL expansion/size check failed");
 return o;
}
}
int main(int argc,char**argv){if(argc!=3){std::cerr<<"usage: itmdump GL00_ITM.000 MEMBER.ITM\n";return 2;}try{
 std::vector<unsigned char>s=member(argv[1],argv[2]);std::vector<unsigned char>d;
 if(key(argv[2])==key("DOG.ITM")) d=s; else d=expand(s);
 if(d.size()<2) throw std::runtime_error("ITM header truncated");
 const uint16_t n=le16(&d[0]);
 if(d.size()!=2u+std::size_t(n)*12u)throw std::runtime_error("ITM count/12-byte extent mismatch");
 std::cout<<"count="<<n<<" record_size=12 expanded_size="<<d.size()<<"\n";
 for(uint16_t i=0;i<n;++i){const unsigned char*p=&d[2u+std::size_t(i)*12u];std::cout<<std::dec<<i;
  for(unsigned j=0;j<6;++j)std::cout<<" field_"<<std::hex<<std::setw(2)<<std::setfill('0')<<(j*2)<<"=0x"<<std::setw(4)<<le16(p+j*2);
  std::cout<<"\n";} }catch(const std::exception&e){std::cerr<<"itmdump: "<<e.what()<<"\n";return 1;}return 0;}
