#include "ai_bridge_launch.h"

#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <sstream>
#include <vector>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

namespace {
#ifdef _WIN32
std::wstring widen(const std::string& text){
  if(text.empty())return std::wstring();
  int count=MultiByteToWideChar(CP_UTF8,0,text.data(),int(text.size()),nullptr,0);
  UINT code_page=CP_UTF8;
  if(count<=0){
    code_page=CP_ACP;
    count=MultiByteToWideChar(code_page,0,text.data(),int(text.size()),nullptr,0);
  }
  if(count<=0)return std::wstring();
  std::wstring out(std::size_t(count),L'\0');
  MultiByteToWideChar(code_page,0,text.data(),int(text.size()),&out[0],count);
  return out;
}

std::string narrow(const std::wstring& text){
  if(text.empty())return std::string();
  int count=WideCharToMultiByte(CP_UTF8,0,text.data(),int(text.size()),nullptr,0,nullptr,nullptr);
  if(count<=0)return std::string();
  std::string out(std::size_t(count),'\0');
  WideCharToMultiByte(CP_UTF8,0,text.data(),int(text.size()),&out[0],count,nullptr,nullptr);
  return out;
}

std::wstring absolute_path_w(const std::wstring& path){
  if(path.empty())return std::wstring();
  DWORD size=GetFullPathNameW(path.c_str(),0,nullptr,nullptr);
  if(size==0)return path;
  for(int attempt=0;attempt<4;++attempt){
    std::vector<wchar_t> buffer(std::size_t(size)+1);
    DWORD written=GetFullPathNameW(path.c_str(),DWORD(buffer.size()),&buffer[0],nullptr);
    if(written>0&&written<buffer.size())return std::wstring(&buffer[0],written);
    if(written==0)return path;
    size=written;
  }
  return path;
}

std::string absolute_path(const std::string& path){
  return narrow(absolute_path_w(widen(path)));
}

bool file_exists_w(const std::wstring& path){
  DWORD attributes=GetFileAttributesW(path.c_str());
  return attributes!=INVALID_FILE_ATTRIBUTES&&(attributes&FILE_ATTRIBUTE_DIRECTORY)==0;
}

bool directory_exists_w(const std::wstring& path){
  DWORD attributes=GetFileAttributesW(path.c_str());
  return attributes!=INVALID_FILE_ATTRIBUTES&&(attributes&FILE_ATTRIBUTE_DIRECTORY)!=0;
}

std::wstring environment_value(const wchar_t* name){
  DWORD size=GetEnvironmentVariableW(name,nullptr,0);
  if(size==0)return std::wstring();
  std::vector<wchar_t> buffer(std::size_t(size)+1);
  DWORD written=GetEnvironmentVariableW(name,&buffer[0],DWORD(buffer.size()));
  if(written==0||written>=buffer.size())return std::wstring();
  return std::wstring(&buffer[0],written);
}

std::string win32_error_text(DWORD code){
  wchar_t* buffer=nullptr;
  DWORD count=FormatMessageW(FORMAT_MESSAGE_ALLOCATE_BUFFER|FORMAT_MESSAGE_FROM_SYSTEM|
                                 FORMAT_MESSAGE_IGNORE_INSERTS,
                             nullptr,code,0,reinterpret_cast<LPWSTR>(&buffer),0,nullptr);
  std::string text;
  if(count>0&&buffer)text=narrow(std::wstring(buffer,count));
  if(buffer)LocalFree(buffer);
  while(!text.empty()&&(text.back()=='\r'||text.back()=='\n'||text.back()==' '))text.pop_back();
  if(text.empty()){
    std::ostringstream out;
    out<<"Windows error "<<code;
    text=out.str();
  }
  return text;
}

#endif

std::string join_path(const std::string& left,const std::string& right){
  if(left.empty())return right;
  if(right.empty())return left;
  char last=left.back();
  if(last=='/'||last=='\\')return left+right;
  return left+"/"+right;
}
}

std::string quote_windows_argument(const std::string& argument){
  bool quote=argument.empty();
  for(std::size_t i=0;i<argument.size()&&!quote;++i){
    char c=argument[i];
    if(c==' '||c=='\t'||c=='\n'||c=='\v'||c=='"')quote=true;
  }
  if(!quote)return argument;
  std::string out;
  out.push_back('"');
  std::size_t backslashes=0;
  for(std::size_t i=0;i<argument.size();++i){
    char c=argument[i];
    if(c=='\\'){
      ++backslashes;
      continue;
    }
    if(c=='"'){
      out.append(backslashes*2+1,'\\');
      out.push_back('"');
    }else{
      out.append(backslashes,'\\');
      out.push_back(c);
    }
    backslashes=0;
  }
  out.append(backslashes*2,'\\');
  out.push_back('"');
  return out;
}

std::string ai_bridge_log_path(const std::string& models_dir){
  if(models_dir.empty())return "origamo_bridge.log";
  return join_path(models_dir,"_bridge.log");
}

bool build_ai_bridge_command(const AiBridgeLaunchConfig& config,AiBridgeCommand& command,
                             std::string& error){
  command=AiBridgeCommand();
  error.clear();
  if(config.python.empty()){
    error="AI bridge Python interpreter is not configured";
    return false;
  }
  if(config.models_dir.empty()){
    error="AI models directory is not configured";
    return false;
  }
  if(config.port<1||config.port>65535){
    error="invalid AI bridge port";
    return false;
  }
  std::ostringstream arguments;
  arguments<<"-m origamo_ai.bridge"
           <<" --models-dir "<<quote_windows_argument(config.models_dir)
           <<" --host "<<quote_windows_argument(config.host.empty()?"127.0.0.1":config.host)
           <<" --port "<<config.port
           <<" --device "<<quote_windows_argument(config.device.empty()?"cpu":config.device);
  command.program=config.python;
  command.arguments=arguments.str();
  command.working_directory=config.package_dir;
  return true;
}

#ifdef _WIN32
namespace {

std::string lowercase_ascii(std::string text){
  for(std::size_t i=0;i<text.size();++i){
    text[i]=char(std::tolower(static_cast<unsigned char>(text[i])));
  }
  return text;
}

bool contains_text(const std::string& text,const std::string& needle){
  return text.find(needle)!=std::string::npos;
}

// True when this interpreter has the two packages the live bridge imports at
// startup.  The check is deliberately filesystem-only: probing by launching
// `python -c "import ..."` would block the UI while the bridge is starting.
bool has_ai_packages(const std::string& python){
  std::wstring executable=widen(python);
  std::size_t slash=executable.find_last_of(L"/\\");
  std::wstring directory=slash==std::wstring::npos?std::wstring(L"."):executable.substr(0,slash);
  const wchar_t* site_dirs[]={L"Lib/site-packages",L"lib/site-packages"};
  for(const wchar_t* site:site_dirs){
    const std::wstring base=directory+L"/"+site;
    if(directory_exists_w(base+L"/numpy")&&directory_exists_w(base+L"/torch"))return true;
  }
  // MSYS2/Cygwin-style layouts put packages under lib/pythonX.Y/site-packages.
  WIN32_FIND_DATAW data;
  HANDLE found=FindFirstFileW((directory+L"/lib/python*").c_str(),&data);
  if(found!=INVALID_HANDLE_VALUE){
    do{
      if((data.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY)==0)continue;
      if(data.cFileName[0]==L'.')continue;
      const std::wstring base=directory+L"/lib/"+data.cFileName+L"/site-packages";
      if(directory_exists_w(base+L"/numpy")&&directory_exists_w(base+L"/torch")){
        FindClose(found);
        return true;
      }
    }while(FindNextFileW(found,&data));
    FindClose(found);
  }
  return false;
}

int python_candidate_score(const std::string& path){
  const std::string lower=lowercase_ascii(path);
  int score=has_ai_packages(path)?1000:0;
  // Running the game from an MSYS2 shell puts its mingw64/bin first on PATH.
  // That Python is a perfectly valid interpreter but normally has no NumPy or
  // PyTorch, so it must never win over a real AI environment.
  if(contains_text(lower,"\\msys2\\")||contains_text(lower,"\\msys64\\")||
     contains_text(lower,"\\mingw32\\")||contains_text(lower,"\\mingw64\\")||
     contains_text(lower,"\\ucrt64\\")||contains_text(lower,"\\cygwin\\")){
    score-=2000;
  }
  if(contains_text(lower,"\\windowsapps\\"))score-=1000;
  return score;
}

void add_candidate(std::vector<std::string>& candidates,const std::string& path){
  if(path.empty()||!file_exists_w(widen(path)))return;
  const std::string absolute=absolute_path(path);
  const std::string key=lowercase_ascii(absolute);
  for(const std::string& existing:candidates){
    if(lowercase_ascii(existing)==key)return;
  }
  candidates.push_back(absolute);
}

void add_python_in_directory(std::vector<std::string>& candidates,const std::string& directory){
  add_candidate(candidates,join_path(directory,"python.exe"));
  add_candidate(candidates,join_path(directory,"python3.exe"));
}

void add_python_under_pattern(std::vector<std::string>& candidates,const std::string& parent,
                              const std::wstring& pattern){
  if(parent.empty())return;
  WIN32_FIND_DATAW data;
  HANDLE found=FindFirstFileW(widen(join_path(parent,narrow(pattern))).c_str(),&data);
  if(found==INVALID_HANDLE_VALUE)return;
  do{
    if((data.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY)==0)continue;
    if(data.cFileName[0]==L'.')continue;
    add_python_in_directory(candidates,join_path(parent,narrow(data.cFileName)));
  }while(FindNextFileW(found,&data));
  FindClose(found);
}

std::string environment_path_child(const wchar_t* variable,const std::string& child){
  const std::wstring value=environment_value(variable);
  if(value.empty())return std::string();
  return join_path(narrow(value),child);
}

void add_path_entries(std::vector<std::string>& candidates,const std::wstring& value){
  std::size_t start=0;
  while(start<=value.size()){
    const std::size_t end=value.find(L';',start);
    std::wstring entry=value.substr(start,end==std::wstring::npos?std::wstring::npos:end-start);
    if(!entry.empty()&&entry.front()=='"'&&entry.back()=='"')entry=entry.substr(1,entry.size()-2);
    if(!entry.empty())add_python_in_directory(candidates,narrow(entry));
    if(end==std::wstring::npos)break;
    start=end+1;
  }
}

// The process PATH can be deliberately rewritten by a launcher or an MSYS2
// shell.  The registry still records the user's and machine's real PATH, which
// is where a normal AI environment is registered.
std::wstring registry_environment_value(HKEY root,const wchar_t* key,const wchar_t* name){
  HKEY handle=nullptr;
  if(RegOpenKeyExW(root,key,0,KEY_QUERY_VALUE,&handle)!=ERROR_SUCCESS)return std::wstring();
  DWORD type=0,size=0;
  LONG status=RegQueryValueExW(handle,name,nullptr,&type,nullptr,&size);
  if(status!=ERROR_SUCCESS||(type!=REG_SZ&&type!=REG_EXPAND_SZ)||size<sizeof(wchar_t)){
    RegCloseKey(handle);
    return std::wstring();
  }
  std::vector<wchar_t> buffer(size/sizeof(wchar_t)+1,0);
  status=RegQueryValueExW(handle,name,nullptr,&type,reinterpret_cast<LPBYTE>(buffer.data()),&size);
  RegCloseKey(handle);
  if(status!=ERROR_SUCCESS)return std::wstring();
  buffer.back()=0;
  std::wstring value=buffer.data();
  if(type==REG_EXPAND_SZ){
    const DWORD needed=ExpandEnvironmentStringsW(value.c_str(),nullptr,0);
    if(needed>1){
      std::vector<wchar_t> expanded(needed,0);
      if(ExpandEnvironmentStringsW(value.c_str(),expanded.data(),needed)>0)value=expanded.data();
    }
  }
  return value;
}

void collect_path_candidates(std::vector<std::string>& candidates){
  add_path_entries(candidates,environment_value(L"PATH"));
  add_path_entries(candidates,registry_environment_value(HKEY_CURRENT_USER,L"Environment",L"Path"));
  add_path_entries(candidates,registry_environment_value(
    HKEY_LOCAL_MACHINE,L"SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment",L"Path"));
}

void collect_standard_candidates(std::vector<std::string>& candidates){
  // Common per-user and machine-wide install locations.  PATH is often stale
  // when the game is launched from a build shell, so these are searched too.
  add_python_under_pattern(candidates,
    environment_path_child(L"LOCALAPPDATA","Programs/Python"),L"Python*");
  add_python_under_pattern(candidates,
    environment_path_child(L"PROGRAMFILES",""),L"Python*");
  add_python_under_pattern(candidates,
    environment_path_child(L"PROGRAMFILES(X86)",""),L"Python*");
  add_python_under_pattern(candidates,
    environment_path_child(L"USERPROFILE","AppData/Local/Programs/Python"),L"Python*");
  add_python_under_pattern(candidates,"C:/",L"Python*");
}

}  // namespace
#endif

std::string find_ai_python(const AiBridgeLaunchConfig& config){
  if(!config.python.empty())return config.python;
#ifdef _WIN32
  const std::wstring from_environment=environment_value(L"ORIGAMO_AI_PYTHON");
  if(!from_environment.empty())return narrow(from_environment);

  std::vector<std::string> candidates;
  const std::string package=absolute_path(config.package_dir);
  const std::string venv_candidates[]={
    join_path(package,".venv/Scripts/python.exe"),
    join_path(package,"venv/Scripts/python.exe"),
    join_path(package,"env/Scripts/python.exe"),
  };
  for(const std::string& candidate:venv_candidates)add_candidate(candidates,candidate);
  // Also accept a virtualenv at the repository root (the parent of python/ai).
  std::string parent=package;
  std::size_t slash=parent.find_last_of("/\\");
  if(slash!=std::string::npos){
    parent=parent.substr(0,slash);
    add_candidate(candidates,join_path(parent,".venv/Scripts/python.exe"));
    add_candidate(candidates,join_path(parent,"venv/Scripts/python.exe"));
  }

  collect_path_candidates(candidates);
  collect_standard_candidates(candidates);
  if(candidates.empty())return std::string();

  // Prefer an interpreter that actually has the AI dependencies; break ties
  // by rejecting MSYS2/Cygwin and Windows Store aliases before a normal
  // CPython.  The sort is stable so PATH order still matters within a tier.
  std::stable_sort(candidates.begin(),candidates.end(),
    [](const std::string& left,const std::string& right){
      return python_candidate_score(left)>python_candidate_score(right);
    });
  return candidates.front();
#else
  const char* from_environment=std::getenv("ORIGAMO_AI_PYTHON");
  if(from_environment&&*from_environment)return from_environment;
  return "python3";
#endif
}

AiBridgeProcess::~AiBridgeProcess(){
  close();
}

void AiBridgeProcess::close(){
#ifdef _WIN32
  // Closing the job first terminates a bridge assigned to it.  The fallback
  // TerminateProcess covers systems where nested jobs are not available.
  if(job_){
    CloseHandle(static_cast<HANDLE>(job_));
    job_=nullptr;
  }
  if(process_){
    HANDLE process=static_cast<HANDLE>(process_);
    if(WaitForSingleObject(process,0)==WAIT_TIMEOUT)TerminateProcess(process,0);
    WaitForSingleObject(process,2000);
    CloseHandle(process);
    process_=nullptr;
  }
#endif
  pid_=0;
  started_=false;
}

bool AiBridgeProcess::running()const{
#ifdef _WIN32
  if(!process_)return false;
  DWORD code=0;
  return GetExitCodeProcess(static_cast<HANDLE>(process_),&code)!=0&&code==STILL_ACTIVE;
#else
  return false;
#endif
}

bool AiBridgeProcess::start(const AiBridgeLaunchConfig& config,std::string& error){
  error.clear();
#ifdef _WIN32
  if(running())return true;
  close();

  AiBridgeLaunchConfig resolved=config;
  if(resolved.python.empty())resolved.python=find_ai_python(resolved);
  if(resolved.python.empty()){
    error="could not find Python for the AI bridge; set --ai-python <python.exe> "
          "or ORIGAMO_AI_PYTHON";
    return false;
  }
  if(resolved.python.find('/')!=std::string::npos||resolved.python.find('\\')!=std::string::npos){
    resolved.python=absolute_path(resolved.python);
  }
  if(resolved.models_dir.empty()){
    error="AI models directory is not configured";
    return false;
  }

  resolved.models_dir=absolute_path(resolved.models_dir);
  if(resolved.package_dir.empty()){
    std::size_t slash=resolved.models_dir.find_last_of("/\\");
    if(slash!=std::string::npos&&slash>0)resolved.package_dir=resolved.models_dir.substr(0,slash);
  }else{
    resolved.package_dir=absolute_path(resolved.package_dir);
  }
  if(!directory_exists_w(widen(resolved.models_dir))){
    error="AI models directory not found: "+resolved.models_dir;
    return false;
  }
  if(resolved.log_path.empty())resolved.log_path=ai_bridge_log_path(resolved.models_dir);
  else resolved.log_path=absolute_path(resolved.log_path);
  log_path_=resolved.log_path;

  AiBridgeCommand command;
  if(!build_ai_bridge_command(resolved,command,error))return false;
  if(!command.working_directory.empty()&&!directory_exists_w(widen(command.working_directory))){
    // The package may be installed outside this tree; let Python search its
    // normal sys.path instead of failing on a stale working directory.
    command.working_directory.clear();
  }

  SECURITY_ATTRIBUTES security;
  security.nLength=sizeof(security);
  security.lpSecurityDescriptor=nullptr;
  security.bInheritHandle=TRUE;

  HANDLE input=CreateFileW(L"NUL",GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE,&security,
                           OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
  HANDLE output=CreateFileW(widen(resolved.log_path).c_str(),
                            FILE_APPEND_DATA,FILE_SHARE_READ|FILE_SHARE_WRITE,&security,
                            OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
  if(output==INVALID_HANDLE_VALUE)output=CreateFileW(L"NUL",GENERIC_WRITE,
                                                     FILE_SHARE_READ|FILE_SHARE_WRITE,
                                                     &security,OPEN_EXISTING,
                                                     FILE_ATTRIBUTE_NORMAL,nullptr);
  if(input==INVALID_HANDLE_VALUE)input=nullptr;

  if(output!=INVALID_HANDLE_VALUE){
    std::ostringstream header;
    header<<"--- Origamo AI bridge ---\r\n"
          <<"command: "<<quote_windows_argument(command.program)<<" "<<command.arguments<<"\r\n"
          <<"working directory: "
          <<(command.working_directory.empty()?"(inherited)":command.working_directory)<<"\r\n";
    std::string text=header.str();
    DWORD written=0;
    WriteFile(output,text.data(),DWORD(text.size()),&written,nullptr);
  }

  STARTUPINFOEXW startup;
  ZeroMemory(&startup,sizeof(startup));
  startup.StartupInfo.cb=sizeof(startup);
  startup.StartupInfo.dwFlags=STARTF_USESTDHANDLES;
  startup.StartupInfo.hStdInput=input?input:nullptr;
  startup.StartupInfo.hStdOutput=output!=INVALID_HANDLE_VALUE?output:nullptr;
  startup.StartupInfo.hStdError=startup.StartupInfo.hStdOutput;

  SIZE_T attribute_size=0;
  InitializeProcThreadAttributeList(nullptr,1,0,&attribute_size);
  std::vector<unsigned char> attribute_storage(attribute_size?attribute_size:1);
  startup.lpAttributeList=reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(&attribute_storage[0]);
  bool attributes_initialized=attribute_size>0&&
    InitializeProcThreadAttributeList(startup.lpAttributeList,1,0,&attribute_size)!=FALSE;
  bool attributes_ready=attributes_initialized;
  HANDLE inherited[2];
  DWORD inherited_count=0;
  if(startup.StartupInfo.hStdInput)inherited[inherited_count++]=startup.StartupInfo.hStdInput;
  if(startup.StartupInfo.hStdOutput)inherited[inherited_count++]=startup.StartupInfo.hStdOutput;
  if(attributes_ready&&inherited_count>0){
    if(!UpdateProcThreadAttribute(startup.lpAttributeList,0,PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                                  inherited,sizeof(HANDLE)*inherited_count,nullptr,nullptr)){
      attributes_ready=false;
    }
  }
  if(!attributes_ready)startup.lpAttributeList=nullptr;

  std::wstring program=widen(command.program);
  std::wstring command_line=widen(quote_windows_argument(command.program)+" "+command.arguments);
  std::wstring working_directory=widen(command.working_directory);
  PROCESS_INFORMATION process_info;
  ZeroMemory(&process_info,sizeof(process_info));
  BOOL created=CreateProcessW(program.empty()?nullptr:program.c_str(),
                              command_line.empty()?nullptr:&command_line[0],
                              nullptr,nullptr,TRUE,CREATE_NO_WINDOW,nullptr,
                              working_directory.empty()?nullptr:working_directory.c_str(),
                              &startup.StartupInfo,&process_info);

  if(attributes_initialized)DeleteProcThreadAttributeList(
    reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(&attribute_storage[0]));
  if(input)CloseHandle(input);
  if(output!=INVALID_HANDLE_VALUE)CloseHandle(output);

  if(!created){
    DWORD code=GetLastError();
    error="failed to start the Python bridge: "+win32_error_text(code);
    if(!resolved.log_path.empty())error+=" (see "+resolved.log_path+")";
    return false;
  }

  CloseHandle(process_info.hThread);
  process_=process_info.hProcess;
  pid_=process_info.dwProcessId;
  started_=true;

  HANDLE job=CreateJobObjectW(nullptr,nullptr);
  if(job){
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits;
    ZeroMemory(&limits,sizeof(limits));
    limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    bool assigned=false;
    if(SetInformationJobObject(job,JobObjectExtendedLimitInformation,&limits,sizeof(limits))){
      assigned=AssignProcessToJobObject(job,process_info.hProcess)!=FALSE;
    }
    if(assigned)job_=job;
    else CloseHandle(job);
  }
  return true;
#else
  (void)config;
  error="automatic AI bridge start is not available on this platform; start "
        "`python -m origamo_ai.bridge` manually";
  return false;
#endif
}
