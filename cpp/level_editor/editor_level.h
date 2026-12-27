#pragma once
#include <string>
#include <utility>
#include <vector>

// A single target outline cell.  group/variant map to the original ITM
// field_02/field_00 pair (OUTLINES.CEP key "<group+1>-<variant+1>").  x/y are
// logical 640x400 pixels, the same coordinates RuntimeItem uses.
struct EditorCell {
  int group = 0;
  int variant = 0;
  int x = 0;
  int y = 0;
};

enum class BackgroundKind { None, Original, Enhanced };
struct EditorBackground {
  BackgroundKind kind = BackgroundKind::Original;
  std::string value = "buddha2";  // CEP setup basename or data-root-relative image path
  int rect_x = 14;
  int rect_y = 10;
  int rect_w = 448;
  int rect_h = 287;
};

enum class MusicKind { None, Original, Enhanced };
struct EditorMusic {
  MusicKind kind = MusicKind::Original;
  std::string value = "ORIGAM4.XMI";  // archive member or data-root-relative audio path
};

struct EditorLevel {
  std::string name = "Untitled";
  std::string source;     // original:<ordinal> or enhanced:<path> or file:<path>
  std::string file_path;  // last file this level was read from, if any
  EditorBackground background;
  EditorMusic music;
  int score = 300;
  int belt = 0;
  int speed = 0;
  int spacing = 80;
  int grid = 32;
  int grid_origin_x = 14;
  int grid_origin_y = 10;
  std::vector<EditorCell> cells;
  // Unknown name=value fields are preserved so a newer file survives a load/save.
  std::vector<std::pair<std::string, std::string>> extras;
};

struct EditorLevelListItem {
  std::string label;
  std::string path;     // file path for enhanced entries
  unsigned ordinal = 0; // original entries
  bool original = false;
};

std::string editor_join(const std::string& a, const std::string& b);
std::string editor_dirname(const std::string& path);
std::string editor_filename(const std::string& path);
std::string editor_stem(const std::string& path);
std::string editor_extension_lower(const std::string& path);
std::string editor_sanitize_filename(const std::string& name);
std::string editor_root_relative_path(const std::string& root, const std::string& value);
std::string editor_default_save_path(const std::string& root, const std::string& name);
bool editor_file_exists(const std::string& path);
bool editor_make_directories(const std::string& path);
std::vector<std::string> editor_list_files(const std::string& dir);
std::vector<std::string> editor_list_files_with_extensions(
    const std::string& dir, const std::vector<std::string>& extensions);

EditorLevel editor_make_default_level();
std::vector<EditorLevelListItem> editor_original_level_list();
std::vector<EditorLevelListItem> editor_enhanced_level_list(const std::string& root);
std::vector<std::string> editor_original_background_list();
std::vector<std::string> editor_original_music_list();
std::vector<std::string> editor_enhanced_background_list(
    const std::string& root, std::string* error = nullptr);
std::vector<std::string> editor_enhanced_music_list(
    const std::string& root, std::string* error = nullptr);

bool editor_load_original_level(const std::string& root, unsigned ordinal,
                                EditorLevel& out, std::string& error);
bool editor_load_level_file(const std::string& root, const std::string& path,
                            EditorLevel& out, std::string& error);
// Saves are restricted to the optional enhance/ tree. Original files and any
// other data-root content are read-only.
bool editor_is_under_enhance(const std::string& root, const std::string& path);
bool editor_save_level_file(const std::string& path, const EditorLevel& level,
                            std::string& error);
