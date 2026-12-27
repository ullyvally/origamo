#include "ai_bridge.h"

#include <cerrno>
#include <cstring>
#include <sstream>

#if defined(_WIN32)
#  define WIN32_LEAN_AND_MEAN
#  include <winsock2.h>
#  include <ws2tcpip.h>
#  include <windows.h>
#else
#  include <sys/types.h>
#  include <sys/socket.h>
#  include <sys/select.h>
#  include <netinet/in.h>
#  include <netinet/tcp.h>
#  include <netdb.h>
#  include <unistd.h>
#endif

namespace {
#if defined(_WIN32)
using RawSocket=SOCKET;
const RawSocket raw_invalid=INVALID_SOCKET;
void close_raw(RawSocket s){if(s!=INVALID_SOCKET)::closesocket(s);}
#else
using RawSocket=int;
const RawSocket raw_invalid=-1;
void close_raw(RawSocket s){if(s>=0)::close(s);}
#endif
RawSocket raw(std::intptr_t value){return static_cast<RawSocket>(value);}
std::intptr_t opaque(RawSocket value){return static_cast<std::intptr_t>(value);}
}

AiBridgeClient::AiBridgeClient(){
#if defined(_WIN32)
  WSADATA data;
  WSAStartup(MAKEWORD(2,2),&data);
#endif
}

AiBridgeClient::~AiBridgeClient(){close();
#if defined(_WIN32)
  WSACleanup();
#endif
}

AiBridgeClient::Socket AiBridgeClient::invalid_socket(){return opaque(raw_invalid);}

void AiBridgeClient::close(){
  if(socket_!=invalid_socket()){close_raw(raw(socket_));socket_=invalid_socket();}
  receive_buffer_.clear();
  model_name_.clear();
  model_params_.clear();
  phase_=Phase::Done;
  use_queued_=false;
}

bool AiBridgeClient::open(const std::string& host,int port,std::string& error){
  close();
  RawSocket s=::socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);
  if(s==raw_invalid){error="socket() failed";return false;}
  struct addrinfo hints;
  std::memset(&hints,0,sizeof(hints));
  hints.ai_family=AF_INET;hints.ai_socktype=SOCK_STREAM;
  struct addrinfo* result=nullptr;
  std::ostringstream service;service<<port;
  if(::getaddrinfo(host.c_str(),service.str().c_str(),&hints,&result)!=0||!result){error="cannot resolve AI bridge host";close_raw(s);return false;}
  bool connected=::connect(s,result->ai_addr,static_cast<int>(result->ai_addrlen))==0;
  ::freeaddrinfo(result);
  if(!connected){error="AI bridge not reachable at "+host+":"+service.str();close_raw(s);return false;}
  socket_=opaque(s);
  // Only the rare blocking request read uses this timeout; the handshake is
  // driven by select() and never waits here.
  apply_timeout(5000);
  phase_=Phase::Greeting;
  use_queued_=false;
  return true;
}

void AiBridgeClient::apply_timeout(int milliseconds){
#if defined(_WIN32)
  DWORD timeout=DWORD(milliseconds<1?1:milliseconds);
  if(socket_!=invalid_socket()){
    ::setsockopt(raw(socket_),SOL_SOCKET,SO_RCVTIMEO,reinterpret_cast<const char*>(&timeout),sizeof(timeout));
    ::setsockopt(raw(socket_),SOL_SOCKET,SO_SNDTIMEO,reinterpret_cast<const char*>(&timeout),sizeof(timeout));
  }
#else
  struct timeval timeout;timeout.tv_sec=milliseconds/1000;timeout.tv_usec=(milliseconds%1000)*1000;
  if(socket_!=invalid_socket()){
    ::setsockopt(raw(socket_),SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout));
    ::setsockopt(raw(socket_),SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout));
  }
#endif
}

bool AiBridgeClient::start_use(const std::string& name,std::string& error){
  if(!connected()){error="AI bridge is not connected";return false;}
  if(name.empty())return true;
  const std::string payload="USE "+name+"\nEND\n";
  std::size_t sent=0;
  while(sent<payload.size()){
    int written=static_cast<int>(::send(raw(socket_),payload.data()+sent,static_cast<int>(payload.size()-sent),0));
    if(written<=0){error="AI bridge send failed";return false;}
    sent+=static_cast<std::size_t>(written);
  }
  model_params_.clear();
  use_queued_=true;
  return true;
}

bool AiBridgeClient::parse_ready_line(const std::string& line,bool& end,std::string& error){
  if(line=="END"){end=true;return true;}
  end=false;
  std::istringstream stream(line);
  std::string tag;stream>>tag;
  if(tag=="READY")stream>>model_name_;
  else if(tag=="PARAM"){
    std::string key;stream>>key;
    std::string value;std::getline(stream,value);
    std::size_t begin=value.find_first_not_of(" \t");
    model_params_.push_back(std::make_pair(key,begin==std::string::npos?std::string():value.substr(begin)));
  }else if(tag=="ERROR"){
    error=line.size()>6?line.substr(6):"AI bridge error";
    return false;
  }
  // Unknown tags are ignored so the bridge can add harmless extra lines.
  return true;
}

bool AiBridgeClient::readable_now()const{
  if(socket_==invalid_socket())return false;
  fd_set set;
  FD_ZERO(&set);
  FD_SET(raw(socket_),&set);
  struct timeval timeout;timeout.tv_sec=0;timeout.tv_usec=0;
#if defined(_WIN32)
  int ready=::select(0,&set,nullptr,nullptr,&timeout);  // nfds is ignored on Windows
#else
  int ready=::select(static_cast<int>(raw(socket_))+1,&set,nullptr,nullptr,&timeout);
#endif
  return ready>0&&FD_ISSET(raw(socket_),&set)!=0;
}

AiBridgeClient::LineRead AiBridgeClient::read_line_nowait(std::string& line,std::string& error){
  for(;;){
    std::size_t newline=receive_buffer_.find('\n');
    if(newline!=std::string::npos){
      line=receive_buffer_.substr(0,newline);
      receive_buffer_.erase(0,newline+1);
      if(!line.empty()&&line.back()=='\r')line.pop_back();
      return LineRead::Line;
    }
    if(!readable_now())return LineRead::Pending;
    char buffer[1024];
    int received=static_cast<int>(::recv(raw(socket_),buffer,sizeof(buffer),0));
    if(received==0){error="AI bridge connection closed";return LineRead::Error;}
    if(received<0){
#if defined(_WIN32)
      int code=::WSAGetLastError();
      if(code==WSAEWOULDBLOCK)return LineRead::Pending;
#else
      if(errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR)return LineRead::Pending;
#endif
      error="AI bridge connection closed";return LineRead::Error;
    }
    receive_buffer_.append(buffer,static_cast<std::size_t>(received));
  }
}

AiBridgeClient::Handshake AiBridgeClient::poll_handshake(std::string& error){
  if(!connected()){error="AI bridge is not connected";return Handshake::Failed;}
  for(;;){
    if(phase_==Phase::Done)return Handshake::Ready;
    std::string line;
    LineRead result=read_line_nowait(line,error);
    if(result==LineRead::Error)return Handshake::Failed;
    if(result==LineRead::Pending)return Handshake::Waiting;
    if(phase_==Phase::Greeting){
      std::istringstream stream(line);
      std::string tag;stream>>tag>>model_name_;
      if(tag!="READY"){error="unexpected AI bridge greeting";return Handshake::Failed;}
      phase_=use_queued_?Phase::UseReply:Phase::Done;
      continue;
    }
    // Phase::UseReply: consume the ready block up to END.
    bool end=false;
    if(!parse_ready_line(line,end,error))return Handshake::Failed;
    if(end)phase_=Phase::Done;
  }
}

bool AiBridgeClient::read_line(std::string& line,std::string& error){
  for(;;){
    std::size_t newline=receive_buffer_.find('\n');
    if(newline!=std::string::npos){
      line=receive_buffer_.substr(0,newline);
      receive_buffer_.erase(0,newline+1);
      if(!line.empty()&&line.back()=='\r')line.pop_back();
      return true;
    }
    char buffer[1024];
    int received=static_cast<int>(::recv(raw(socket_),buffer,sizeof(buffer),0));
    if(received==0){error="AI bridge connection closed";return false;}
    if(received<0){
      // A receive timeout is not a closed connection; report it distinctly so a
      // slow model load is not mistaken for a dead bridge.
#if defined(_WIN32)
      const int code=::WSAGetLastError();
      const bool timeout=code==WSAETIMEDOUT||code==WSAEWOULDBLOCK;
#else
      const bool timeout=errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR;
#endif
      error=timeout?"AI bridge response timed out":"AI bridge connection closed";
      return false;
    }
    receive_buffer_.append(buffer,static_cast<std::size_t>(received));
  }
}

bool AiBridgeClient::request(const AiObservation& observation,bool have_outcome,
                             int last_native_outcome,bool aborted,AiOption& option,std::string& error){
  if(!connected()){error="AI bridge is not connected";return false;}
  apply_timeout(5000);
  std::ostringstream out;
  out<<"STATE\n";
  out<<"LEVEL "<<observation.level<<"\n";
  out<<"DIFF "<<observation.difficulty<<"\n";
  out<<"TICKS "<<observation.ticks<<"\n";
  out<<"DUMPED "<<observation.dumped<<"\n";
  out<<"STATUS "<<observation.status<<"\n";
  out<<"SELECTED "<<(observation.selected_active?1:0)<<' '<<observation.selected_type<<' '<<observation.selected_orientation<<"\n";
  for(std::size_t i=0;i<observation.targets.size();++i){
    const AiTargetRecord& t=observation.targets[i];
    out<<"TARGET "<<t.id<<' '<<t.x<<' '<<t.y<<' '<<t.kind<<' '<<t.state<<' '<<t.group<<' '<<t.variant<<"\n";
  }
  for(std::size_t i=0;i<observation.pieces.size();++i){
    const AiPieceRecord& p=observation.pieces[i];
    out<<"PIECE "<<p.id<<' '<<p.type<<' '<<p.orientation<<' '<<p.x<<' '<<p.y<<' '<<p.area<<"\n";
  }
  out<<"OUTCOME "<<(have_outcome?1:0)<<' '<<last_native_outcome<<' '<<(aborted?1:0)<<"\n";
  out<<"END\n";
  const std::string payload=out.str();
  std::size_t sent=0;
  while(sent<payload.size()){
    int written=static_cast<int>(::send(raw(socket_),payload.data()+sent,static_cast<int>(payload.size()-sent),0));
    if(written<=0){error="AI bridge send failed";return false;}
    sent+=static_cast<std::size_t>(written);
  }
  option=AiOption();
  for(;;){
    std::string line;
    if(!read_line(line,error))return false;
    if(line=="END")break;
    std::istringstream stream(line);
    std::string tag;stream>>tag;
    if(tag=="ACTION"){
      stream>>option.kind>>option.piece_id>>option.rotation>>option.target_id>>option.anchor>>option.duration;
    }else if(tag=="INFO"){
      stream>>option.q>>option.family;
    }else if(tag=="READY"){
      stream>>model_name_;
    }else if(tag=="ERROR"){
      error=line.size()>6?line.substr(6):"AI bridge error";
      return false;
    }
  }
  return true;
}
