#pragma once
// Optional local Python bridge launcher for the developer AI preview.
//
// The game stays a plain TCP client: ordinary play never needs Python.  When
// `goto <level> ai <model>` cannot connect, GameSession asks this helper to
// start `python -m origamo_ai.bridge` once and the driver keeps retrying the
// socket in the background.  A bridge that the game started is owned by the
// game and is terminated when the game exits.
#include <string>

struct AiBridgeLaunchConfig {
  // Explicit interpreter.  Empty means: ORIGAMO_AI_PYTHON, a virtualenv next
  // to the package, then the best python.exe/python3.exe from the process PATH,
  // the persisted user/machine PATH, and the standard Windows install
  // locations.  A candidate that already has NumPy and PyTorch wins over
  // MSYS2/Cygwin or Windows Store aliases.
  std::string python;
  // Directory containing the origamo_ai package (normally python/ai).
  std::string package_dir;
  // Root passed to the bridge as --models-dir.
  std::string models_dir;
  std::string host="127.0.0.1";
  int port=8752;
  std::string device="cpu";
  // Empty means <models_dir>/_bridge.log.
  std::string log_path;
};

struct AiBridgeCommand {
  std::string program;
  std::string arguments;
  std::string working_directory;
};

// Quotes one argument using the CommandLineToArgvW/MSVCRT rules.  The game
// never goes through a shell, so this is only needed for CreateProcessW.
std::string quote_windows_argument(const std::string& argument);

// Default diagnostic log: <models_dir>/_bridge.log.
std::string ai_bridge_log_path(const std::string& models_dir);

// Builds the bridge command line.  `config.python` must already be resolved.
bool build_ai_bridge_command(const AiBridgeLaunchConfig& config,AiBridgeCommand& command,
                             std::string& error);

// Resolves the interpreter (explicit, environment, local virtualenv, PATH).
std::string find_ai_python(const AiBridgeLaunchConfig& config);

class AiBridgeProcess {
public:
  AiBridgeProcess(){}
  ~AiBridgeProcess();
  AiBridgeProcess(const AiBridgeProcess&)=delete;
  AiBridgeProcess& operator=(const AiBridgeProcess&)=delete;

  // Starts the bridge if this object does not already own a live process.
  // Returns false with a user-facing `error` when the interpreter cannot be
  // found or the process cannot be created.  This does not wait for the port:
  // AiDriver polls the socket so the game never freezes.
  bool start(const AiBridgeLaunchConfig& config,std::string& error);
  bool started()const{return started_;}
  bool running()const;
  unsigned long pid()const{return pid_;}
  const std::string& log_path()const{return log_path_;}

private:
  void close();
  void* process_=nullptr;
  void* job_=nullptr;
  unsigned long pid_=0;
  bool started_=false;
  std::string log_path_;
};
