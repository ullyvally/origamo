#include "custom_level.h"
#include <algorithm>
#include <cctype>
#include <climits>
#include <cstring>
#include <fstream>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>

namespace {
std::string join(const std::string& a, const std::string& b) {
  return a + (a.empty() || a.back() == '/' || a.back() == '\\' ? "" : "/") + b;
}

std::string trim(const std::string& s) {
  size_t a = 0, b = s.size();
  while (a < b && std::isspace((unsigned char)s[a])) ++a;
  while (b > a && std::isspace((unsigned char)s[b - 1])) --b;
  return s.substr(a, b - a);
}

bool starts_with(const std::string& s, const char* prefix) {
  return s.compare(0, std::strlen(prefix), prefix) == 0;
}

bool starts_with_ci(const std::string& s, const char* prefix) {
  size_t n = std::strlen(prefix);
  if (s.size() < n) return false;
  for (size_t i = 0; i < n; ++i)
    if (std::tolower((unsigned char)s[i]) != std::tolower((unsigned char)prefix[i]))
      return false;
  return true;
}

std::string to_upper(std::string s) {
  std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return char(std::toupper(c)); });
  return s;
}

std::string to_lower(std::string s) {
  std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return char(std::tolower(c)); });
  return s;
}

std::string extension_lower(const std::string& path) {
  size_t slash = path.find_last_of("/\\");
  std::string name = slash == std::string::npos ? path : path.substr(slash + 1);
  size_t dot = name.find_last_of('.');
  return dot == std::string::npos ? std::string() : to_lower(name.substr(dot));
}

bool looks_like_image_path(const std::string& value) {
  std::string ext = extension_lower(value);
  return ext == ".jpg" || ext == ".jpeg" || ext == ".png" || ext == ".mp4" ||
         ext == ".bmp";
}

bool looks_like_audio_path(const std::string& value) {
  std::string ext = extension_lower(value);
  return ext == ".ogg" || ext == ".mp3" || ext == ".wav" || ext == ".flac" ||
         ext == ".opus" || ext == ".mid" || ext == ".midi" || ext == ".mod" ||
         ext == ".it" || ext == ".s3m" || ext == ".xm";
}

std::vector<long long> parse_numbers(const std::string& text) {
  std::string normalized = text;
  std::replace(normalized.begin(), normalized.end(), ',', ' ');
  std::istringstream ss(normalized);
  std::vector<long long> out;
  long long value = 0;
  while (ss >> value) out.push_back(value);
  return out;
}

int parse_int(const std::string& s) {
  std::istringstream ss(s);
  long long v = 0;
  ss >> v;
  if (ss.fail() || v < std::numeric_limits<int>::min() ||
      v > std::numeric_limits<int>::max())
    throw std::runtime_error("expected integer: " + s);
  return int(v);
}

int clamp_int(long long value, int low, int high) {
  if (value < low) return low;
  if (value > high) return high;
  return int(value);
}

void set_background(CustomLevelInfo& info, const std::string& raw) {
  std::string value = trim(raw);
  std::string lower = to_lower(value);
  info.enhanced_background = false;
  info.background_none = false;
  info.enhanced_background_path.clear();
  if (lower == "none") {
    info.background_none = true;
    info.graphics_setup = "buddha2";
    return;
  }
  if (starts_with_ci(value, "original:")) {
    std::string setup = trim(value.substr(9));
    if (setup.empty()) throw std::runtime_error("empty original background");
    info.graphics_setup = setup;
    return;
  }
  if (starts_with_ci(value, "enhanced:")) {
    std::string path = trim(value.substr(9));
    if (path.empty()) throw std::runtime_error("empty enhanced background");
    info.enhanced_background = true;
    info.enhanced_background_path = path;
    info.graphics_setup = "buddha2";
    return;
  }
  if (looks_like_image_path(value) || value.find('/') != std::string::npos ||
      value.find('\\') != std::string::npos) {
    info.enhanced_background = true;
    info.enhanced_background_path = value;
    info.graphics_setup = "buddha2";
    return;
  }
  info.graphics_setup = value;
}

void set_music(CustomLevelInfo& info, const std::string& raw) {
  std::string value = trim(raw);
  std::string lower = to_lower(value);
  info.enhanced_music = false;
  info.music_none = false;
  info.enhanced_music_path.clear();
  info.music_member.clear();
  if (lower == "none") {
    info.music_none = true;
    return;
  }
  if (starts_with_ci(value, "original:")) {
    std::string member = trim(value.substr(9));
    if (member.empty()) throw std::runtime_error("empty original music");
    info.music_member = member;
    return;
  }
  if (starts_with_ci(value, "enhanced:")) {
    std::string path = trim(value.substr(9));
    if (path.empty()) throw std::runtime_error("empty enhanced music");
    info.enhanced_music = true;
    info.enhanced_music_path = path;
    return;
  }
  if (extension_lower(value) == ".xmi") {
    info.music_member = value;
    return;
  }
  if (looks_like_audio_path(value)) {
    info.enhanced_music = true;
    info.enhanced_music_path = value;
    return;
  }
  info.music_member = value;
}

void add_cell(CustomLevelInfo& info, long long g, long long v, long long x,
              long long y, int line_no, const std::string& path) {
  if (g < 0 || g > 5)
    throw std::runtime_error("group out of range at line " + std::to_string(line_no) +
                             " in " + path);
  if (v < 0 || v > 4)
    throw std::runtime_error("variant out of range at line " +
                             std::to_string(line_no) + " in " + path);
  if (x < std::numeric_limits<int16_t>::min() ||
      x > std::numeric_limits<int16_t>::max() ||
      y < std::numeric_limits<int16_t>::min() ||
      y > std::numeric_limits<int16_t>::max())
    throw std::runtime_error("cell coordinate out of range at line " +
                             std::to_string(line_no) + " in " + path);
  RuntimeItem r;
  r.field_00 = uint16_t(v);
  r.field_02 = uint16_t(g);
  r.x = int16_t(x);
  r.y = int16_t(y);
  r.field_08 = 0;
  r.field_0a = 1;
  info.items.push_back(r);
}

#ifdef _WIN32
#include <windows.h>
std::vector<std::string> list_txt_files(const std::string& dir) {
  std::vector<std::string> out;
  WIN32_FIND_DATAA data;
  HANDLE h = FindFirstFileA((dir + "\\*").c_str(), &data);
  if (h == INVALID_HANDLE_VALUE) return out;
  do {
    std::string name = data.cFileName;
    if (name == "." || name == "..") continue;
    if ((data.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0) continue;
    if (name.size() > 4 && to_upper(name.substr(name.size() - 4)) == ".TXT") out.push_back(name);
  } while (FindNextFileA(h, &data));
  FindClose(h);
  std::sort(out.begin(), out.end());
  return out;
}
#else
#include <dirent.h>
#include <sys/stat.h>
static bool is_dir(const std::string& path) {
  struct stat st;
  return stat(path.c_str(), &st) == 0 && S_ISDIR(st.st_mode);
}
std::vector<std::string> list_txt_files(const std::string& dir) {
  std::vector<std::string> out;
  DIR* d = opendir(dir.c_str());
  if (!d) return out;
  while (dirent* e = readdir(d)) {
    std::string name = e->d_name;
    if (name == "." || name == "..") continue;
    if (is_dir(join(dir, name))) continue;
    if (name.size() > 4 && to_upper(name.substr(name.size() - 4)) == ".TXT") out.push_back(name);
  }
  closedir(d);
  std::sort(out.begin(), out.end());
  return out;
}
#endif

CustomLevelInfo parse_level_file(const std::string& path, unsigned ordinal) {
  CustomLevelInfo info;
  info.ordinal = ordinal;
  info.file_path = path;
  std::ifstream f(path);
  if (!f) throw std::runtime_error("cannot open " + path);
  std::string line;
  int line_no = 0;
  bool saw_background = false;
  bool saw_music = false;
  while (std::getline(f, line)) {
    ++line_no;
    if (!line.empty() && line.back() == '\r') line.pop_back();
    line = trim(line);
    if (line.empty() || line.front() == '#') continue;

    // Legacy generator syntax ("cell <group> <variant> <hx> <hy>") and the
    // editor syntax ("cell=<group>,<variant>,<x>,<y>").  Legacy coordinates
    // are half-pixels; editor coordinates are already logical pixels.
    if (starts_with(line, "cell")) {
      bool equals_form = line.size() > 4 && line[4] == '=';
      bool space_form = line.size() > 4 && std::isspace((unsigned char)line[4]);
      if (equals_form || space_form) {
        std::string value = trim(line.substr(5));
        std::vector<long long> numbers = parse_numbers(value);
        if (numbers.size() < 4)
          throw std::runtime_error("bad cell at line " + std::to_string(line_no) +
                                   " in " + path);
        long long x = numbers[2];
        long long y = numbers[3];
        if (!equals_form) {
          if (x < std::numeric_limits<int16_t>::min() / 2 ||
              x > std::numeric_limits<int16_t>::max() / 2 ||
              y < std::numeric_limits<int16_t>::min() / 2 ||
              y > std::numeric_limits<int16_t>::max() / 2)
            throw std::runtime_error("legacy cell coordinate out of range at line " +
                                     std::to_string(line_no) + " in " + path);
          x *= 2;
          y *= 2;
        }
        add_cell(info, numbers[0], numbers[1], x, y, line_no, path);
        continue;
      }
    }

    size_t equals = line.find('=');
    if (equals == std::string::npos)
      throw std::runtime_error("unknown directive at line " +
                               std::to_string(line_no) + " in " + path);
    std::string key = to_lower(trim(line.substr(0, equals)));
    std::string value = trim(line.substr(equals + 1));

    if (key == "name") {
      info.title = value;
    } else if (key == "background") {
      set_background(info, value);
      saw_background = true;
    } else if (key == "music") {
      set_music(info, value);
      saw_music = true;
    } else if (key == "score") {
      info.score = parse_int(value);
    } else if (key == "belt") {
      info.belt = parse_int(value);
    } else if (key == "speed") {
      info.speed = parse_int(value);
    } else if (key == "spacing") {
      info.spacing = parse_int(value);
    } else if (key == "background_rect") {
      std::vector<long long> numbers = parse_numbers(value);
      if (numbers.size() < 4)
        throw std::runtime_error("bad background_rect at line " +
                                 std::to_string(line_no) + " in " + path);
      info.has_background_rect = true;
      info.background_rect_x = clamp_int(numbers[0], -32768, 32767);
      info.background_rect_y = clamp_int(numbers[1], -32768, 32767);
      info.background_rect_w = clamp_int(numbers[2], 1, 4096);
      info.background_rect_h = clamp_int(numbers[3], 1, 4096);
    } else if (key == "grid") {
      info.grid = clamp_int(parse_int(value), 8, 128);
    } else if (key == "grid_origin") {
      std::vector<long long> numbers = parse_numbers(value);
      if (numbers.size() >= 2) {
        info.grid_origin_x = clamp_int(numbers[0], -32768, 32767);
        info.grid_origin_y = clamp_int(numbers[1], -32768, 32767);
      }
    } else if (key == "format" || key == "version" || key == "source") {
      // Editor metadata; not needed by the runtime.
    } else {
      // Ignore future/unknown name=value fields so editor files stay loadable.
    }
  }
  if (info.title.empty()) throw std::runtime_error("missing name= in " + path);
  if (!saw_background) {
    info.graphics_setup = "buddha2";
    info.enhanced_background = false;
    info.background_none = false;
    info.enhanced_background_path.clear();
  }
  if (!saw_music) {
    info.music_member.clear();
    info.enhanced_music = false;
    info.music_none = true;
    info.enhanced_music_path.clear();
  }
  if (info.graphics_setup.empty()) info.graphics_setup = "buddha2";
  return info;
}
}

std::vector<CustomLevelInfo> load_custom_levels(const std::string& root) {
  std::vector<CustomLevelInfo> out;
  std::string dir = join(root, "enhance/levels");
  std::vector<std::string> files = list_txt_files(dir);
  const unsigned base = 113; // first ordinal after the shipped playable set
  for (size_t i = 0; i < files.size(); ++i) {
    try {
      CustomLevelInfo info = parse_level_file(join(dir, files[i]), unsigned(base + i));
      out.push_back(std::move(info));
    } catch (const std::exception& e) {
      std::cerr << "custom level skipped: " << e.what() << "\n";
    }
  }
  return out;
}

namespace {
struct CustomLevelCache {
  std::string root;
  std::vector<CustomLevelInfo> levels;
};
CustomLevelCache& custom_level_cache() {
  static CustomLevelCache cache;
  return cache;
}
void refresh_cache(const std::string& root) {
  CustomLevelCache& cache = custom_level_cache();
  if (cache.root != root) {
    cache.root = root;
    cache.levels = load_custom_levels(root);
  }
}
}  // namespace

const std::vector<CustomLevelInfo>& cached_custom_levels(const std::string& root) {
  refresh_cache(root);
  return custom_level_cache().levels;
}

unsigned append_generated_custom_level(const std::string& root,
                                       const GeneratedLevel& generated) {
  refresh_cache(root);
  CustomLevelCache& cache = custom_level_cache();
  CustomLevelInfo info;
  info.ordinal = unsigned(113 + cache.levels.size());
  info.title = generated.name;
  info.file_path = "<generated:" + std::to_string(generated.seed) + ">";
  info.graphics_setup = generated.background.empty() ? "buddha2" : generated.background;
  info.music_member = generated.music;
  info.score = generated.score;
  info.belt = generated.belt;
  info.speed = generated.speed;
  info.spacing = generated.spacing;
  info.grid = 32;
  info.grid_origin_x = 14;
  info.grid_origin_y = 10;
  info.items.reserve(generated.cells.size());
  for (const GeneratedLevelCell& cell : generated.cells) {
    RuntimeItem item;
    item.field_00 = cell.variant;
    item.field_02 = cell.group;
    item.x = cell.x;
    item.y = cell.y;
    item.field_08 = 0;
    item.field_0a = 1;
    info.items.push_back(item);
  }
  unsigned ordinal = info.ordinal;
  cache.levels.push_back(std::move(info));
  return ordinal;
}

const CustomLevelInfo* find_custom_level(const std::vector<CustomLevelInfo>& levels, unsigned ordinal) {
  for (const auto& l : levels) if (l.ordinal == ordinal) return &l;
  return nullptr;
}
