#include "editor_level.h"
#include "editor_ui.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <vector>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <unistd.h>
#endif

namespace {
std::string executable_path() {
#ifdef _WIN32
  std::vector<char> path(32768);
  DWORD size = GetModuleFileNameA(nullptr, path.data(), DWORD(path.size()));
  if (!size || size >= path.size()) return std::string();
  return std::string(path.data(), size);
#else
  std::vector<char> path(4096);
  ssize_t size = readlink("/proc/self/exe", path.data(), path.size());
  if (size <= 0 || size_t(size) >= path.size()) return std::string();
  return std::string(path.data(), size_t(size));
#endif
}

bool data_root_valid(const std::string& root) {
  const char* required[] = {"TUNE.DAT",        "GL00_CEP.000",  "GL00_CEP.001",
                            "GL00_CEP.009",    "GL00_ITM.000",  "GL00_PAL.000",
                            "NTOPAZ11.FNP"};
  for (const char* name : required)
    if (!editor_file_exists(editor_join(root, name))) return false;
  return true;
}

std::string find_data_root(const std::string& explicit_root) {
  if (!explicit_root.empty()) {
    if (data_root_valid(explicit_root)) return explicit_root;
    throw std::runtime_error("not an Origamo data directory: " + explicit_root);
  }
  std::vector<std::string> candidates;
  std::string executable = executable_path();
  std::string executable_dir = editor_dirname(executable);
  if (!executable_dir.empty()) {
    candidates.push_back(editor_join(executable_dir, "gamedata"));
    candidates.push_back(editor_join(executable_dir, "../../original_files"));
    candidates.push_back(editor_join(executable_dir, "../original_files"));
  }
  candidates.push_back("gamedata");
  candidates.push_back("original_files");
  candidates.push_back("../../original_files");
  candidates.push_back("../original_files");
  candidates.push_back(".");
  for (const std::string& candidate : candidates)
    if (data_root_valid(candidate)) return candidate;
  throw std::runtime_error(
      "cannot find the Origamo data directory (pass it as the first argument)");
}

void usage() {
  std::cout
      << "Origamo Level Editor\n"
      << "\n"
      << "Usage: origamo_level_editor [data-root] [options]\n"
      << "\n"
      << "Options:\n"
      << "  --load-original N     start with original level ordinal N (0-based)\n"
      << "  --load-file PATH      start with an enhance/levels or editor txt level\n"
      << "  --save PATH           write the level under enhance/ and exit (no GUI)\n"
      << "  --screenshot PATH     render one UI frame to PNG and exit\n"
      << "  --size WxH            screenshot/window size (default 1500x850)\n"
      << "  --list-levels         list original and enhanced level files\n"
      << "  --help                show this text\n"
      << "\n"
      << "With no --save/--screenshot the interactive editor opens.\n"
      << "Saved levels use enhance/levels/<name>.txt by default.\n";
}

struct Options {
  std::string data_root;
  bool load_original_set = false;
  unsigned load_original = 0;
  std::string load_file;
  std::string save_path;
  std::string screenshot;
  int width = 1500;
  int height = 850;
  bool list_levels = false;
  bool help = false;
};

Options parse_options(int argc, char** argv) {
  Options options;
  for (int i = 1; i < argc; ++i) {
    std::string arg = argv[i];
    auto value = [&]() -> std::string {
      if (i + 1 >= argc) throw std::runtime_error("missing value after " + arg);
      return argv[++i];
    };
    if (arg == "--help" || arg == "-h") {
      options.help = true;
    } else if (arg == "--list-levels") {
      options.list_levels = true;
    } else if (arg == "--load-original") {
      options.load_original = unsigned(std::stoul(value()));
      options.load_original_set = true;
    } else if (arg == "--load-file") {
      options.load_file = value();
    } else if (arg == "--save") {
      options.save_path = value();
    } else if (arg == "--screenshot") {
      options.screenshot = value();
    } else if (arg == "--size") {
      std::string size = value();
      size_t x = size.find_first_of("xX");
      if (x == std::string::npos) throw std::runtime_error("bad --size: " + size);
      options.width = std::stoi(size.substr(0, x));
      options.height = std::stoi(size.substr(x + 1));
    } else if (arg == "--data") {
      options.data_root = value();
    } else if (!arg.empty() && arg[0] != '-') {
      if (!options.data_root.empty())
        throw std::runtime_error("multiple data roots");
      options.data_root = arg;
    } else {
      throw std::runtime_error("unknown option: " + arg);
    }
  }
  return options;
}

void list_levels(const std::string& root) {
  std::cout << "Original levels:\n";
  for (const EditorLevelListItem& item : editor_original_level_list())
    std::cout << "  " << item.label << "\n";
  std::cout << "\nEnhanced/editor level files:\n";
  for (const EditorLevelListItem& item : editor_enhanced_level_list(root))
    std::cout << "  " << item.label << "\n";
  std::cout << "\nOriginal backgrounds (" << editor_original_background_list().size()
            << "):\n";
  for (const std::string& name : editor_original_background_list())
    std::cout << "  " << name << "\n";
  std::string ignored;
  std::vector<std::string> backgrounds = editor_enhanced_background_list(root, &ignored);
  std::cout << "\nEnhanced backgrounds (" << backgrounds.size() << "):\n";
  for (const std::string& name : backgrounds) std::cout << "  " << name << "\n";
  std::cout << "\nOriginal music:\n";
  for (const std::string& name : editor_original_music_list())
    std::cout << "  " << name << "\n";
  std::vector<std::string> music = editor_enhanced_music_list(root, &ignored);
  std::cout << "\nEnhanced music (" << music.size() << "):\n";
  for (const std::string& name : music) std::cout << "  " << name << "\n";
}
}  // namespace

int main(int argc, char** argv) {
  try {
    Options options = parse_options(argc, argv);
    if (options.help) {
      usage();
      return 0;
    }
    std::string root = find_data_root(options.data_root);
    if (options.list_levels) {
      list_levels(root);
      return 0;
    }

    EditorApp app(root);
    std::string error;
    if (!app.init_assets(error)) {
      std::cerr << "origamo_level_editor: " << error << "\n";
      return 1;
    }
    if (options.load_original_set) {
      if (!app.open_original(options.load_original, error)) {
        std::cerr << "origamo_level_editor: " << error << "\n";
        return 1;
      }
    } else if (!options.load_file.empty()) {
      if (!app.open_file(options.load_file, error)) {
        std::cerr << "origamo_level_editor: " << error << "\n";
        return 1;
      }
    }

    if (!options.save_path.empty()) {
      if (!app.save_to(options.save_path, error)) {
        std::cerr << "origamo_level_editor: " << error << "\n";
        return 1;
      }
      std::cout << "Saved " << options.save_path << " ("
                << app.level().cells.size() << " cells)\n";
    }

    if (!options.screenshot.empty()) {
      if (!app.render_to_png(options.screenshot, options.width, options.height, error)) {
        std::cerr << "origamo_level_editor: " << error << "\n";
        return 1;
      }
      std::cout << "Wrote " << options.screenshot << "\n";
    }

    if (!options.save_path.empty() || !options.screenshot.empty()) return 0;

    if (!app.init_video(error)) {
      std::cerr << "origamo_level_editor: " << error << "\n";
      return 1;
    }
    return app.run();
  } catch (const std::exception& e) {
    std::cerr << "origamo_level_editor: " << e.what() << "\n";
    return 1;
  }
}
