#pragma once
#include "background_image.h"
#include "editor_level.h"
#include "gameplay_ui.h"
#include "puzzle_assets.h"
#include "puzzle_background.h"
#include "resources.h"

#include <array>
#include <map>
#include <memory>
#include <string>
#include <vector>

struct RgbaImage {
  int width = 0;
  int height = 0;
  std::vector<uint8_t> pixels;  // RGBA, row-major
};

struct EditorAssets {
  std::string root;
  std::array<std::array<uint8_t, 3>, 256> palette{};
  PuzzleArt art;
  std::unique_ptr<BitmapFont> font;

  bool load(std::string& error);
  bool make_scene(const EditorLevel& level, RgbaImage& out, std::string& error);
  bool background_rect(const std::string& setup, int& x, int& y, int& w, int& h,
                       std::string& error);
  const Image* outline(int group, int variant) const;

private:
  std::map<std::string, PuzzleBackground> background_cache_;
  std::map<std::string, BackgroundImage> image_cache_;

  const PuzzleBackground* original_background(const std::string& setup,
                                              std::string& error);
  const BackgroundImage* enhanced_image(const std::string& value, int target_w,
                                       int target_h, std::string& error);
};

bool load_png_rgba(const std::string& path, RgbaImage& out, std::string& error);
