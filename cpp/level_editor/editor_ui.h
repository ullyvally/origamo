#pragma once
#include "editor_assets.h"
#include "editor_level.h"

#include <SDL.h>
#include <cstdint>
#include <map>
#include <string>
#include <vector>

class EditorApp {
 public:
  explicit EditorApp(std::string root);
  ~EditorApp();

  bool init_assets(std::string& error);
  bool init_video(std::string& error);
  int run();

  bool open_original(unsigned ordinal, std::string& error);
  bool open_file(const std::string& path, std::string& error);
  void new_level();
  bool save_current(std::string& error);
  bool save_to(const std::string& path, std::string& error);
  bool render_to_png(const std::string& path, int width, int height,
                     std::string& error);

  const EditorLevel& level() const { return level_; }
  const std::string& save_path() const { return save_path_; }

 private:
  enum class Modal {
    None,
    OpenOriginal,
    OpenText,
    BackgroundOriginal,
    BackgroundEnhanced,
    MusicOriginal,
    MusicEnhanced,
    CreateLevel,
    SaveAs,
    Help
  };
  enum class Tool { Draw, Fill, Erase };

  struct ListHit {
    std::string id;
    SDL_Rect rect{0, 0, 0, 0};
    int item_count = 0;
    int row_height = 20;
    int visible = 1;
  };

  struct TextEditState {
    int cursor = 0;
    int scroll = 0;
  };

  static const int kToolbarHeight = 46;
  static const int kStatusHeight = 26;
  static const int kSidebarWidth = 350;

  std::string root_;
  EditorAssets assets_;
  EditorLevel level_;
  std::string save_path_;
  std::string status_;
  bool status_error_ = false;
  bool has_save_target_ = false;
  std::string last_scene_error_;

  std::vector<EditorLevelListItem> original_levels_;
  std::vector<EditorLevelListItem> enhanced_levels_;
  std::vector<std::string> original_backgrounds_;
  std::vector<std::string> enhanced_backgrounds_;
  std::vector<std::string> original_music_;
  std::vector<std::string> enhanced_music_;

  Modal modal_ = Modal::None;
  int modal_selected_ = -1;
  std::string modal_title_;
  std::vector<std::string> modal_strings_;
  std::vector<EditorLevelListItem> modal_levels_;
  std::string path_edit_;
  bool path_edit_active_ = false;
  bool name_edit_active_ = false;
  TextEditState path_edit_state_;
  TextEditState name_edit_state_;
  std::map<std::string, int> list_scroll_;
  std::vector<ListHit> list_hits_;
  std::vector<ListHit> last_list_hits_;

  Tool tool_ = Tool::Draw;
  int selected_group_ = 0;
  int selected_variant_ = 0;
  bool show_grid_ = true;
  bool show_groups_ = true;
  int create_fill_percent_ = 30;
  int create_groups_ = 3;
  uint32_t create_seed_ = 1;
  std::vector<std::vector<EditorCell>> undo_stack_;
  std::vector<std::vector<EditorCell>> redo_stack_;
  bool painting_ = false;
  int last_paint_x_ = -1000000;
  int last_paint_y_ = -1000000;

  RgbaImage scene_;
  bool scene_dirty_ = true;
  std::vector<uint8_t> canvas_pixels_;
  SDL_Rect canvas_dest_{0, 0, 0, 0};
  double canvas_scale_ = 1.0;

  SDL_Window* window_ = nullptr;
  SDL_Renderer* renderer_ = nullptr;
  SDL_Texture* texture_ = nullptr;
  int width_ = 1500;
  int height_ = 850;
  std::vector<uint8_t> ui_;
  bool running_ = true;

  int mouse_x_ = 0;
  int mouse_y_ = 0;
  bool mouse_down_ = false;
  bool mouse_pressed_ = false;
  bool right_pressed_ = false;
  bool ui_click_consumed_ = false;

  void install_layout(int width, int height);
  void resize(int width, int height);
  void handle_events();
  void reset_frame_input();
  void render_ui();
  void draw_toolbar();
  void draw_sidebar();
  void draw_canvas();
  void draw_status();
  void draw_modal();
  void draw_list_modal();
  void draw_save_modal();
  void draw_create_modal();
  void draw_help_modal();

  void open_modal(Modal modal);
  void choose_modal_item(int index);
  void ensure_scene();
  void set_status(const std::string& text, bool error = false);

  bool point_in(const SDL_Rect& rect) const;
  bool point_in(const SDL_Rect& rect, int x, int y) const;
  void fill_rect(const SDL_Rect& rect, uint8_t r, uint8_t g, uint8_t b,
                 uint8_t a = 255);
  void outline_rect(const SDL_Rect& rect, uint8_t r, uint8_t g, uint8_t b,
                    uint8_t a = 255);
  void draw_text(int x, int y, const std::string& text, uint8_t r, uint8_t g,
                 uint8_t b, int scale = 1);
  int text_width(const std::string& text, int scale = 1) const;
  std::string ellipsize(const std::string& text, int max_width, int scale = 1) const;
  bool button(const SDL_Rect& rect, const std::string& label,
              bool selected = false, bool enabled = true);
  bool text_field(const SDL_Rect& rect, std::string& value, bool& active,
                  size_t max_length, bool enabled, TextEditState& state);
  int draw_list(const std::string& id, const SDL_Rect& rect,
                const std::vector<std::string>& items, int selected);
  void image_indexed(const Image& image, const SDL_Rect& dest, int transparent_key);
  void image_rgba(const RgbaImage& image, const SDL_Rect& dest);

  void canvas_blend(int x, int y, uint8_t r, uint8_t g, uint8_t b, uint8_t a);
  void canvas_outline(int x, int y, int w, int h, uint8_t r, uint8_t g,
                      uint8_t b, uint8_t a);
  void canvas_blit_indexed(const Image& image, int x, int y, int transparent_key,
                           int alpha);
  void canvas_grid();
  void canvas_group_overlay();
  void canvas_hover();
  bool canvas_logical_position(int& x, int& y) const;
  void paint_at(int cell_x, int cell_y);
  bool fill_at(int x, int y);
  bool erase_at(int x, int y);
  void begin_edit();
  void undo();
  void redo();
  void clear_cells();
  void create_generated_level();
  void push_undo();
  void sync_save_path();
  void name_changed(const std::string& old_name);
};
