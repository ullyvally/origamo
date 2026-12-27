#include "resources.h"
#include "blast.h"
#include <algorithm>
#include <cctype>
#include <cstdio>
#include <fstream>
#include <limits>
#include <sstream>
#include <stdexcept>
#ifdef _WIN32
#include <windows.h>
#endif
namespace { uint16_t u16(const uint8_t*p){return uint16_t(p[0]|uint16_t(p[1])<<8);} uint32_t u32(const uint8_t*p){return uint32_t(p[0])|uint32_t(p[1])<<8|uint32_t(p[2])<<16|uint32_t(p[3])<<24;}
std::string akey(const std::string&s){if(s.size()>12)throw std::runtime_error("archive key too long");std::string k(12,0);for(size_t i=0;i<s.size();++i)k[i]=char(std::toupper((unsigned char)s[i]));return k;}
struct In{const uint8_t*p;unsigned n;}; unsigned bin(void*q,unsigned char**p){auto*i=(In*)q;*p=(unsigned char*)i->p;auto n=i->n;i->p+=n;i->n=0;return n;} int bout(void*q,unsigned char*p,unsigned n){auto*v=(std::vector<uint8_t>*)q;v->insert(v->end(),p,p+n);return 0;}
std::vector<uint8_t> expand(const std::vector<uint8_t>&s){if(s.size()<6)throw std::runtime_error("DCL frame truncated");uint32_t n=u32(s.data());In in{s.data()+4,(unsigned)s.size()-4};std::vector<uint8_t>o;o.reserve(n);int r=blast(bin,&in,bout,&o,0,0);if(r||o.size()!=n)throw std::runtime_error("DCL expansion failed");return o;}
std::string ikey(const std::string&s){if(s.size()>8)throw std::runtime_error("CEP key too long");std::string k(8,' ');std::copy(s.begin(),s.end(),k.begin());return k;}}
Archive::Archive(const std::string&p){std::ifstream f(p,std::ios::binary);if(!f)throw std::runtime_error("cannot open "+p);bytes_={std::istreambuf_iterator<char>(f),{}};}
std::vector<uint8_t> load_dcl_file(const std::string&p){std::ifstream f(p,std::ios::binary);if(!f)throw std::runtime_error("cannot open "+p);return expand(std::vector<uint8_t>{std::istreambuf_iterator<char>(f),{}});}
std::vector<uint8_t> encode_dcl_file(const std::vector<uint8_t>&b){
  // PKWARE DCL permits an uncoded-literal stream.  This deliberately favours
  // a small, auditable writer over compression: the original reader accepts
  // it and unknown save bytes round-trip exactly.
  std::vector<uint8_t>o(6);o[0]=uint8_t(b.size());o[1]=uint8_t(b.size()>>8);o[2]=uint8_t(b.size()>>16);o[3]=uint8_t(b.size()>>24);o[4]=0;o[5]=6;
  unsigned accumulator=0,bits=0;auto put=[&](unsigned v,unsigned n){accumulator|=(v&((1u<<n)-1))<<bits;bits+=n;while(bits>=8){o.push_back(uint8_t(accumulator));accumulator>>=8;bits-=8;}};
  for(uint8_t c:b){put(0,1);put(c,8);}put(1,1);put(0,7);put(0xff,8);if(bits)o.push_back(uint8_t(accumulator));return o;
}
void save_dcl_file(const std::string&p,const std::vector<uint8_t>&b){
  auto encoded=encode_dcl_file(b);std::string tmp=p+".tmp";
  {std::ofstream f(tmp,std::ios::binary|std::ios::trunc);if(!f)throw std::runtime_error("cannot write "+tmp);f.write((const char*)encoded.data(),std::streamsize(encoded.size()));if(!f)throw std::runtime_error("cannot write "+tmp);f.close();if(!f){std::remove(tmp.c_str());throw std::runtime_error("cannot close "+tmp);}}
#ifdef _WIN32
  if(!MoveFileExA(tmp.c_str(),p.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)){
    DWORD error=GetLastError();std::remove(tmp.c_str());std::ostringstream message;message<<"cannot replace "<<p<<" (Windows error "<<error<<")";throw std::runtime_error(message.str());
  }
#else
  if(std::rename(tmp.c_str(),p.c_str())!=0){std::remove(tmp.c_str());throw std::runtime_error("cannot replace "+p);}
#endif
}
std::vector<uint8_t> Archive::load(const std::string&name,bool raw)const{if(bytes_.size()<2)throw std::runtime_error("archive truncated");uint16_t n=u16(bytes_.data());if(bytes_.size()<2+size_t(n)*20)throw std::runtime_error("directory truncated");auto k=akey(name);for(unsigned i=0;i<n;++i){auto*e=bytes_.data()+2+i*20;if(!std::equal(k.begin(),k.end(),e))continue;uint32_t z=u32(e+12),o=u32(e+16);if(o>bytes_.size()||z>bytes_.size()-o)throw std::runtime_error("member bounds");std::vector<uint8_t>s(bytes_.begin()+o,bytes_.begin()+o+z);return raw?s:expand(s);}throw std::runtime_error("missing member "+name);}
CepBundle::CepBundle(std::vector<uint8_t>b):bytes_(std::move(b)){}
Image CepBundle::image(const std::string&name)const{if(bytes_.size()<6)throw std::runtime_error("CEP header");uint16_t n=u16(bytes_.data()+4);size_t base=6+size_t(n)*12;if(base>bytes_.size())throw std::runtime_error("CEP directory");auto k=ikey(name);for(unsigned i=0;i<n;++i){auto at=6+i*8;if(!std::equal(k.begin(),k.end(),bytes_.begin()+at))continue;size_t o=base+u32(bytes_.data()+6+n*8+i*4),end=i+1<n?base+u32(bytes_.data()+6+n*8+(i+1)*4):bytes_.size();if(o>end||end>bytes_.size()||end-o<20)throw std::runtime_error("CEP extent");Image im;im.width=u16(bytes_.data()+o);im.height=u16(bytes_.data()+o+2);im.origin_x=(int16_t)u16(bytes_.data()+o+8);im.origin_y=(int16_t)u16(bytes_.data()+o+10);const uint8_t*p=bytes_.data()+o+18,*stop=bytes_.data()+end;im.pixels.reserve(size_t(im.width)*im.height);for(int y=0;y<im.height;++y){size_t row=im.pixels.size();while(im.pixels.size()-row<(size_t)im.width){if(p>=stop)throw std::runtime_error("CEP stream");unsigned c=*p++;if(c==0x7e)throw std::runtime_error("early row");if(c&0x80){unsigned z=257-c;if(p>=stop||im.pixels.size()-row+z>(size_t)im.width)throw std::runtime_error("repeat");im.pixels.insert(im.pixels.end(),z,*p++);}else{unsigned z=c+1;if(size_t(stop-p)<z||im.pixels.size()-row+z>(size_t)im.width)throw std::runtime_error("literal");im.pixels.insert(im.pixels.end(),p,p+z);p+=z;}}if(p>=stop||*p++!=0x7e)throw std::runtime_error("row marker");if(y+1==im.height&&(p>=stop||*p++!=0x7f))throw std::runtime_error("end marker");}if(p!=stop)throw std::runtime_error("CEP trailing bytes");return im;}throw std::runtime_error("missing CEP key "+name);}
std::array<std::array<uint8_t,3>,256> load_palette(const Archive&a,const std::string&n){auto b=a.load(n);if(b.size()!=768)throw std::runtime_error("palette extent");std::array<std::array<uint8_t,3>,256>p{};for(int i=0;i<256;++i)for(int c=0;c<3;++c){if(b[i*3+c]>63)throw std::runtime_error("palette channel");p[i][c]=uint8_t(b[i*3+c]*4);}return p;}
std::vector<std::array<uint16_t,6>> load_itm(const Archive&a,const std::string&n){auto b=a.load(n);if(b.size()<2)throw std::runtime_error("ITM header");unsigned count=u16(b.data());if(b.size()!=2+count*12)throw std::runtime_error("ITM extent");std::vector<std::array<uint16_t,6>>v(count);for(unsigned i=0;i<count;++i)for(int j=0;j<6;++j)v[i][j]=u16(b.data()+2+i*12+j*2);return v;}
int load_tune_score(const std::string&path,unsigned ordinal){std::ifstream f(path,std::ios::binary);if(!f)throw std::runtime_error("cannot open "+path);std::vector<uint8_t>b{std::istreambuf_iterator<char>(f),{}};auto text=expand(b);std::string s(text.begin(),text.end());size_t at=s.find("SCORES"),end=s.find("SPEED",at);if(at==std::string::npos||end==std::string::npos)throw std::runtime_error("TUNE.DAT score section");std::vector<int>scores;for(size_t i=at+6;i<end;){if(s[i]=='/'&&i+1<end&&s[i+1]=='/'){while(i<end&&s[i]!='\n')++i;continue;}if(std::isdigit((unsigned char)s[i])){int value=0;while(i<end&&std::isdigit((unsigned char)s[i]))value=value*10+(s[i++]-'0');scores.push_back(value);}else ++i;}if(ordinal>=scores.size())throw std::runtime_error("TUNE.DAT score ordinal");return scores[ordinal];}
