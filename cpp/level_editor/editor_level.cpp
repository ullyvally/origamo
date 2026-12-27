#include "editor_level.h"
#include "level_definition.h"
#include "original_exe_data.h"
#include "puzzle_background.h"
#include "resources.h"

#include <algorithm>
#include <cctype>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <set>
#include <sstream>
#include <stdexcept>

#ifdef _WIN32
#include <direct.h>
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <dirent.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>
#endif

namespace {
std::string to_lower(std::string s) {
  std::transform(s.begin(), s.end(), s.begin(),
                 [](unsigned char c) { return char(std::tolower(c)); });
  return s;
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

bool parse_int(const std::string& text, int& out) {
  std::istringstream ss(trim(text));
  long long value = 0;
  ss >> value;
  if (ss.fail()) return false;
  out = int(value);
  return true;
}

std::vector<int> parse_numbers(const std::string& text) {
  std::string normalized = text;
  std::replace(normalized.begin(), normalized.end(), ',', ' ');
  std::vector<int> out;
  std::istringstream ss(normalized);
  long long value = 0;
  while (ss >> value) out.push_back(int(value));
  return out;
}

std::string background_text(const EditorBackground& background) {
  switch (background.kind) {
    case BackgroundKind::None: return "none";
    case BackgroundKind::Enhanced: return "enhanced:" + background.value;
    case BackgroundKind::Original: default: return "original:" + background.value;
  }
}

std::string music_text(const EditorMusic& music) {
  switch (music.kind) {
    case MusicKind::None: return "none";
    case MusicKind::Enhanced: return "enhanced:" + music.value;
    case MusicKind::Original: default: return "original:" + music.value;
  }
}

bool looks_like_audio_path(const std::string& value) {
  std::string ext = editor_extension_lower(value);
  return ext == ".ogg" || ext == ".mp3" || ext == ".wav" || ext == ".flac" ||
         ext == ".opus" || ext == ".mid" || ext == ".midi" || ext == ".mod" ||
         ext == ".it" || ext == ".s3m" || ext == ".xm";
}

bool looks_like_image_path(const std::string& value) {
  std::string ext = editor_extension_lower(value);
  return ext == ".jpg" || ext == ".jpeg" || ext == ".png" ||
         ext == ".mp4" || ext == ".bmp";
}

bool replace_file(const std::string& temporary, const std::string& path,
                  std::string& error) {
#ifdef _WIN32
  if (!MoveFileExA(temporary.c_str(), path.c_str(),
                   MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
    DWORD code = GetLastError();
    std::remove(temporary.c_str());
    std::ostringstream message;
    message << "cannot replace " << path << " (Windows error " << code << ")";
    error = message.str();
    return false;
  }
#else
  if (std::rename(temporary.c_str(), path.c_str()) != 0) {
    std::remove(temporary.c_str());
    error = "cannot replace " + path + ": " + std::strerror(errno);
    return false;
  }
#endif
  return true;
}

bool make_one_directory(const std::string& path) {
  if (path.empty() || (path.size() == 2 && path[1] == ':')) return true;
#ifdef _WIN32
  int result = _mkdir(path.c_str());
#else
  int result = mkdir(path.c_str(), 0777);
#endif
  if (result != 0 && errno != EEXIST) return false;
  return true;
}

void compute_background_rect(const std::string& root, EditorBackground& background) {
  if (background.kind != BackgroundKind::Original || background.value.empty()) return;
  try {
    LevelDefinition definition;
    definition.graphics_setup = background.value;
    PuzzleBackground picture = load_puzzle_background(root, definition);
    background.rect_x = picture.origin_x;
    background.rect_y = picture.origin_y;
    background.rect_w = picture.width;
    background.rect_h = picture.height;
  } catch (const std::exception&) {
    // Keep the standard rectangle; the UI reports the preview failure later.
  }
}
}  // namespace

std::string editor_join(const std::string& a, const std::string& b) {
  if (a.empty()) return b;
  if (b.empty()) return a;
  return a + (a.back() == '/' || a.back() == '\\' ? "" : "/") + b;
}

std::string editor_dirname(const std::string& path) {
  size_t slash = path.find_last_of("/\\");
  return slash == std::string::npos ? std::string() : path.substr(0, slash);
}

std::string editor_filename(const std::string& path) {
  size_t slash = path.find_last_of("/\\");
  return slash == std::string::npos ? path : path.substr(slash + 1);
}

std::string editor_stem(const std::string& path) {
  std::string name = editor_filename(path);
  size_t dot = name.find_last_of('.');
  return dot == std::string::npos ? name : name.substr(0, dot);
}

std::string editor_extension_lower(const std::string& path) {
  std::string name = editor_filename(path);
  size_t dot = name.find_last_of('.');
  return dot == std::string::npos ? std::string() : to_lower(name.substr(dot));
}

std::string editor_sanitize_filename(const std::string& name) {
  std::string out;
  bool dash = false;
  for (unsigned char c : name) {
    if (std::isalnum(c)) {
      out.push_back(char(std::tolower(c)));
      dash = false;
    } else if (!out.empty() && !dash) {
      out.push_back('-');
      dash = true;
    }
  }
  while (!out.empty() && out.back() == '-') out.pop_back();
  return out.empty() ? std::string("level") : out;
}

std::string editor_root_relative_path(const std::string& root, const std::string& value) {
  if (value.empty()) return value;
  if (value[0] == '/' || value[0] == '\\') return value;
  if (value.size() > 2 && value[1] == ':') return value;
  return editor_join(root, value);
}

std::string editor_default_save_path(const std::string& root, const std::string& name) {
  // enhance/levels is the only directory the game scans for custom levels.
  return editor_join(root, "enhance/levels/" + editor_sanitize_filename(name) + ".txt");
}

bool editor_file_exists(const std::string& path) {
  std::ifstream file(path, std::ios::binary);
  return bool(file);
}

bool editor_make_directories(const std::string& path) {
  if (path.empty()) return true;
  std::string normalized = path;
  std::replace(normalized.begin(), normalized.end(), '\\', '/');
  for (size_t i = 0; i <= normalized.size(); ++i) {
    if (i == normalized.size() || normalized[i] == '/') {
      if (i && !(i == 2 && normalized[1] == ':')) {
        if (!make_one_directory(normalized.substr(0, i))) return false;
      }
    }
  }
  return true;
}

namespace {
void editor_list_directory(const std::string& dir, std::vector<std::string>& files,
                           std::vector<std::string>& directories) {
#ifdef _WIN32
  WIN32_FIND_DATAA data;
  HANDLE handle = FindFirstFileA(editor_join(dir, "*").c_str(), &data);
  if (handle == INVALID_HANDLE_VALUE) return;
  do {
    std::string name = data.cFileName;
    if (name == "." || name == "..") continue;
    if ((data.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0)
      directories.push_back(name);
    else
      files.push_back(name);
  } while (FindNextFileA(handle, &data));
  FindClose(handle);
#else
  DIR* directory = opendir(dir.c_str());
  if (!directory) return;
  while (dirent* entry = readdir(directory)) {
    std::string name = entry->d_name;
    if (name == "." || name == "..") continue;
    struct stat st;
    if (stat(editor_join(dir, name).c_str(), &st) != 0) continue;
    if (S_ISDIR(st.st_mode))
      directories.push_back(name);
    else if (S_ISREG(st.st_mode))
      files.push_back(name);
  }
  closedir(directory);
#endif
  std::sort(files.begin(), files.end());
  std::sort(directories.begin(), directories.end());
}

std::vector<std::string> editor_list_files_recursive_impl(
    const std::string& dir, const std::vector<std::string>& extensions,
    unsigned depth) {
  std::vector<std::string> out;
  if (depth > 16) return out;
  std::vector<std::string> files, directories;
  editor_list_directory(dir, files, directories);
  for (const std::string& name : files) {
    std::string ext = editor_extension_lower(name);
    if (std::find(extensions.begin(), extensions.end(), ext) != extensions.end())
      out.push_back(name);
  }
  for (const std::string& name : directories) {
    for (const std::string& nested : editor_list_files_recursive_impl(
             editor_join(dir, name), extensions, depth + 1))
      out.push_back(name + "/" + nested);
  }
  std::sort(out.begin(), out.end());
  return out;
}
}  // namespace

std::vector<std::string> editor_list_files(const std::string& dir) {
  std::vector<std::string> files, directories;
  editor_list_directory(dir, files, directories);
  return files;
}

std::vector<std::string> editor_list_files_with_extensions(
    const std::string& dir, const std::vector<std::string>& extensions) {
  std::vector<std::string> out;
  for (const std::string& name : editor_list_files(dir)) {
    std::string ext = editor_extension_lower(name);
    if (std::find(extensions.begin(), extensions.end(), ext) != extensions.end())
      out.push_back(name);
  }
  return out;
}

EditorLevel editor_make_default_level() {
  EditorLevel level;
  level.name = "Untitled";
  level.background.kind = BackgroundKind::Original;
  level.background.value = "buddha2";
  level.background.rect_x = 14;
  level.background.rect_y = 10;
  level.background.rect_w = 448;
  level.background.rect_h = 287;
  level.music.kind = MusicKind::Original;
  level.music.value = "ORIGAM4.XMI";
  level.score = 300;
  level.belt = 0;
  level.speed = 0;
  level.spacing = 80;
  level.grid = 32;
  level.grid_origin_x = 14;
  level.grid_origin_y = 10;
  return level;
}

std::vector<EditorLevelListItem> editor_original_level_list() {
  std::vector<EditorLevelListItem> out;
  for (size_t i = 0; i < original_level_data_count() && i < 113; ++i) {
    const OriginalLevelData& data = original_level_data(unsigned(i));
    if (!data.itm_base || !*data.itm_base) continue;
    std::ostringstream label;
    label.width(3);
    label.fill('0');
    label << i << "  " << data.title;
    EditorLevelListItem item;
    item.label = label.str();
    item.ordinal = unsigned(i);
    item.original = true;
    out.push_back(item);
  }
  return out;
}

std::vector<EditorLevelListItem> editor_enhanced_level_list(const std::string& root) {
  std::vector<EditorLevelListItem> out;
  std::string dir = editor_join(root, "enhance/levels");
  for (const std::string& name : editor_list_files_with_extensions(dir, {".txt"})) {
    EditorLevelListItem item;
    item.label = "enhance/levels/" + name;
    item.path = editor_join(dir, name);
    out.push_back(item);
  }
  std::sort(out.begin(), out.end(),
            [](const EditorLevelListItem& a, const EditorLevelListItem& b) {
              return a.label < b.label;
            });
  return out;
}

std::vector<std::string> editor_original_background_list() {
  std::set<std::string> names;
  for (size_t i = 0; i < original_level_data_count(); ++i) {
    const OriginalLevelData& data = original_level_data(unsigned(i));
    if (data.graphics_setup && *data.graphics_setup) names.insert(data.graphics_setup);
  }
  return std::vector<std::string>(names.begin(), names.end());
}

std::vector<std::string> editor_original_music_list() {
  std::set<std::string> names;
  for (size_t i = 0; i < original_level_data_count(); ++i) {
    const OriginalLevelData& data = original_level_data(unsigned(i));
    if (data.music_member && *data.music_member) names.insert(data.music_member);
  }
  return std::vector<std::string>(names.begin(), names.end());
}

std::vector<std::string> editor_enhanced_background_list(
    const std::string& root, std::string* error) {
  std::vector<std::string> out;
  std::string dir = editor_join(root, "enhance/backgrounds");
  std::vector<std::string> files =
      editor_list_files_with_extensions(dir, {".jpg", ".jpeg", ".png", ".mp4", ".bmp"});
  if (files.empty() && error) {
    *error = "no enhanced backgrounds in " + dir;
  }
  for (const std::string& name : files)
    out.push_back("enhance/backgrounds/" + name);
  return out;
}

std::vector<std::string> editor_enhanced_music_list(
    const std::string& root, std::string* error) {
  std::set<std::string> found;
  const char* directories[] = {"enhance/music", "enhance/audio",
                               "enhance/sound", "enhance/sounds"};
  for (const char* directory : directories) {
    // The enhance/music tree is intentionally recursive: bundled MIDI packs
    // keep their files in nested artist/genre directories.
    for (const std::string& name : editor_list_files_recursive_impl(
             editor_join(root, directory),
             {".ogg", ".mp3", ".wav", ".flac", ".opus", ".mid", ".midi",
              ".mod", ".it", ".s3m", ".xm", ".xmi"}, 0)) {
      found.insert(std::string(directory) + "/" + name);
    }
  }
  if (found.empty() && error) *error = "no enhanced music files found";
  return std::vector<std::string>(found.begin(), found.end());
}

bool editor_load_original_level(const std::string& root, unsigned ordinal,
                                EditorLevel& out, std::string& error) {
  if (ordinal >= 113) {
    error = "original level ordinal out of range (0..112): " + std::to_string(ordinal);
    return false;
  }
  try {
    LevelDefinition definition = resolve_level_definition(root, ordinal);
    std::vector<std::array<uint16_t, 6>> rows =
        load_itm(Archive(editor_join(root, "GL00_ITM.000")), definition.itm_member);
    EditorLevel level;
    level.name = definition.title;
    level.source = "original:" + std::to_string(ordinal);
    level.background.kind = BackgroundKind::Original;
    level.background.value = definition.graphics_setup;
    level.music.kind = MusicKind::Original;
    level.music.value = definition.music_member;
    level.score = definition.score;
    level.belt = definition.belt;
    level.speed = definition.speed;
    level.spacing = definition.spacing;
    level.grid = 32;
    level.grid_origin_x = 14;
    level.grid_origin_y = 10;
    for (const auto& row : rows) {
      if (row[5] == 0xffff) continue;
      EditorCell cell;
      cell.variant = int(row[0]);
      cell.group = int(row[1]);
      cell.x = int16_t(row[2] << 1);
      cell.y = int16_t(row[3] << 1);
      level.cells.push_back(cell);
    }
    compute_background_rect(root, level.background);
    out = level;
    return true;
  } catch (const std::exception& e) {
    error = std::string("cannot load original level ") + std::to_string(ordinal) +
            ": " + e.what();
    return false;
  }
}

bool editor_load_level_file(const std::string& root, const std::string& path,
                            EditorLevel& out, std::string& error) {
  std::ifstream file(path, std::ios::binary);
  if (!file) {
    error = "cannot open " + path;
    return false;
  }

  EditorLevel level = editor_make_default_level();
  level.background.kind = BackgroundKind::None;
  level.background.value.clear();
  level.music.kind = MusicKind::None;
  level.music.value.clear();
  level.cells.clear();
  level.file_path = path;

  bool have_name = false, have_background = false, have_music = false;
  bool have_rect = false, have_grid_origin = false;
  std::string line;
  int line_number = 0;
  while (std::getline(file, line)) {
    ++line_number;
    if (line_number == 1 && line.size() >= 3 &&
        (unsigned char)line[0] == 0xef && (unsigned char)line[1] == 0xbb &&
        (unsigned char)line[2] == 0xbf) {
      line = line.substr(3);
    }
    if (!line.empty() && line.back() == '\r') line.pop_back();
    line = trim(line);
    if (line.empty() || line[0] == '#') continue;

    // Legacy editor/generator syntax: "cell <group> <variant> <hx> <hy>".
    if (line.compare(0, 4, "cell") == 0 && line.size() > 4 &&
        std::isspace((unsigned char)line[4])) {
      std::istringstream tokens(line.substr(5));
      int group = 0, variant = 0, hx = 0, hy = 0;
      if (!(tokens >> group >> variant >> hx >> hy)) {
        error = "bad cell line " + std::to_string(line_number) + " in " + path;
        return false;
      }
      if (group < 0 || group > 5 || variant < 0 || variant > 4) {
        error = "cell group/variant out of range at line " +
                std::to_string(line_number) + " in " + path;
        return false;
      }
      EditorCell cell;
      cell.group = group;
      cell.variant = variant;
      cell.x = hx * 2;
      cell.y = hy * 2;
      level.cells.push_back(cell);
      continue;
    }

    size_t equals = line.find('=');
    if (equals == std::string::npos) {
      // Unknown legacy/comment line: ignore rather than rejecting the file.
      continue;
    }
    std::string key = to_lower(trim(line.substr(0, equals)));
    std::string value = trim(line.substr(equals + 1));

    if (key == "name") {
      level.name = value;
      have_name = true;
    } else if (key == "source") {
      level.source = value;
    } else if (key == "format" || key == "version") {
      // Recognized metadata; nothing to do.
    } else if (key == "background") {
      std::string lower = to_lower(value);
      have_background = true;
      if (lower == "none") {
        level.background.kind = BackgroundKind::None;
        level.background.value.clear();
      } else if (starts_with(lower, "original:")) {
        level.background.kind = BackgroundKind::Original;
        level.background.value = trim(value.substr(9));
      } else if (starts_with(lower, "enhanced:")) {
        level.background.kind = BackgroundKind::Enhanced;
        level.background.value = trim(value.substr(9));
      } else if (looks_like_image_path(value) || value.find('/') != std::string::npos ||
                 value.find('\\') != std::string::npos) {
        level.background.kind = BackgroundKind::Enhanced;
        level.background.value = value;
      } else {
        level.background.kind = BackgroundKind::Original;
        level.background.value = value;
      }
    } else if (key == "music") {
      std::string lower = to_lower(value);
      have_music = true;
      if (lower == "none") {
        level.music.kind = MusicKind::None;
        level.music.value.clear();
      } else if (starts_with(lower, "original:")) {
        level.music.kind = MusicKind::Original;
        level.music.value = trim(value.substr(9));
      } else if (starts_with(lower, "enhanced:")) {
        level.music.kind = MusicKind::Enhanced;
        level.music.value = trim(value.substr(9));
      } else if (editor_extension_lower(value) == ".xmi") {
        level.music.kind = MusicKind::Original;
        level.music.value = value;
      } else if (looks_like_audio_path(value)) {
        level.music.kind = MusicKind::Enhanced;
        level.music.value = value;
      } else {
        level.music.kind = MusicKind::Original;
        level.music.value = value;
      }
    } else if (key == "score") {
      if (!parse_int(value, level.score)) {
        error = "bad score at line " + std::to_string(line_number) + " in " + path;
        return false;
      }
    } else if (key == "belt") {
      if (!parse_int(value, level.belt)) {
        error = "bad belt at line " + std::to_string(line_number) + " in " + path;
        return false;
      }
    } else if (key == "speed") {
      if (!parse_int(value, level.speed)) {
        error = "bad speed at line " + std::to_string(line_number) + " in " + path;
        return false;
      }
      level.speed = std::max(0, std::min(2, level.speed));
    } else if (key == "spacing") {
      if (!parse_int(value, level.spacing)) {
        error = "bad spacing at line " + std::to_string(line_number) + " in " + path;
        return false;
      }
      // This is the base TUNE value; runtime clamps the effective spacing.
      level.spacing = std::max(0, std::min(255, level.spacing));
    } else if (key == "grid") {
      if (!parse_int(value, level.grid)) {
        error = "bad grid at line " + std::to_string(line_number) + " in " + path;
        return false;
      }
      if (level.grid < 8) level.grid = 8;
      if (level.grid > 128) level.grid = 128;
    } else if (key == "grid_origin") {
      std::vector<int> numbers = parse_numbers(value);
      if (numbers.size() >= 2) {
        level.grid_origin_x = numbers[0];
        level.grid_origin_y = numbers[1];
        have_grid_origin = true;
      }
    } else if (key == "background_rect") {
      std::vector<int> numbers = parse_numbers(value);
      if (numbers.size() >= 4) {
        level.background.rect_x = numbers[0];
        level.background.rect_y = numbers[1];
        level.background.rect_w = std::max(1, numbers[2]);
        level.background.rect_h = std::max(1, numbers[3]);
        have_rect = true;
      }
    } else if (key == "cell") {
      std::vector<int> numbers = parse_numbers(value);
      if (numbers.size() < 4) {
        error = "bad cell at line " + std::to_string(line_number) + " in " + path;
        return false;
      }
      if (numbers[0] < 0 || numbers[0] > 5 || numbers[1] < 0 || numbers[1] > 4) {
        error = "cell group/variant out of range at line " +
                std::to_string(line_number) + " in " + path;
        return false;
      }
      EditorCell cell;
      cell.group = numbers[0];
      cell.variant = numbers[1];
      cell.x = numbers[2];
      cell.y = numbers[3];
      level.cells.push_back(cell);
    } else {
      level.extras.push_back(std::make_pair(key, value));
    }
  }

  if (!have_name) level.name = editor_stem(path);
  if (!have_grid_origin) {
    level.grid_origin_x = 14;
    level.grid_origin_y = 10;
  }
  if (!have_background) {
    level.background.kind = BackgroundKind::Original;
    level.background.value = "buddha2";
  }
  if (!have_music) {
    level.music.kind = MusicKind::Original;
    level.music.value = "ORIGAM4.XMI";
  }
  if (!have_rect) compute_background_rect(root, level.background);
  if (level.source.empty()) {
    std::string normalized = path;
    std::replace(normalized.begin(), normalized.end(), '\\', '/');
    size_t at = normalized.find("enhance/levels/");
    if (at != std::string::npos)
      level.source = "enhanced:" + normalized.substr(at);
    else
      level.source = "file:" + editor_filename(path);
  }
  out = level;
  return true;
}

namespace {
std::string current_directory() {
  char buffer[4096] = {};
#ifdef _WIN32
  if (_getcwd(buffer, sizeof(buffer))) return std::string(buffer);
#else
  if (getcwd(buffer, sizeof(buffer))) return std::string(buffer);
#endif
  return std::string(".");
}

std::string normalized_absolute_path(const std::string& path) {
  std::string value = path;
  std::replace(value.begin(), value.end(), '\\', '/');
  const bool rooted = !value.empty() && value[0] == '/';
  const bool drive = value.size() >= 2 && value[1] == ':';
  if (!rooted && !drive) value = editor_join(current_directory(), value);

  std::string prefix;
  size_t at = 0;
  if (value.size() >= 2 && value[1] == ':') {
    prefix = value.substr(0, 2);
    at = 2;
  }
  std::vector<std::string> parts;
  while (at <= value.size()) {
    size_t slash = value.find('/', at);
    std::string part =
        value.substr(at, slash == std::string::npos ? std::string::npos : slash - at);
    if (part == "..") {
      if (!parts.empty()) parts.pop_back();
    } else if (!part.empty() && part != ".") {
      parts.push_back(part);
    }
    if (slash == std::string::npos) break;
    at = slash + 1;
  }

  std::string out = prefix;
  if (out.empty() && (rooted || value[0] == '/')) out = "/";
  for (const std::string& part : parts) {
    if (!out.empty() && out.back() != '/') out.push_back('/');
    out += part;
  }
  return out.empty() ? std::string(".") : out;
}

bool path_inside(const std::string& path, const std::string& directory) {
#ifdef _WIN32
  const std::string candidate = to_lower(path);
  const std::string parent = to_lower(directory);
#else
  const std::string& candidate = path;
  const std::string& parent = directory;
#endif
  if (candidate == parent) return true;
  return candidate.size() > parent.size() &&
         candidate.compare(0, parent.size(), parent) == 0 &&
         candidate[parent.size()] == '/';
}
}  // namespace

bool editor_is_under_enhance(const std::string& root, const std::string& path) {
  return path_inside(normalized_absolute_path(path),
                     normalized_absolute_path(editor_join(root, "enhance")));
}

bool editor_save_level_file(const std::string& path, const EditorLevel& level,
                            std::string& error) {
  if (level.name.empty()) {
    error = "level name is empty";
    return false;
  }
  std::string directory = editor_dirname(path);
  if (!directory.empty() && !editor_make_directories(directory)) {
    error = "cannot create directory " + directory;
    return false;
  }

  std::ostringstream text;
  text << "# Origamo level editor file\n";
  text << "format=origamo-level\n";
  text << "version=1\n";
  text << "name=" << level.name << "\n";
  if (!level.source.empty()) text << "source=" << level.source << "\n";
  text << "background=" << background_text(level.background) << "\n";
  text << "background_rect=" << level.background.rect_x << ","
       << level.background.rect_y << "," << level.background.rect_w << ","
       << level.background.rect_h << "\n";
  text << "music=" << music_text(level.music) << "\n";
  text << "score=" << level.score << "\n";
  text << "belt=" << level.belt << "\n";
  text << "speed=" << level.speed << "\n";
  text << "spacing=" << level.spacing << "\n";
  text << "grid=" << level.grid << "\n";
  text << "grid_origin=" << level.grid_origin_x << "," << level.grid_origin_y << "\n";
  for (const auto& extra : level.extras) text << extra.first << "=" << extra.second << "\n";
  text << "# cells: group,variant,x,y (logical 640x400 pixels)\n";
  for (const EditorCell& cell : level.cells) {
    text << "cell=" << cell.group << "," << cell.variant << "," << cell.x << ","
         << cell.y << "\n";
  }

  std::string temporary = path + ".tmp";
  {
    std::ofstream file(temporary, std::ios::binary | std::ios::trunc);
    if (!file) {
      error = "cannot write " + temporary;
      return false;
    }
    std::string content = text.str();
    file.write(content.data(), std::streamsize(content.size()));
    if (!file) {
      file.close();
      std::remove(temporary.c_str());
      error = "cannot write " + temporary;
      return false;
    }
    file.close();
    if (!file) {
      std::remove(temporary.c_str());
      error = "cannot close " + temporary;
      return false;
    }
  }
  if (!replace_file(temporary, path, error)) return false;
  return true;
}
