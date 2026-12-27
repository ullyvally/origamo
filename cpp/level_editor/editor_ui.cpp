#include "editor_ui.h"
#include "level_generator.h"
#include "png_writer.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <random>
#include <sstream>
#include <stdexcept>

namespace {
constexpr uint8_t kPanelR = 38, kPanelG = 41, kPanelB = 47;
constexpr uint8_t kPanelLightR = 52, kPanelLightG = 56, kPanelLightB = 66;
constexpr uint8_t kBorderR = 72, kBorderG = 78, kBorderB = 90;
constexpr uint8_t kTextR = 215, kTextG = 220, kTextB = 228;
constexpr uint8_t kDimR = 145, kDimG = 151, kDimB = 162;
constexpr uint8_t kAccentR = 228, kAccentG = 174, kAccentB = 66;
constexpr uint8_t kErrorR = 244, kErrorG = 104, kErrorB = 104;
constexpr uint8_t kSelectR = 74, kSelectG = 108, kSelectB = 176;
constexpr uint8_t kGroupColors[6][3] = {
    {240, 84, 84},   {86, 220, 126},  {92, 150, 250},
    {246, 210, 84},  {226, 112, 226}, {88, 226, 226}};

bool starts_with_ci(const std::string& text, const std::string& prefix) {
  if (text.size() < prefix.size()) return false;
  for (size_t i = 0; i < prefix.size(); ++i) {
    if (std::tolower((unsigned char)text[i]) !=
        std::tolower((unsigned char)prefix[i]))
      return false;
  }
  return true;
}

bool ends_with_ci(const std::string& text, const std::string& suffix) {
  if (text.size() < suffix.size()) return false;
  size_t offset = text.size() - suffix.size();
  for (size_t i = 0; i < suffix.size(); ++i) {
    if (std::tolower((unsigned char)text[offset + i]) !=
        std::tolower((unsigned char)suffix[i]))
      return false;
  }
  return true;
}

std::string unique_path(const std::string& path, const std::string& keep) {
  if (!editor_file_exists(path) || path == keep) return path;
  std::string dir = editor_dirname(path);
  std::string stem = editor_stem(path);
  std::string ext = editor_extension_lower(path);
  for (int i = 1; i < 1000; ++i) {
    std::string candidate = editor_join(dir, stem + "-" + std::to_string(i) + ext);
    if (!editor_file_exists(candidate) || candidate == keep) return candidate;
  }
  return path;
}
}  // namespace

EditorApp::EditorApp(std::string root) : root_(std::move(root)) {}

EditorApp::~EditorApp() {
  if (texture_) SDL_DestroyTexture(texture_);
  if (renderer_) SDL_DestroyRenderer(renderer_);
  if (window_) SDL_DestroyWindow(window_);
  if (window_ || renderer_) SDL_Quit();
}

bool EditorApp::init_assets(std::string& error) {
  assets_.root = root_;
  original_levels_ = editor_original_level_list();
  original_backgrounds_ = editor_original_background_list();
  original_music_ = editor_original_music_list();
  std::string ignored;
  enhanced_backgrounds_ = editor_enhanced_background_list(root_, &ignored);
  enhanced_music_ = editor_enhanced_music_list(root_, &ignored);
  enhanced_levels_ = editor_enhanced_level_list(root_);
  new_level();
  if (!assets_.load(error)) return false;
  return true;
}

bool EditorApp::init_video(std::string& error) {
  SDL_SetHint(SDL_HINT_VIDEO_HIGHDPI_DISABLED, "1");
  SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "0");
  if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_TIMER) != 0) {
    error = std::string("SDL_Init failed: ") + SDL_GetError();
    return false;
  }
  window_ = SDL_CreateWindow("Origamo Level Editor", SDL_WINDOWPOS_CENTERED,
                             SDL_WINDOWPOS_CENTERED, width_, height_,
                             SDL_WINDOW_RESIZABLE);
  if (!window_) {
    error = std::string("SDL_CreateWindow failed: ") + SDL_GetError();
    SDL_Quit();
    return false;
  }
  SDL_SetWindowMinimumSize(window_, 1000, 760);
  renderer_ = SDL_CreateRenderer(window_, -1,
                                 SDL_RENDERER_ACCELERATED | SDL_RENDERER_PRESENTVSYNC);
  if (!renderer_)
    renderer_ = SDL_CreateRenderer(window_, -1, SDL_RENDERER_ACCELERATED);
  if (!renderer_) renderer_ = SDL_CreateRenderer(window_, -1, SDL_RENDERER_SOFTWARE);
  if (!renderer_) {
    error = std::string("SDL_CreateRenderer failed: ") + SDL_GetError();
    SDL_DestroyWindow(window_);
    window_ = nullptr;
    SDL_Quit();
    return false;
  }
  int output_w = width_, output_h = height_;
  SDL_GetRendererOutputSize(renderer_, &output_w, &output_h);
  install_layout(output_w, output_h);
  texture_ = SDL_CreateTexture(renderer_, SDL_PIXELFORMAT_RGBA32,
                               SDL_TEXTUREACCESS_STREAMING, width_, height_);
  if (!texture_) {
    error = std::string("SDL_CreateTexture failed: ") + SDL_GetError();
    return false;
  }
  SDL_StartTextInput();
  return true;
}

void EditorApp::install_layout(int width, int height) {
  width_ = std::max(1000, width);
  height_ = std::max(760, height);
  ui_.assign(size_t(width_) * height_ * 4, 0);
}

void EditorApp::resize(int width, int height) {
  int new_width = std::max(1000, width);
  int new_height = std::max(760, height);
  if (new_width == width_ && new_height == height_) return;
  width_ = new_width;
  height_ = new_height;
  ui_.assign(size_t(width_) * height_ * 4, 0);
  if (renderer_) {
    if (texture_) SDL_DestroyTexture(texture_);
    texture_ = SDL_CreateTexture(renderer_, SDL_PIXELFORMAT_RGBA32,
                                 SDL_TEXTUREACCESS_STREAMING, width_, height_);
  }
}

bool EditorApp::point_in(const SDL_Rect& rect) const {
  return point_in(rect, mouse_x_, mouse_y_);
}

bool EditorApp::point_in(const SDL_Rect& rect, int x, int y) const {
  return x >= rect.x && y >= rect.y && x < rect.x + rect.w && y < rect.y + rect.h;
}

void EditorApp::fill_rect(const SDL_Rect& rect, uint8_t r, uint8_t g, uint8_t b,
                          uint8_t a) {
  int x0 = std::max(0, rect.x), y0 = std::max(0, rect.y);
  int x1 = std::min(width_, rect.x + rect.w), y1 = std::min(height_, rect.y + rect.h);
  for (int y = y0; y < y1; ++y) {
    for (int x = x0; x < x1; ++x) {
      size_t at = (size_t(y) * width_ + x) * 4;
      if (a >= 255) {
        ui_[at] = r;
        ui_[at + 1] = g;
        ui_[at + 2] = b;
        ui_[at + 3] = 255;
      } else {
        ui_[at] = uint8_t((int(r) * a + ui_[at] * (255 - a)) / 255);
        ui_[at + 1] = uint8_t((int(g) * a + ui_[at + 1] * (255 - a)) / 255);
        ui_[at + 2] = uint8_t((int(b) * a + ui_[at + 2] * (255 - a)) / 255);
        ui_[at + 3] = 255;
      }
    }
  }
}

void EditorApp::outline_rect(const SDL_Rect& rect, uint8_t r, uint8_t g, uint8_t b,
                             uint8_t a) {
  fill_rect({rect.x, rect.y, rect.w, 1}, r, g, b, a);
  fill_rect({rect.x, rect.y + rect.h - 1, rect.w, 1}, r, g, b, a);
  fill_rect({rect.x, rect.y, 1, rect.h}, r, g, b, a);
  fill_rect({rect.x + rect.w - 1, rect.y, 1, rect.h}, r, g, b, a);
}

int EditorApp::text_width(const std::string& text, int scale) const {
  if (!assets_.font || text.empty()) return 0;
  return assets_.font->text_width(text) * std::max(1, scale);
}

void EditorApp::draw_text(int x, int y, const std::string& text, uint8_t r, uint8_t g,
                          uint8_t b, int scale) {
  if (!assets_.font || text.empty()) return;
  scale = std::max(1, scale);
  int tw = assets_.font->text_width(text);
  int th = assets_.font->height();
  if (tw <= 0 || th <= 0) return;
  std::vector<uint8_t> scratch(size_t(tw) * th, 0);
  assets_.font->draw(scratch, tw, th, 0, 0, text, 1);
  for (int gy = 0; gy < th; ++gy) {
    for (int gx = 0; gx < tw; ++gx) {
      if (!scratch[size_t(gy) * tw + gx]) continue;
      for (int sy = 0; sy < scale; ++sy) {
        for (int sx = 0; sx < scale; ++sx) {
          int dx = x + gx * scale + sx;
          int dy = y + gy * scale + sy;
          if (dx < 0 || dy < 0 || dx >= width_ || dy >= height_) continue;
          size_t at = (size_t(dy) * width_ + dx) * 4;
          ui_[at] = r;
          ui_[at + 1] = g;
          ui_[at + 2] = b;
          ui_[at + 3] = 255;
        }
      }
    }
  }
}

std::string EditorApp::ellipsize(const std::string& text, int max_width,
                                 int scale) const {
  if (!assets_.font || max_width <= 0) return std::string();
  if (text_width(text, scale) <= max_width) return text;
  const std::string suffix = "...";
  if (text_width(suffix, scale) > max_width) return std::string();
  std::string result = text;
  while (!result.empty() && text_width(result + suffix, scale) > max_width)
    result.pop_back();
  return result + suffix;
}

bool EditorApp::button(const SDL_Rect& rect, const std::string& label, bool selected,
                       bool enabled) {
  bool hover = enabled && point_in(rect);
  uint8_t r = kPanelLightR, g = kPanelLightG, b = kPanelLightB;
  uint8_t tr = kTextR, tg = kTextG, tb = kTextB;
  if (!enabled) {
    r = 40; g = 42; b = 48;
    tr = 98; tg = 102; tb = 110;
  } else if (selected) {
    r = kAccentR; g = kAccentG; b = kAccentB;
    tr = 26; tg = 24; tb = 20;
  } else if (hover) {
    r = 70; g = 76; b = 88;
  }
  fill_rect(rect, r, g, b);
  outline_rect(rect, selected ? 244 : 88, selected ? 198 : 94, selected ? 96 : 108);
  int tw = text_width(label);
  draw_text(rect.x + (rect.w - tw) / 2, rect.y + (rect.h - 11) / 2, label, tr, tg, tb);
  if (enabled && mouse_pressed_ && !ui_click_consumed_ && point_in(rect)) {
    ui_click_consumed_ = true;
    return true;
  }
  return false;
}

bool EditorApp::text_field(const SDL_Rect& rect, std::string& value, bool& active,
                           size_t max_length, bool enabled, TextEditState& state) {
  (void)max_length;
  fill_rect(rect, 28, 30, 35);
  outline_rect(rect, active ? 220 : 60, active ? 172 : 64, active ? 72 : 72);
  const int inner = rect.w - 8;
  const int size = int(value.size());
  state.cursor = std::max(0, std::min(state.cursor, size));
  state.scroll = std::max(0, std::min(state.scroll, size));
  if (state.scroll > state.cursor) state.scroll = state.cursor;

  auto string_width = [&](const std::string& text) {
    return assets_.font ? assets_.font->text_width(text) : 0;
  };

  // Keep the caret visible by scrolling the visible suffix.
  while (state.scroll < state.cursor &&
         string_width(value.substr(size_t(state.scroll),
                                   size_t(state.cursor - state.scroll))) > inner)
    ++state.scroll;
  if (state.cursor == size) {
    while (state.scroll < size &&
           string_width(value.substr(size_t(state.scroll))) > inner)
      ++state.scroll;
  }

  std::string visible;
  for (int i = state.scroll; i < size; ++i) {
    std::string next = visible + value[size_t(i)];
    if (string_width(next) > inner) break;
    visible = next;
  }
  draw_text(rect.x + 4, rect.y + (rect.h - 11) / 2, visible, 228, 231, 238);

  if (active) {
    int prefix_width = string_width(value.substr(
        size_t(state.scroll), size_t(state.cursor - state.scroll)));
    int cursor_x = rect.x + 4 + prefix_width;
    cursor_x = std::max(rect.x + 4, std::min(rect.x + rect.w - 4, cursor_x));
    fill_rect({cursor_x, rect.y + 5, 1, rect.h - 10}, 230, 190, 80);
  }

  if (enabled && mouse_pressed_ && !ui_click_consumed_ && point_in(rect)) {
    active = true;
    ui_click_consumed_ = true;
    // Place the caret at the nearest character boundary under the click.
    int local = mouse_x_ - (rect.x + 4);
    int index = state.scroll;
    int width = 0;
    while (index < size) {
      int glyph = assets_.font
                      ? assets_.font->glyph_width((unsigned char)value[size_t(index)])
                      : 0;
      if (width + glyph / 2 >= local) break;
      width += glyph;
      ++index;
    }
    state.cursor = index;
    return true;
  }
  return false;
}

void EditorApp::image_indexed(const Image& image, const SDL_Rect& dest,
                              int transparent_key) {
  if (dest.w <= 0 || dest.h <= 0 || image.width <= 0 || image.height <= 0) return;
  for (int y = 0; y < dest.h; ++y) {
    int sy = int((int64_t(y) * image.height) / dest.h);
    for (int x = 0; x < dest.w; ++x) {
      int sx = int((int64_t(x) * image.width) / dest.w);
      uint8_t index = image.pixels[size_t(sy) * image.width + sx];
      if (transparent_key >= 0 && index == uint8_t(transparent_key)) continue;
      const auto& color = assets_.palette[index];
      int dx = dest.x + x, dy = dest.y + y;
      if (dx < 0 || dy < 0 || dx >= width_ || dy >= height_) continue;
      size_t at = (size_t(dy) * width_ + dx) * 4;
      ui_[at] = color[0];
      ui_[at + 1] = color[1];
      ui_[at + 2] = color[2];
      ui_[at + 3] = 255;
    }
  }
}

void EditorApp::image_rgba(const RgbaImage& image, const SDL_Rect& dest) {
  if (dest.w <= 0 || dest.h <= 0 || image.width <= 0 || image.height <= 0) return;
  for (int y = 0; y < dest.h; ++y) {
    int sy = int((int64_t(y) * image.height) / dest.h);
    for (int x = 0; x < dest.w; ++x) {
      int sx = int((int64_t(x) * image.width) / dest.w);
      int dx = dest.x + x, dy = dest.y + y;
      if (dx < 0 || dy < 0 || dx >= width_ || dy >= height_) continue;
      size_t src = (size_t(sy) * image.width + sx) * 4;
      size_t at = (size_t(dy) * width_ + dx) * 4;
      ui_[at] = image.pixels[src];
      ui_[at + 1] = image.pixels[src + 1];
      ui_[at + 2] = image.pixels[src + 2];
      ui_[at + 3] = 255;
    }
  }
}

int EditorApp::draw_list(const std::string& id, const SDL_Rect& rect,
                         const std::vector<std::string>& items, int selected) {
  const int row_height = 20;
  int visible = std::max(1, (rect.h - 4) / row_height);
  int& scroll = list_scroll_[id];
  int max_scroll = std::max(0, int(items.size()) - visible);
  scroll = std::max(0, std::min(scroll, max_scroll));
  fill_rect(rect, 26, 28, 33);
  outline_rect(rect, 58, 62, 70);
  int list_width = rect.w - 15;
  int clicked = -1;
  for (int i = 0; i < visible; ++i) {
    int index = scroll + i;
    if (index >= int(items.size())) break;
    SDL_Rect row{rect.x + 2, rect.y + 2 + i * row_height, list_width - 4,
                 row_height - 1};
    bool hover = point_in(row);
    if (index == selected)
      fill_rect(row, kSelectR, kSelectG, kSelectB);
    else if (hover)
      fill_rect(row, 50, 54, 63);
    else
      fill_rect(row, 30, 32, 38);
    draw_text(row.x + 6, row.y + 4,
              ellipsize(items[size_t(index)], row.w - 12),
              index == selected ? 238 : 205, index == selected ? 242 : 211,
              index == selected ? 250 : 220);
    if (mouse_pressed_ && !ui_click_consumed_ && point_in(row)) {
      ui_click_consumed_ = true;
      clicked = index;
    }
  }

  SDL_Rect track{rect.x + rect.w - 11, rect.y + 2, 9, rect.h - 4};
  fill_rect(track, 40, 43, 50);
  if (items.size() > size_t(visible)) {
    int thumb_height =
        std::max(18, int((int64_t)track.h * visible / int(items.size())));
    int max_thumb = std::max(0, track.h - thumb_height);
    int thumb_y =
        track.y + (max_scroll ? int((int64_t)max_thumb * scroll / max_scroll) : 0);
    fill_rect({track.x, thumb_y, track.w, thumb_height}, 122, 128, 140);
    if (mouse_pressed_ && !ui_click_consumed_ && point_in(track)) {
      int position = mouse_y_ - track.y - thumb_height / 2;
      position = std::max(0, std::min(max_thumb, position));
      scroll = max_thumb ? int((int64_t)position * max_scroll / max_thumb) : 0;
      ui_click_consumed_ = true;
    }
  }
  if (items.empty()) draw_text(rect.x + 10, rect.y + 8, "No entries", kDimR, kDimG, kDimB);

  ListHit hit;
  hit.id = id;
  hit.rect = rect;
  hit.item_count = int(items.size());
  hit.row_height = row_height;
  hit.visible = visible;
  list_hits_.push_back(hit);
  return clicked;
}

void EditorApp::draw_toolbar() {
  fill_rect({0, 0, width_, kToolbarHeight}, 34, 37, 43);
  fill_rect({0, kToolbarHeight - 1, width_, 1}, 62, 67, 76);
  int x = 10, y = 8;
  const int height = 30;
  const bool enabled = modal_ == Modal::None;
  auto toolbar_button = [&](const std::string& label, bool action_enabled) {
    int w = text_width(label) + 24;
    SDL_Rect rect{x, y, w, height};
    x += w + 8;
    return button(rect, label, false, enabled && action_enabled);
  };
  if (toolbar_button("New", true)) new_level();
  if (toolbar_button("Create Level", true)) open_modal(Modal::CreateLevel);
  if (toolbar_button("Open Original", true)) open_modal(Modal::OpenOriginal);
  if (toolbar_button("Open txt", true)) open_modal(Modal::OpenText);
  if (toolbar_button("Save", has_save_target_ &&
                               editor_is_under_enhance(root_, save_path_))) {
    std::string error;
    if (!save_current(error)) set_status(error, true);
  }
  if (toolbar_button("Save As", true)) open_modal(Modal::SaveAs);
  if (toolbar_button("Help", true)) open_modal(Modal::Help);

  const std::string title = "Origamo Level Editor";
  int tw = text_width(title, 2);
  if (x + 20 + tw < width_ - 10)
    draw_text(width_ - 10 - tw, y + 5, title, 222, 180, 78, 2);
}

void EditorApp::draw_sidebar() {
  fill_rect({0, kToolbarHeight, kSidebarWidth,
             height_ - kToolbarHeight - kStatusHeight},
            kPanelR, kPanelG, kPanelB);
  fill_rect({kSidebarWidth - 1, kToolbarHeight, 1,
             height_ - kToolbarHeight - kStatusHeight},
            60, 64, 73);

  const int px = 14;
  const int content_w = kSidebarWidth - 28;
  int y = kToolbarHeight + 12;
  const int max_y = height_ - kStatusHeight - 12;
  const bool enabled = modal_ == Modal::None;

  auto section = [&](const char* title) {
    if (y + 18 > max_y) return;
    draw_text(px, y, title, kAccentR, kAccentG, kAccentB);
    fill_rect({px, y + 13, content_w, 1}, 68, 74, 84);
    y += 18;
  };
  auto separator = [&]() {
    y += 5;
    fill_rect({px, y, content_w, 1}, 54, 58, 66);
    y += 6;
  };

  section("LEVEL");
  draw_text(px, y, "Name", kDimR, kDimG, kDimB);
  y += 13;
  text_field({px, y, content_w, 26}, level_.name, name_edit_active_, 80, enabled,
             name_edit_state_);
  y += 34;

  auto int_row = [&](const char* label, int& value, int step, int low, int high) {
    draw_text(px, y + 3, label, kDimR, kDimG, kDimB);
    if (button({px + 86, y - 2, 24, 24}, "-", false, enabled))
      value = std::max(low, value - step);
    fill_rect({px + 114, y - 2, 84, 24}, 28, 30, 35);
    outline_rect({px + 114, y - 2, 84, 24}, 60, 64, 72);
    std::string text = std::to_string(value);
    draw_text(px + 114 + (84 - text_width(text)) / 2, y + 4, text, kTextR, kTextG,
              kTextB);
    if (button({px + 202, y - 2, 24, 24}, "+", false, enabled))
      value = std::min(high, value + step);
    y += 28;
  };
  int_row("Score", level_.score, 50, 0, 999999);
  int_row("Belt", level_.belt, 1, 0, 999);
  int_row("Spacing", level_.spacing, 5, 0, 255);

  draw_text(px, y + 3, "Speed", kDimR, kDimG, kDimB);
  for (int i = 0; i < 3; ++i) {
    if (button({px + 86 + i * 34, y - 2, 30, 24}, std::to_string(i),
               level_.speed == i, enabled))
      level_.speed = i;
  }
  const char* speed_name = level_.speed == 0 ? "slow" : level_.speed == 1 ? "normal" : "fast";
  draw_text(px + 86 + 3 * 34 + 8, y + 3, speed_name, kDimR, kDimG, kDimB);
  y += 28;

  separator();
  section("BACKGROUND");
  std::string background = level_.background.kind == BackgroundKind::None
                               ? "none"
                               : (level_.background.kind == BackgroundKind::Original
                                      ? "original: " + level_.background.value
                                      : "enhanced: " + level_.background.value);
  draw_text(px, y, ellipsize(background, content_w), kTextR, kTextG, kTextB);
  y += 16;
  int half = (content_w - 8) / 2;
  if (button({px, y, half, 26}, "Original...", false, enabled))
    open_modal(Modal::BackgroundOriginal);
  if (button({px + half + 8, y, half, 26}, "Enhanced...", false, enabled))
    open_modal(Modal::BackgroundEnhanced);
  y += 30;
  {
    std::ostringstream rect;
    rect << "rect " << level_.background.rect_x << "," << level_.background.rect_y
         << "  " << level_.background.rect_w << "x" << level_.background.rect_h;
    draw_text(px, y, rect.str(), 132, 138, 148);
  }
  y += 18;

  draw_text(px, y, "Music", kDimR, kDimG, kDimB);
  y += 13;
  std::string music = level_.music.kind == MusicKind::None
                          ? "none"
                          : (level_.music.kind == MusicKind::Original
                                 ? "original: " + level_.music.value
                                 : "enhanced: " + level_.music.value);
  draw_text(px, y, ellipsize(music, content_w), kTextR, kTextG, kTextB);
  y += 16;
  if (button({px, y, half, 26}, "Original...", false, enabled))
    open_modal(Modal::MusicOriginal);
  if (button({px + half + 8, y, half, 26}, "Enhanced...", false, enabled))
    open_modal(Modal::MusicEnhanced);
  y += 30;

  separator();
  section("TILES");
  draw_text(px, y, "Group", kDimR, kDimG, kDimB);
  y += 13;
  int group_gap = 4;
  int group_w = (content_w - 5 * group_gap) / 6;
  for (int g = 0; g < 6; ++g) {
    SDL_Rect group_button{px + g * (group_w + group_gap), y, group_w, 24};
    if (button(group_button, std::to_string(g + 1), selected_group_ == g, enabled))
      selected_group_ = g;
    fill_rect({group_button.x + 3, group_button.y + 3, 4, 4},
              kGroupColors[g][0], kGroupColors[g][1], kGroupColors[g][2]);
  }
  y += 28;
  draw_text(px, y, "Tile", kDimR, kDimG, kDimB);
  y += 13;
  int tile_gap = 6;
  int tile_w = (content_w - 4 * tile_gap) / 5;
  for (int v = 0; v < 5; ++v) {
    SDL_Rect box{px + v * (tile_w + tile_gap), y, tile_w, 50};
    bool selected = selected_variant_ == v;
    bool hover = enabled && point_in(box);
    fill_rect(box, selected ? 66 : hover ? 50 : 32, selected ? 78 : hover ? 54 : 34,
              selected ? 96 : hover ? 63 : 40);
    outline_rect(box, selected ? kAccentR : 66, selected ? kAccentG : 70,
                 selected ? kAccentB : 80);
    const Image* image = assets_.outline(selected_group_, v);
    if (image) {
      int inner = 38;
      image_indexed(*image, {box.x + (box.w - inner) / 2, box.y + 2, inner, inner}, 255);
    }
    draw_text(box.x + 4, box.y + box.h - 13, std::to_string(v + 1),
              selected ? 240 : 170, selected ? 200 : 176, selected ? 110 : 188);
    if (enabled && mouse_pressed_ && !ui_click_consumed_ && point_in(box)) {
      selected_variant_ = v;
      ui_click_consumed_ = true;
    }
  }
  y += 56;
  draw_text(px, y,
            "Selected: " + std::to_string(selected_group_ + 1) + "-" +
                std::to_string(selected_variant_ + 1),
            132, 138, 148);
  y += 18;

  separator();
  section("TOOLS");
  const int third = (content_w - 12) / 3;
  if (button({px, y, third, 26}, "Draw", tool_ == Tool::Draw, enabled))
    tool_ = Tool::Draw;
  if (button({px + third + 6, y, third, 26}, "Fill", tool_ == Tool::Fill, enabled))
    tool_ = Tool::Fill;
  if (button({px + 2 * (third + 6), y, third, 26}, "Erase",
             tool_ == Tool::Erase, enabled))
    tool_ = Tool::Erase;
  y += 30;
  if (button({px, y, third, 26}, "Undo", false, enabled && !undo_stack_.empty()))
    undo();
  if (button({px + third + 6, y, third, 26}, "Redo", false,
             enabled && !redo_stack_.empty()))
    redo();
  if (button({px + 2 * (third + 6), y, third, 26}, "Clear", false, enabled))
    clear_cells();
  y += 30;
  if (button({px, y, half, 26}, show_grid_ ? "Grid: on" : "Grid: off", show_grid_,
             enabled))
    show_grid_ = !show_grid_;
  if (button({px + half + 8, y, half, 26},
             show_groups_ ? "Groups: on" : "Groups: off", show_groups_, enabled))
    show_groups_ = !show_groups_;
  y += 30;
  draw_text(px, y, "Cells: " + std::to_string(level_.cells.size()), kDimR, kDimG,
            kDimB);
}

void EditorApp::canvas_blend(int x, int y, uint8_t r, uint8_t g, uint8_t b,
                             uint8_t a) {
  if (x < 0 || y < 0 || x >= 640 || y >= 400) return;
  size_t at = (size_t(y) * 640 + x) * 4;
  if (a >= 255) {
    canvas_pixels_[at] = r;
    canvas_pixels_[at + 1] = g;
    canvas_pixels_[at + 2] = b;
    canvas_pixels_[at + 3] = 255;
    return;
  }
  if (a == 0) return;
  canvas_pixels_[at] =
      uint8_t((int(r) * a + canvas_pixels_[at] * (255 - a)) / 255);
  canvas_pixels_[at + 1] =
      uint8_t((int(g) * a + canvas_pixels_[at + 1] * (255 - a)) / 255);
  canvas_pixels_[at + 2] =
      uint8_t((int(b) * a + canvas_pixels_[at + 2] * (255 - a)) / 255);
  canvas_pixels_[at + 3] = 255;
}

void EditorApp::canvas_outline(int x, int y, int w, int h, uint8_t r, uint8_t g,
                               uint8_t b, uint8_t a) {
  for (int i = 0; i < w; ++i) {
    canvas_blend(x + i, y, r, g, b, a);
    canvas_blend(x + i, y + h - 1, r, g, b, a);
  }
  for (int i = 0; i < h; ++i) {
    canvas_blend(x, y + i, r, g, b, a);
    canvas_blend(x + w - 1, y + i, r, g, b, a);
  }
}

void EditorApp::canvas_blit_indexed(const Image& image, int x, int y,
                                    int transparent_key, int alpha) {
  for (int sy = 0; sy < image.height; ++sy) {
    for (int sx = 0; sx < image.width; ++sx) {
      uint8_t index = image.pixels[size_t(sy) * image.width + sx];
      if (transparent_key >= 0 && index == uint8_t(transparent_key)) continue;
      const auto& color = assets_.palette[index];
      canvas_blend(x + sx, y + sy, color[0], color[1], color[2], uint8_t(alpha));
    }
  }
}

void EditorApp::canvas_grid() {
  const EditorBackground& background = level_.background;
  int x0 = std::max(0, background.rect_x);
  int y0 = std::max(0, background.rect_y);
  int x1 = std::min(639, background.rect_x + background.rect_w - 1);
  int y1 = std::min(399, background.rect_y + background.rect_h - 1);
  int grid = std::max(8, level_.grid);
  int start_x = level_.grid_origin_x;
  while (start_x > x0) start_x -= grid;
  while (start_x + grid < x0) start_x += grid;
  for (int x = start_x; x <= x1; x += grid) {
    if (x < x0) continue;
    for (int y = y0; y <= y1; ++y) canvas_blend(x, y, 255, 225, 120, 52);
  }
  int start_y = level_.grid_origin_y;
  while (start_y > y0) start_y -= grid;
  while (start_y + grid < y0) start_y += grid;
  for (int y = start_y; y <= y1; y += grid) {
    if (y < y0) continue;
    for (int x = x0; x <= x1; ++x) canvas_blend(x, y, 255, 225, 120, 52);
  }
}

void EditorApp::canvas_group_overlay() {
  for (const EditorCell& cell : level_.cells) {
    const Image* image = assets_.outline(cell.group, cell.variant);
    if (!image) continue;
    int x = cell.x - image->origin_x;
    int y = cell.y - image->origin_y;
    int w = image->width;
    int h = image->height;
    const uint8_t* color = kGroupColors[std::max(0, std::min(5, cell.group))];
    for (int sy = 0; sy < image->height; ++sy)
      for (int sx = 0; sx < image->width; ++sx)
        if (image->pixels[size_t(sy) * image->width + sx] != 255)
          canvas_blend(x + sx, y + sy, color[0], color[1], color[2], 38);
    canvas_outline(x, y, w, h, color[0], color[1], color[2], 160);
    for (int sy = 0; sy < 5; ++sy)
      for (int sx = 0; sx < 5; ++sx)
        canvas_blend(x + 1 + sx, y + 1 + sy, color[0], color[1], color[2], 255);
  }
}

bool EditorApp::canvas_logical_position(int& x, int& y) const {
  if (canvas_scale_ <= 0 || !point_in(canvas_dest_)) return false;
  double lx = (mouse_x_ - canvas_dest_.x) / canvas_scale_;
  double ly = (mouse_y_ - canvas_dest_.y) / canvas_scale_;
  x = int(std::floor(lx));
  y = int(std::floor(ly));
  return x >= 0 && y >= 0 && x < 640 && y < 400;
}

void EditorApp::canvas_hover() {
  int lx = 0, ly = 0;
  if (modal_ != Modal::None || !canvas_logical_position(lx, ly)) return;
  const EditorBackground& background = level_.background;
  bool inside_rect = lx >= background.rect_x && ly >= background.rect_y &&
                     lx < background.rect_x + background.rect_w &&
                     ly < background.rect_y + background.rect_h;
  if (!inside_rect) return;

  int grid = std::max(8, level_.grid);
  int dx = lx - level_.grid_origin_x;
  int dy = ly - level_.grid_origin_y;
  int nx = dx / grid;
  int ny = dy / grid;
  if (dx < 0 && dx % grid) --nx;
  if (dy < 0 && dy % grid) --ny;
  int cx = level_.grid_origin_x + nx * grid;
  int cy = level_.grid_origin_y + ny * grid;
  if (background.rect_w > 0 && background.rect_h > 0) {
    cx = std::max(background.rect_x, cx);
    cy = std::max(background.rect_y, cy);
    cx = std::min(background.rect_x + background.rect_w - grid, cx);
    cy = std::min(background.rect_y + background.rect_h - grid, cy);
  }

  if (tool_ == Tool::Draw) {
    canvas_outline(cx, cy, grid, grid, 245, 215, 90, 220);
    const Image* image = assets_.outline(selected_group_, selected_variant_);
    if (image)
      canvas_blit_indexed(*image, cx - image->origin_x, cy - image->origin_y, 255, 130);
  } else if (tool_ == Tool::Fill) {
    const uint8_t* color = kGroupColors[std::max(0, std::min(5, selected_group_))];
    bool found = false;
    for (const EditorCell& cell : level_.cells) {
      const Image* image = assets_.outline(cell.group, cell.variant);
      int x = cell.x - (image ? image->origin_x : 0);
      int y = cell.y - (image ? image->origin_y : 0);
      int w = image ? image->width : 32;
      int h = image ? image->height : 32;
      if (lx >= x && ly >= y && lx < x + w && ly < y + h) {
        if (image &&
            image->pixels[size_t(ly - y) * image->width + size_t(lx - x)] == 255)
          continue;
        canvas_outline(x, y, w, h, color[0], color[1], color[2], 230);
        found = true;
      }
    }
    if (!found) canvas_outline(cx, cy, grid, grid, color[0], color[1], color[2], 130);
  } else {
    for (size_t i = level_.cells.size(); i-- > 0;) {
      const EditorCell& cell = level_.cells[i];
      const Image* image = assets_.outline(cell.group, cell.variant);
      int x = cell.x - (image ? image->origin_x : 0);
      int y = cell.y - (image ? image->origin_y : 0);
      int w = image ? image->width : 32;
      int h = image ? image->height : 32;
      if (lx >= x && ly >= y && lx < x + w && ly < y + h) {
        if (image &&
            image->pixels[size_t(ly - y) * image->width + size_t(lx - x)] == 255)
          continue;
        canvas_outline(x, y, w, h, 245, 90, 90, 230);
        return;
      }
    }
    canvas_outline(cx, cy, grid, grid, 245, 90, 90, 140);
  }
}

void EditorApp::draw_canvas() {
  SDL_Rect area{kSidebarWidth, kToolbarHeight, width_ - kSidebarWidth,
                height_ - kToolbarHeight - kStatusHeight};
  fill_rect(area, 18, 20, 24);
  int margin = 12;
  int available_w = area.w - 2 * margin;
  int available_h = area.h - 2 * margin;
  if (available_w <= 0 || available_h <= 0) return;
  canvas_scale_ = std::min(double(available_w) / 640.0, double(available_h) / 400.0);
  if (canvas_scale_ <= 0) return;
  int dest_w = int(640 * canvas_scale_);
  int dest_h = int(400 * canvas_scale_);
  canvas_dest_ = {area.x + (area.w - dest_w) / 2, area.y + (area.h - dest_h) / 2,
                  dest_w, dest_h};

  int logical_x = 0, logical_y = 0;
  bool inside = canvas_logical_position(logical_x, logical_y);
  bool can_edit = modal_ == Modal::None && !ui_click_consumed_;

  auto snap = [&](int& cx, int& cy) {
    int grid = std::max(8, level_.grid);
    int dx = logical_x - level_.grid_origin_x;
    int dy = logical_y - level_.grid_origin_y;
    int nx = dx / grid;
    int ny = dy / grid;
    if (dx < 0 && dx % grid) --nx;
    if (dy < 0 && dy % grid) --ny;
    cx = level_.grid_origin_x + nx * grid;
    cy = level_.grid_origin_y + ny * grid;
    const EditorBackground& background = level_.background;
    if (background.rect_w > 0 && background.rect_h > 0) {
      cx = std::max(background.rect_x, cx);
      cy = std::max(background.rect_y, cy);
      cx = std::min(background.rect_x + background.rect_w - grid, cx);
      cy = std::min(background.rect_y + background.rect_h - grid, cy);
    }
  };

  if (can_edit && inside) {
    if (mouse_pressed_) {
      begin_edit();
      painting_ = true;
      last_paint_x_ = last_paint_y_ = -1000000;
      if (tool_ == Tool::Draw) {
        int cx = 0, cy = 0;
        snap(cx, cy);
        paint_at(cx, cy);
        last_paint_x_ = cx;
        last_paint_y_ = cy;
      } else if (tool_ == Tool::Fill) {
        fill_at(logical_x, logical_y);
      } else {
        erase_at(logical_x, logical_y);
      }
    } else if (mouse_down_ && painting_ && tool_ == Tool::Draw) {
      int cx = 0, cy = 0;
      snap(cx, cy);
      if (cx != last_paint_x_ || cy != last_paint_y_) {
        paint_at(cx, cy);
        last_paint_x_ = cx;
        last_paint_y_ = cy;
      }
    } else if (mouse_down_ && painting_ && tool_ == Tool::Fill) {
      fill_at(logical_x, logical_y);
    } else if (mouse_down_ && painting_ && tool_ == Tool::Erase) {
      erase_at(logical_x, logical_y);
    }
  }
  if (can_edit && inside && right_pressed_) {
    begin_edit();
    erase_at(logical_x, logical_y);
  }
  if (!mouse_down_) painting_ = false;

  ensure_scene();
  canvas_pixels_ = scene_.pixels;
  if (show_grid_) canvas_grid();
  const EditorBackground& editable = level_.background;
  if (editable.rect_w > 0 && editable.rect_h > 0)
    canvas_outline(editable.rect_x, editable.rect_y, editable.rect_w,
                   editable.rect_h, 240, 196, 74, 120);
  if (show_groups_) canvas_group_overlay();
  canvas_hover();

  // Scale the 640x400 logical canvas into the window buffer (nearest neighbour).
  for (int y = 0; y < dest_h; ++y) {
    int sy = int((int64_t(y) * 400) / dest_h);
    for (int x = 0; x < dest_w; ++x) {
      int sx = int((int64_t(x) * 640) / dest_w);
      size_t src = (size_t(sy) * 640 + sx) * 4;
      int dx = canvas_dest_.x + x, dy = canvas_dest_.y + y;
      if (dx < 0 || dy < 0 || dx >= width_ || dy >= height_) continue;
      size_t at = (size_t(dy) * width_ + dx) * 4;
      ui_[at] = canvas_pixels_[src];
      ui_[at + 1] = canvas_pixels_[src + 1];
      ui_[at + 2] = canvas_pixels_[src + 2];
      ui_[at + 3] = 255;
    }
  }
  outline_rect(canvas_dest_, 90, 96, 108);
  if (!last_scene_error_.empty()) {
    draw_text(canvas_dest_.x + 8, canvas_dest_.y + 8,
              ellipsize(last_scene_error_, canvas_dest_.w - 16), kErrorR, kErrorG,
              kErrorB);
  }
}

void EditorApp::draw_status() {
  fill_rect({0, height_ - kStatusHeight, width_, kStatusHeight}, 30, 32, 38);
  fill_rect({0, height_ - kStatusHeight, width_, 1}, 60, 64, 73);
  std::string save_text = has_save_target_
                              ? (save_path_.empty() ? std::string("(none)") : save_path_)
                              : std::string("(read-only; use Save As)");
  std::string right = "cells: " + std::to_string(level_.cells.size()) + "   save: " +
                      save_text;
  right = ellipsize(right, std::max(200, width_ / 2));
  int tw = text_width(right);
  std::string left = status_.empty() ? "Ready" : status_;
  draw_text(10, height_ - kStatusHeight + 7,
            ellipsize(left, width_ - tw - 40),
            status_error_ ? kErrorR : 205,
            status_error_ ? kErrorG : 210,
            status_error_ ? kErrorB : 218);
  draw_text(std::max(10, width_ - tw - 10), height_ - kStatusHeight + 7, right,
            kDimR, kDimG, kDimB);
}

void EditorApp::open_modal(Modal modal) {
  modal_ = modal;
  modal_selected_ = -1;
  modal_strings_.clear();
  modal_levels_.clear();
  list_scroll_["modal"] = 0;
  switch (modal) {
    case Modal::OpenOriginal:
      modal_title_ = "Open original game level";
      modal_levels_ = original_levels_;
      for (const auto& item : modal_levels_) modal_strings_.push_back(item.label);
      if (starts_with_ci(level_.source, "original:")) {
        unsigned ordinal = unsigned(std::strtoul(level_.source.c_str() + 9, nullptr, 10));
        for (size_t i = 0; i < modal_levels_.size(); ++i)
          if (modal_levels_[i].ordinal == ordinal) modal_selected_ = int(i);
      }
      break;
    case Modal::OpenText:
      modal_title_ = "Open level text file";
      enhanced_levels_ = editor_enhanced_level_list(root_);
      modal_levels_ = enhanced_levels_;
      for (const auto& item : modal_levels_) modal_strings_.push_back(item.label);
      for (size_t i = 0; i < modal_levels_.size(); ++i)
        if (!level_.file_path.empty() && modal_levels_[i].path == level_.file_path)
          modal_selected_ = int(i);
      break;
    case Modal::BackgroundOriginal:
      modal_title_ = "Original game background";
      modal_strings_ = original_backgrounds_;
      if (level_.background.kind == BackgroundKind::Original)
        for (size_t i = 0; i < modal_strings_.size(); ++i)
          if (modal_strings_[i] == level_.background.value) modal_selected_ = int(i);
      break;
    case Modal::BackgroundEnhanced: {
      modal_title_ = "Enhanced background image";
      std::string ignored;
      enhanced_backgrounds_ = editor_enhanced_background_list(root_, &ignored);
      modal_strings_ = enhanced_backgrounds_;
      if (level_.background.kind == BackgroundKind::Enhanced)
        for (size_t i = 0; i < modal_strings_.size(); ++i)
          if (modal_strings_[i] == level_.background.value) modal_selected_ = int(i);
      break;
    }
    case Modal::MusicOriginal:
      modal_title_ = "Original game music";
      modal_strings_ = original_music_;
      if (level_.music.kind == MusicKind::Original)
        for (size_t i = 0; i < modal_strings_.size(); ++i)
          if (modal_strings_[i] == level_.music.value) modal_selected_ = int(i);
      break;
    case Modal::MusicEnhanced: {
      modal_title_ = "Enhanced music file";
      std::string ignored;
      enhanced_music_ = editor_enhanced_music_list(root_, &ignored);
      modal_strings_ = enhanced_music_;
      if (level_.music.kind == MusicKind::Enhanced)
        for (size_t i = 0; i < modal_strings_.size(); ++i)
          if (modal_strings_[i] == level_.music.value) modal_selected_ = int(i);
      break;
    }
    case Modal::CreateLevel:
      modal_title_ = "Create level";
      {
        std::random_device device;
        create_seed_ = device();
      }
      break;
    case Modal::SaveAs:
      modal_title_ = "Save level as";
      path_edit_ = save_path_.empty() ? editor_default_save_path(root_, level_.name)
                                      : save_path_;
      path_edit_active_ = true;
      path_edit_state_.cursor = int(path_edit_.size());
      path_edit_state_.scroll = 0;
      break;
    case Modal::Help:
      modal_title_ = "Help";
      break;
    case Modal::None:
      break;
  }
}

void EditorApp::choose_modal_item(int index) {
  if (index < 0) return;
  if (modal_ == Modal::OpenOriginal || modal_ == Modal::OpenText) {
    if (size_t(index) >= modal_levels_.size()) return;
    const EditorLevelListItem item = modal_levels_[size_t(index)];
    std::string error;
    bool ok = item.original ? open_original(item.ordinal, error)
                            : open_file(item.path, error);
    if (ok) {
      modal_ = Modal::None;
    } else {
      set_status(error, true);
    }
    return;
  }
  if (size_t(index) >= modal_strings_.size()) return;
  const std::string value = modal_strings_[size_t(index)];
  if (modal_ == Modal::BackgroundOriginal) {
    level_.background.kind = BackgroundKind::Original;
    level_.background.value = value;
    int x = 0, y = 0, w = 0, h = 0;
    std::string error;
    if (assets_.background_rect(value, x, y, w, h, error)) {
      level_.background.rect_x = x;
      level_.background.rect_y = y;
      level_.background.rect_w = w;
      level_.background.rect_h = h;
    } else {
      set_status(error, true);
    }
    scene_dirty_ = true;
    modal_ = Modal::None;
  } else if (modal_ == Modal::BackgroundEnhanced) {
    level_.background.kind = BackgroundKind::Enhanced;
    level_.background.value = value;
    scene_dirty_ = true;
    modal_ = Modal::None;
  } else if (modal_ == Modal::MusicOriginal) {
    level_.music.kind = MusicKind::Original;
    level_.music.value = value;
    modal_ = Modal::None;
  } else if (modal_ == Modal::MusicEnhanced) {
    level_.music.kind = MusicKind::Enhanced;
    level_.music.value = value;
    modal_ = Modal::None;
  }
}

void EditorApp::draw_list_modal() {
  int frame_w = std::min(880, width_ - 40);
  int frame_h = std::min(700, height_ - 100);
  SDL_Rect frame{(width_ - frame_w) / 2, (height_ - frame_h) / 2, frame_w, frame_h};
  fill_rect(frame, kPanelR, kPanelG, kPanelB);
  outline_rect(frame, 100, 108, 122);
  fill_rect({frame.x, frame.y, frame.w, 42}, 44, 48, 58);
  draw_text(frame.x + 16, frame.y + 12, modal_title_, 238, 236, 230, 2);
  if (button({frame.x + frame.w - 40, frame.y + 8, 30, 28}, "X")) modal_ = Modal::None;

  bool has_none = modal_ == Modal::BackgroundOriginal ||
                  modal_ == Modal::BackgroundEnhanced ||
                  modal_ == Modal::MusicOriginal || modal_ == Modal::MusicEnhanced;
  int footer_h = has_none ? 42 : 34;
  SDL_Rect list_rect{frame.x + 14, frame.y + 50, frame.w - 28,
                     frame.h - 50 - footer_h};
  int clicked = draw_list("modal", list_rect, modal_strings_, modal_selected_);
  if (clicked >= 0) choose_modal_item(clicked);

  int footer_y = frame.y + frame.h - footer_h + 6;
  if (has_none) {
    if (button({frame.x + 14, footer_y, 110, 26}, "None")) {
      if (modal_ == Modal::BackgroundOriginal || modal_ == Modal::BackgroundEnhanced) {
        level_.background.kind = BackgroundKind::None;
        level_.background.value.clear();
        scene_dirty_ = true;
      } else {
        level_.music.kind = MusicKind::None;
        level_.music.value.clear();
      }
      modal_ = Modal::None;
    }
  }
  if (button({frame.x + frame.w - 104, footer_y, 90, 26}, "Close"))
    modal_ = Modal::None;
}

void EditorApp::draw_create_modal() {
  int frame_w = std::min(560, width_ - 40);
  int frame_h = 330;
  SDL_Rect frame{(width_ - frame_w) / 2, (height_ - frame_h) / 2, frame_w, frame_h};
  fill_rect(frame, kPanelR, kPanelG, kPanelB);
  outline_rect(frame, 100, 108, 122);
  fill_rect({frame.x, frame.y, frame.w, 42}, 44, 48, 58);
  draw_text(frame.x + 16, frame.y + 12, modal_title_, 238, 236, 230, 2);
  if (button({frame.x + frame.w - 40, frame.y + 8, 30, 28}, "X")) {
    modal_ = Modal::None;
    return;
  }

  const int label_x = frame.x + 24;
  const int control_x = frame.x + 210;
  int y = frame.y + 66;
  auto stepper = [&](const char* label, int& value, int step, int low, int high) {
    draw_text(label_x, y + 5, label, kTextR, kTextG, kTextB);
    if (button({control_x, y, 34, 28}, "-")) value = std::max(low, value - step);
    fill_rect({control_x + 42, y, 90, 28}, 28, 30, 35);
    outline_rect({control_x + 42, y, 90, 28}, 60, 64, 72);
    std::string text = std::to_string(value);
    draw_text(control_x + 42 + (90 - text_width(text)) / 2, y + 7, text,
              kTextR, kTextG, kTextB);
    if (button({control_x + 140, y, 34, 28}, "+")) value = std::min(high, value + step);
    y += 42;
  };

  stepper("Fill percent", create_fill_percent_, 5, 5, 85);
  stepper("Groups", create_groups_, 1, 1, 6);

  draw_text(label_x, y + 5, "Seed", kTextR, kTextG, kTextB);
  fill_rect({control_x, y, 130, 28}, 28, 30, 35);
  outline_rect({control_x, y, 130, 28}, 60, 64, 72);
  std::string seed_text = std::to_string(create_seed_);
  draw_text(control_x + (130 - text_width(seed_text)) / 2, y + 7, seed_text,
            kTextR, kTextG, kTextB);
  if (button({control_x + 140, y, 110, 28}, "New seed")) {
    std::random_device device;
    create_seed_ = device();
  }
  y += 44;

  const int estimated = int(std::lround(create_fill_percent_ / 100.0 * 14 * 9));
  std::ostringstream info;
  info << "About " << estimated << " cells. Background and music are picked "
       << "from the original files.";
  draw_text(label_x, y, ellipsize(info.str(), frame.w - 48), kDimR, kDimG, kDimB);

  const int button_y = frame.y + frame_h - 44;
  if (button({frame.x + frame.w - 210, button_y, 90, 28}, "Create")) {
    create_generated_level();
    return;
  }
  if (button({frame.x + frame.w - 110, button_y, 90, 28}, "Cancel"))
    modal_ = Modal::None;
}

void EditorApp::draw_save_modal() {
  int frame_w = std::min(780, width_ - 40);
  int frame_h = 220;
  SDL_Rect frame{(width_ - frame_w) / 2, (height_ - frame_h) / 2, frame_w, frame_h};
  fill_rect(frame, kPanelR, kPanelG, kPanelB);
  outline_rect(frame, 100, 108, 122);
  fill_rect({frame.x, frame.y, frame.w, 42}, 44, 48, 58);
  draw_text(frame.x + 16, frame.y + 12, modal_title_, 238, 236, 230, 2);
  if (button({frame.x + frame.w - 40, frame.y + 8, 30, 28}, "X")) modal_ = Modal::None;

  draw_text(frame.x + 20, frame.y + 58,
            "Writes the editor txt format under enhance/; original files are never modified.",
            kDimR, kDimG, kDimB);
  text_field({frame.x + 20, frame.y + 84, frame.w - 40, 28}, path_edit_,
             path_edit_active_, 512, true, path_edit_state_);

  int button_y = frame.y + frame_h - 44;
  if (button({frame.x + frame.w - 210, button_y, 90, 28}, "Save")) {
    std::string error;
    if (save_to(path_edit_, error)) {
      modal_ = Modal::None;
    } else {
      set_status(error, true);
    }
  }
  if (button({frame.x + frame.w - 110, button_y, 90, 28}, "Cancel"))
    modal_ = Modal::None;
}

void EditorApp::draw_help_modal() {
  int frame_w = std::min(800, width_ - 40);
  int frame_h = std::min(460, height_ - 80);
  SDL_Rect frame{(width_ - frame_w) / 2, (height_ - frame_h) / 2, frame_w, frame_h};
  fill_rect(frame, kPanelR, kPanelG, kPanelB);
  outline_rect(frame, 100, 108, 122);
  fill_rect({frame.x, frame.y, frame.w, 42}, 44, 48, 58);
  draw_text(frame.x + 16, frame.y + 12, modal_title_, 238, 236, 230, 2);
  if (button({frame.x + frame.w - 40, frame.y + 8, 30, 28}, "X")) modal_ = Modal::None;

  const char* lines[] = {
      "Left click: draw the selected tile.",
      "Fill tool: left click/drag recolors existing tiles to the selected group.",
      "Right click (or the Erase tool): remove the tile under the cursor.",
      "D / 1 draw, F / 3 fill, E / 2 erase, G grid, C group colours.",
      "Ctrl+Z undo, Ctrl+Y redo, Ctrl+S save, F1 help.",
      "",
      "Create Level builds a fresh level from a seed, fill percent and group count.",
      "Load an original game level or a txt file from enhance/levels.",
      "Original game levels are read-only; use Save As to create an enhanced copy.",
      "Choose an original CEP background or an enhanced JPG/PNG background.",
      "Choose original XMI music or an enhanced audio file (if present).",
      "",
      "Save writes only under the enhance/ folder (default enhance/levels/<name>.txt).",
      "Format fields: format, version, name, source, background, background_rect,",
      "music, score, belt, speed, spacing, grid, grid_origin, cell=g,v,x,y.",
  };
  int y = frame.y + 60;
  for (const char* line : lines) {
    draw_text(frame.x + 22, y, line, 205, 210, 218);
    y += 18;
  }
  if (button({frame.x + frame.w - 104, frame.y + frame.h - 40, 90, 26}, "Close"))
    modal_ = Modal::None;
}

void EditorApp::draw_modal() {
  fill_rect({0, 0, width_, height_}, 0, 0, 0, 160);
  if (modal_ == Modal::SaveAs)
    draw_save_modal();
  else if (modal_ == Modal::CreateLevel)
    draw_create_modal();
  else if (modal_ == Modal::Help)
    draw_help_modal();
  else
    draw_list_modal();
}

void EditorApp::ensure_scene() {
  if (!scene_dirty_) return;
  std::string error;
  assets_.make_scene(level_, scene_, error);
  scene_dirty_ = false;
  if (!error.empty()) {
    if (error != last_scene_error_) {
      set_status(error, true);
      last_scene_error_ = error;
    }
  } else {
    last_scene_error_.clear();
  }
}

void EditorApp::render_ui() {
  if (ui_.size() != size_t(width_) * height_ * 4)
    ui_.assign(size_t(width_) * height_ * 4, 0);
  std::fill(ui_.begin(), ui_.end(), 0);
  list_hits_.clear();
  draw_toolbar();
  draw_sidebar();
  draw_canvas();
  draw_status();
  if (modal_ != Modal::None) draw_modal();
  last_list_hits_ = list_hits_;
}

void EditorApp::set_status(const std::string& text, bool error) {
  status_ = text;
  status_error_ = error;
}

void EditorApp::sync_save_path() {
  std::string levels_dir = editor_join(root_, "enhance/levels");
  if (!level_.file_path.empty()) {
    std::string path = level_.file_path;
    std::replace(path.begin(), path.end(), '\\', '/');
    std::string dir = levels_dir;
    std::replace(dir.begin(), dir.end(), '\\', '/');
    if (starts_with_ci(path, dir + "/")) {
      std::string stem = editor_stem(level_.file_path);
      if (ends_with_ci(stem, "-edited")) {
        save_path_ = level_.file_path;
        return;
      }
      // Never overwrite the loaded source: write a sibling "-edited" file
      // into the same game-pickup directory.
      save_path_ = unique_path(editor_join(levels_dir, stem + "-edited.txt"),
                               level_.file_path);
      return;
    }
  }
  save_path_ = unique_path(editor_default_save_path(root_, level_.name),
                           level_.file_path);
}

void EditorApp::name_changed(const std::string& old_name) {
  if (save_path_ == editor_default_save_path(root_, old_name))
    save_path_ = unique_path(editor_default_save_path(root_, level_.name),
                             level_.file_path);
}

bool EditorApp::open_original(unsigned ordinal, std::string& error) {
  EditorLevel loaded;
  if (!editor_load_original_level(root_, ordinal, loaded, error)) return false;
  level_ = loaded;
  sync_save_path();
  has_save_target_ = false;  // Original data is read-only; use Save As.
  undo_stack_.clear();
  redo_stack_.clear();
  painting_ = false;
  scene_dirty_ = true;
  last_scene_error_.clear();
  name_edit_state_.cursor = int(level_.name.size());
  name_edit_state_.scroll = 0;
  set_status("Loaded original level " + std::to_string(ordinal) + ": " + level_.name);
  return true;
}

bool EditorApp::open_file(const std::string& path, std::string& error) {
  EditorLevel loaded;
  if (!editor_load_level_file(root_, path, loaded, error)) return false;
  level_ = loaded;
  sync_save_path();
  has_save_target_ = editor_is_under_enhance(root_, save_path_);
  undo_stack_.clear();
  redo_stack_.clear();
  painting_ = false;
  scene_dirty_ = true;
  last_scene_error_.clear();
  name_edit_state_.cursor = int(level_.name.size());
  name_edit_state_.scroll = 0;
  set_status("Loaded " + editor_filename(path) + " (" +
             std::to_string(level_.cells.size()) + " cells)");
  return true;
}

void EditorApp::new_level() {
  level_ = editor_make_default_level();
  undo_stack_.clear();
  redo_stack_.clear();
  painting_ = false;
  scene_dirty_ = true;
  last_scene_error_.clear();
  sync_save_path();
  has_save_target_ = editor_is_under_enhance(root_, save_path_);
  name_edit_state_.cursor = int(level_.name.size());
  name_edit_state_.scroll = 0;
  set_status("New empty level");
}

void EditorApp::create_generated_level() {
  LevelGenerateOptions options;
  options.seed = create_seed_;
  options.fill_percent = create_fill_percent_;
  options.groups = create_groups_;
  GeneratedLevel generated = generate_level(options);

  new_level();
  level_.name = generated.name;
  level_.source = "generated:" + std::to_string(generated.seed);
  level_.background.kind = BackgroundKind::Original;
  level_.background.value = generated.background;
  int x = 0, y = 0, w = 0, h = 0;
  std::string rect_error;
  if (assets_.background_rect(generated.background, x, y, w, h, rect_error)) {
    level_.background.rect_x = x;
    level_.background.rect_y = y;
    level_.background.rect_w = w;
    level_.background.rect_h = h;
  }
  level_.music.kind = MusicKind::Original;
  level_.music.value = generated.music;
  level_.score = generated.score;
  level_.belt = generated.belt;
  level_.speed = generated.speed;
  level_.spacing = generated.spacing;
  level_.cells.clear();
  level_.cells.reserve(generated.cells.size());
  for (const GeneratedLevelCell& cell : generated.cells) {
    EditorCell editor_cell;
    editor_cell.group = cell.group;
    editor_cell.variant = cell.variant;
    editor_cell.x = cell.x;
    editor_cell.y = cell.y;
    level_.cells.push_back(editor_cell);
  }
  level_.file_path.clear();
  sync_save_path();
  has_save_target_ = editor_is_under_enhance(root_, save_path_);
  undo_stack_.clear();
  redo_stack_.clear();
  selected_group_ = 0;
  selected_variant_ = 0;
  scene_dirty_ = true;
  last_scene_error_.clear();
  name_edit_state_.cursor = int(level_.name.size());
  name_edit_state_.scroll = 0;
  modal_ = Modal::None;
  set_status("Created " + level_.name + " (" + std::to_string(level_.cells.size()) +
             " cells, " + std::to_string(generated.fill_percent) + "%, " +
             std::to_string(generated.group_count) + " groups)");
}

bool EditorApp::save_current(std::string& error) {
  if (!has_save_target_ || save_path_.empty() ||
      !editor_is_under_enhance(root_, save_path_)) {
    open_modal(Modal::SaveAs);
    return true;
  }
  return save_to(save_path_, error);
}

bool EditorApp::save_to(const std::string& path, std::string& error) {
  if (!editor_is_under_enhance(root_, path)) {
    error = "saves are restricted to the enhance/ folder";
    return false;
  }
  if (!editor_save_level_file(path, level_, error)) return false;
  save_path_ = path;
  has_save_target_ = true;
  set_status("Saved " + path);
  return true;
}

bool EditorApp::render_to_png(const std::string& path, int width, int height,
                              std::string& error) {
  try {
    width_ = std::max(1000, width);
    height_ = std::max(760, height);
    ui_.assign(size_t(width_) * height_ * 4, 0);
    render_ui();
    write_rgba_png(path, unsigned(width_), unsigned(height_), ui_);
    return true;
  } catch (const std::exception& e) {
    error = e.what();
    return false;
  }
}

void EditorApp::begin_edit() { push_undo(); }

void EditorApp::push_undo() {
  undo_stack_.push_back(level_.cells);
  if (undo_stack_.size() > 200) undo_stack_.erase(undo_stack_.begin());
  redo_stack_.clear();
}

void EditorApp::undo() {
  if (undo_stack_.empty()) return;
  redo_stack_.push_back(level_.cells);
  level_.cells = undo_stack_.back();
  undo_stack_.pop_back();
  scene_dirty_ = true;
  painting_ = false;
}

void EditorApp::redo() {
  if (redo_stack_.empty()) return;
  undo_stack_.push_back(level_.cells);
  level_.cells = redo_stack_.back();
  redo_stack_.pop_back();
  scene_dirty_ = true;
  painting_ = false;
}

void EditorApp::clear_cells() {
  begin_edit();
  level_.cells.clear();
  scene_dirty_ = true;
  painting_ = false;
}

void EditorApp::paint_at(int cell_x, int cell_y) {
  level_.cells.erase(
      std::remove_if(level_.cells.begin(), level_.cells.end(),
                     [&](const EditorCell& cell) {
                       return cell.x == cell_x && cell.y == cell_y;
                     }),
      level_.cells.end());
  EditorCell cell;
  cell.group = selected_group_;
  cell.variant = selected_variant_;
  cell.x = cell_x;
  cell.y = cell_y;
  level_.cells.push_back(cell);
  scene_dirty_ = true;
}

bool EditorApp::fill_at(int x, int y) {
  bool changed = false;
  for (EditorCell& cell : level_.cells) {
    const Image* image = assets_.outline(cell.group, cell.variant);
    int left = cell.x - (image ? image->origin_x : 0);
    int top = cell.y - (image ? image->origin_y : 0);
    int w = image ? image->width : 32;
    int h = image ? image->height : 32;
    if (x < left || y < top || x >= left + w || y >= top + h) continue;
    if (image &&
        image->pixels[size_t(y - top) * image->width + size_t(x - left)] == 255)
      continue;  // transparent parts of an outline do not capture fills
    if (cell.group != selected_group_) {
      cell.group = selected_group_;
      changed = true;
    }
  }
  if (changed) scene_dirty_ = true;
  return changed;
}

bool EditorApp::erase_at(int x, int y) {
  for (size_t i = level_.cells.size(); i-- > 0;) {
    const EditorCell& cell = level_.cells[i];
    const Image* image = assets_.outline(cell.group, cell.variant);
    int left = cell.x - (image ? image->origin_x : 0);
    int top = cell.y - (image ? image->origin_y : 0);
    int w = image ? image->width : 32;
    int h = image ? image->height : 32;
    if (x >= left && y >= top && x < left + w && y < top + h) {
      if (image &&
          image->pixels[size_t(y - top) * image->width + size_t(x - left)] == 255)
        continue;  // transparent parts of an outline do not capture erases
      level_.cells.erase(level_.cells.begin() + std::ptrdiff_t(i));
      scene_dirty_ = true;
      return true;
    }
  }
  return false;
}

void EditorApp::handle_events() {
  SDL_Event event;
  while (SDL_PollEvent(&event)) {
    switch (event.type) {
      case SDL_QUIT:
        running_ = false;
        break;
      case SDL_WINDOWEVENT:
        if (event.window.event == SDL_WINDOWEVENT_SIZE_CHANGED)
          resize(event.window.data1, event.window.data2);
        break;
      case SDL_MOUSEMOTION:
        mouse_x_ = event.motion.x;
        mouse_y_ = event.motion.y;
        break;
      case SDL_MOUSEBUTTONDOWN:
        mouse_x_ = event.button.x;
        mouse_y_ = event.button.y;
        if (event.button.button == SDL_BUTTON_LEFT) {
          mouse_down_ = true;
          mouse_pressed_ = true;
          name_edit_active_ = false;
          path_edit_active_ = false;
        } else if (event.button.button == SDL_BUTTON_RIGHT) {
          right_pressed_ = true;
        }
        break;
      case SDL_MOUSEBUTTONUP:
        if (event.button.button == SDL_BUTTON_LEFT) {
          mouse_down_ = false;
          painting_ = false;
          last_paint_x_ = last_paint_y_ = -1000000;
        }
        break;
      case SDL_MOUSEWHEEL:
        for (const ListHit& hit : last_list_hits_) {
          if (!point_in(hit.rect, mouse_x_, mouse_y_)) continue;
          int max_scroll = std::max(0, hit.item_count - hit.visible);
          int& scroll = list_scroll_[hit.id];
          scroll = std::max(0, std::min(max_scroll, scroll - event.wheel.y * 3));
        }
        break;
      case SDL_TEXTINPUT: {
        std::string text = event.text.text;
        std::string filtered;
        for (unsigned char c : text)
          if (c >= 32 && c < 127) filtered.push_back(char(c));
        if (path_edit_active_ && modal_ == Modal::SaveAs) {
          int& cursor = path_edit_state_.cursor;
          cursor = std::max(0, std::min(cursor, int(path_edit_.size())));
          size_t room = path_edit_.size() < 500 ? 500 - path_edit_.size() : 0;
          if (filtered.size() > room) filtered.resize(room);
          path_edit_.insert(size_t(cursor), filtered);
          cursor += int(filtered.size());
        } else if (name_edit_active_ && modal_ == Modal::None) {
          int& cursor = name_edit_state_.cursor;
          cursor = std::max(0, std::min(cursor, int(level_.name.size())));
          size_t room = level_.name.size() < 80 ? 80 - level_.name.size() : 0;
          if (filtered.size() > room) filtered.resize(room);
          std::string old_name = level_.name;
          level_.name.insert(size_t(cursor), filtered);
          cursor += int(filtered.size());
          name_changed(old_name);
        }
        break;
      }
      case SDL_KEYDOWN: {
        SDL_Keycode key = event.key.keysym.sym;
        bool ctrl = (event.key.keysym.mod & KMOD_CTRL) != 0;
        if (ctrl && key == SDLK_s) {
          std::string error;
          if (!save_current(error)) set_status(error, true);
          break;
        }
        if (path_edit_active_ && modal_ == Modal::SaveAs) {
          int& cursor = path_edit_state_.cursor;
          cursor = std::max(0, std::min(cursor, int(path_edit_.size())));
          if (key == SDLK_LEFT) {
            if (cursor > 0) --cursor;
            break;
          }
          if (key == SDLK_RIGHT) {
            if (cursor < int(path_edit_.size())) ++cursor;
            break;
          }
          if (key == SDLK_HOME) {
            cursor = 0;
            break;
          }
          if (key == SDLK_END) {
            cursor = int(path_edit_.size());
            break;
          }
          if (key == SDLK_BACKSPACE) {
            if (cursor > 0) {
              path_edit_.erase(size_t(cursor - 1), 1);
              --cursor;
            }
            break;
          }
          if (key == SDLK_DELETE) {
            if (cursor < int(path_edit_.size()))
              path_edit_.erase(size_t(cursor), 1);
            break;
          }
          if (key == SDLK_RETURN || key == SDLK_KP_ENTER) {
            std::string error;
            if (save_to(path_edit_, error))
              modal_ = Modal::None;
            else
              set_status(error, true);
            break;
          }
          if (key == SDLK_ESCAPE) {
            path_edit_active_ = false;
            break;
          }
        } else if (name_edit_active_ && modal_ == Modal::None) {
          int& cursor = name_edit_state_.cursor;
          cursor = std::max(0, std::min(cursor, int(level_.name.size())));
          if (key == SDLK_LEFT) {
            if (cursor > 0) --cursor;
            break;
          }
          if (key == SDLK_RIGHT) {
            if (cursor < int(level_.name.size())) ++cursor;
            break;
          }
          if (key == SDLK_HOME) {
            cursor = 0;
            break;
          }
          if (key == SDLK_END) {
            cursor = int(level_.name.size());
            break;
          }
          if (key == SDLK_BACKSPACE) {
            if (cursor > 0) {
              std::string old_name = level_.name;
              level_.name.erase(size_t(cursor - 1), 1);
              --cursor;
              name_changed(old_name);
            }
            break;
          }
          if (key == SDLK_DELETE) {
            if (cursor < int(level_.name.size())) {
              std::string old_name = level_.name;
              level_.name.erase(size_t(cursor), 1);
              name_changed(old_name);
            }
            break;
          }
          if (key == SDLK_RETURN || key == SDLK_KP_ENTER || key == SDLK_ESCAPE) {
            name_edit_active_ = false;
            break;
          }
        }
        if (key == SDLK_ESCAPE && modal_ != Modal::None) {
          modal_ = Modal::None;
          break;
        }
        if (modal_ != Modal::None) break;
        if (ctrl && key == SDLK_z) {
          undo();
        } else if (ctrl && key == SDLK_y) {
          redo();
        } else if (key == SDLK_d || key == SDLK_1) {
          tool_ = Tool::Draw;
        } else if (key == SDLK_f || key == SDLK_3) {
          tool_ = Tool::Fill;
        } else if (key == SDLK_e || key == SDLK_2) {
          tool_ = Tool::Erase;
        } else if (key == SDLK_g) {
          show_grid_ = !show_grid_;
        } else if (key == SDLK_c) {
          show_groups_ = !show_groups_;
        } else if (key == SDLK_F1) {
          open_modal(Modal::Help);
        }
        break;
      }
      default:
        break;
    }
  }
}

void EditorApp::reset_frame_input() {
  mouse_pressed_ = false;
  right_pressed_ = false;
  ui_click_consumed_ = false;
}

int EditorApp::run() {
  if (!window_ || !renderer_ || !texture_) return 1;
  while (running_) {
    handle_events();
    if (!running_) break;
    render_ui();
    SDL_UpdateTexture(texture_, nullptr, ui_.data(), width_ * 4);
    SDL_RenderClear(renderer_);
    SDL_RenderCopy(renderer_, texture_, nullptr, nullptr);
    SDL_RenderPresent(renderer_);
    reset_frame_input();
  }
  return 0;
}
