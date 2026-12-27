#include "editor_assets.h"
#include "background_image.h"

#include <algorithm>
#include <cctype>
#include <csetjmp>
#include <cstdio>
#include <cstring>
#include <png.h>
#include <sstream>
#include <stdexcept>

namespace {
constexpr int kCanvasWidth = 640;
constexpr int kCanvasHeight = 400;

void fill_rgba(RgbaImage& image, uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
  for (size_t i = 0; i < image.pixels.size(); i += 4) {
    image.pixels[i] = r;
    image.pixels[i + 1] = g;
    image.pixels[i + 2] = b;
    image.pixels[i + 3] = a;
  }
}

void blend_pixel(RgbaImage& image, int x, int y, const uint8_t* src, int alpha) {
  if (x < 0 || y < 0 || x >= image.width || y >= image.height) return;
  if (alpha >= 255) {
    size_t at = (size_t(y) * image.width + x) * 4;
    image.pixels[at] = src[0];
    image.pixels[at + 1] = src[1];
    image.pixels[at + 2] = src[2];
    image.pixels[at + 3] = 255;
    return;
  }
  if (alpha <= 0) return;
  size_t at = (size_t(y) * image.width + x) * 4;
  for (int c = 0; c < 3; ++c) {
    int dst = image.pixels[at + c];
    image.pixels[at + c] = uint8_t((int(src[c]) * alpha + dst * (255 - alpha)) / 255);
  }
  image.pixels[at + 3] = 255;
}

void blit_indexed(RgbaImage& image, const Image& source,
                  const std::array<std::array<uint8_t, 3>, 256>& palette, int dest_x,
                  int dest_y, int transparent_key, int alpha = 255) {
  for (int sy = 0; sy < source.height; ++sy) {
    for (int sx = 0; sx < source.width; ++sx) {
      uint8_t index = source.pixels[size_t(sy) * source.width + sx];
      if (transparent_key >= 0 && index == uint8_t(transparent_key)) continue;
      const auto& color = palette[index];
      uint8_t rgba[4] = {color[0], color[1], color[2], 255};
      blend_pixel(image, dest_x + sx, dest_y + sy, rgba, alpha);
    }
  }
}

Image find_background_band(const std::string& root, const std::string& member) {
  for (unsigned archive = 0; archive < 16; ++archive) {
    std::ostringstream path;
    path << "GL00_CEP.";
    path.width(3);
    path.fill('0');
    path << archive;
    try {
      return CepBundle(Archive(editor_join(root, path.str())).load(member)).image("1");
    } catch (const std::runtime_error&) {
      // The member can live in any of the CEP archives.
    }
  }
  throw std::runtime_error("missing background " + member);
}

std::string lower_extension(const std::string& path) {
  std::string name = editor_filename(path);
  size_t dot = name.find_last_of('.');
  if (dot == std::string::npos) return std::string();
  std::string ext = name.substr(dot);
  std::transform(ext.begin(), ext.end(), ext.begin(),
                 [](unsigned char c) { return char(std::tolower(c)); });
  return ext;
}
}  // namespace

bool load_png_rgba(const std::string& path, RgbaImage& out, std::string& error) {
  FILE* file = std::fopen(path.c_str(), "rb");
  if (!file) {
    error = "cannot open PNG " + path;
    return false;
  }
  png_structp png = png_create_read_struct(PNG_LIBPNG_VER_STRING, nullptr, nullptr, nullptr);
  if (!png) {
    std::fclose(file);
    error = "cannot create PNG reader";
    return false;
  }
  png_infop info = png_create_info_struct(png);
  if (!info) {
    png_destroy_read_struct(&png, nullptr, nullptr);
    std::fclose(file);
    error = "cannot create PNG info";
    return false;
  }
  if (setjmp(png_jmpbuf(png))) {
    png_destroy_read_struct(&png, &info, nullptr);
    std::fclose(file);
    error = "libpng failed reading " + path;
    return false;
  }
  png_init_io(png, file);
  png_read_info(png, info);
  png_uint_32 width = 0, height = 0;
  int bit_depth = 0, color_type = 0, interlace = 0;
  png_get_IHDR(png, info, &width, &height, &bit_depth, &color_type, &interlace,
               nullptr, nullptr);
  if (width == 0 || height == 0 || width > 16384 || height > 16384) {
    png_destroy_read_struct(&png, &info, nullptr);
    std::fclose(file);
    error = "unsupported PNG dimensions in " + path;
    return false;
  }
  bool has_alpha = (color_type & PNG_COLOR_MASK_ALPHA) != 0 ||
                   png_get_valid(png, info, PNG_INFO_tRNS) != 0;
  if (bit_depth == 16) png_set_strip_16(png);
  if (color_type == PNG_COLOR_TYPE_PALETTE) png_set_palette_to_rgb(png);
  if (color_type == PNG_COLOR_TYPE_GRAY && bit_depth < 8)
    png_set_expand_gray_1_2_4_to_8(png);
  if (png_get_valid(png, info, PNG_INFO_tRNS)) png_set_tRNS_to_alpha(png);
  if (color_type == PNG_COLOR_TYPE_GRAY || color_type == PNG_COLOR_TYPE_GRAY_ALPHA)
    png_set_gray_to_rgb(png);
  if (!has_alpha) png_set_filler(png, 0xff, PNG_FILLER_AFTER);
  png_set_interlace_handling(png);
  png_read_update_info(png, info);

  if (png_get_channels(png, info) != 4) {
    png_destroy_read_struct(&png, &info, nullptr);
    std::fclose(file);
    error = "cannot convert PNG to RGBA: " + path;
    return false;
  }
  size_t row_bytes = png_get_rowbytes(png, info);
  out.width = int(width);
  out.height = int(height);
  out.pixels.resize(size_t(width) * height * 4);
  std::vector<png_bytep> rows(height);
  for (png_uint_32 y = 0; y < height; ++y)
    rows[y] = out.pixels.data() + size_t(y) * row_bytes;
  png_read_image(png, rows.data());
  png_read_end(png, nullptr);
  png_destroy_read_struct(&png, &info, nullptr);
  std::fclose(file);
  if (row_bytes != size_t(width) * 4) {
    error = "unexpected PNG row size in " + path;
    return false;
  }
  return true;
}

bool EditorAssets::load(std::string& error) {
  try {
    palette = load_palette(Archive(editor_join(root, "GL00_PAL.000")), "GAME.PAL");
    art = load_puzzle_art(root);
    font.reset(new BitmapFont(load_dcl_file(editor_join(root, "NTOPAZ11.FNP"))));
  } catch (const std::exception& e) {
    error = std::string("cannot load editor assets: ") + e.what();
    return false;
  }
  return true;
}

const Image* EditorAssets::outline(int group, int variant) const {
  if (group < 0 || group > 5 || variant < 0 || variant > 4) return nullptr;
  return &art.outlines[size_t(group) * 5 + size_t(variant)];
}

const PuzzleBackground* EditorAssets::original_background(const std::string& setup,
                                                          std::string& error) {
  auto found = background_cache_.find(setup);
  if (found != background_cache_.end()) return &found->second;
  try {
    LevelDefinition definition;
    definition.graphics_setup = setup;
    std::array<Image, 3> bands;
    for (unsigned i = 0; i < 3; ++i)
      bands[i] = find_background_band(root, definition.background_members()[i]);
    // The editor deliberately shows the level scenery without the game's
    // BORDER frame.  Index 255 is transparent, so holes stay at the plain
    // canvas colour instead of being filled with border pixels.
    std::vector<uint8_t> backing(size_t(kCanvasWidth) * kCanvasHeight, 255);
    PuzzleBackground picture =
        compose_level_background_picture(bands, backing, palette);
    auto inserted = background_cache_.insert(std::make_pair(setup, picture));
    return &inserted.first->second;
  } catch (const std::exception& e) {
    error = "cannot load original background " + setup + ": " + e.what();
    return nullptr;
  }
}

bool EditorAssets::background_rect(const std::string& setup, int& x, int& y, int& w,
                                   int& h, std::string& error) {
  const PuzzleBackground* picture = original_background(setup, error);
  if (!picture) return false;
  x = picture->origin_x;
  y = picture->origin_y;
  w = picture->width;
  h = picture->height;
  return true;
}

const BackgroundImage* EditorAssets::enhanced_image(const std::string& value, int target_w,
                                                    int target_h, std::string& error) {
  std::string key = value + "|" + std::to_string(target_w) + "x" + std::to_string(target_h);
  auto found = image_cache_.find(key);
  if (found != image_cache_.end()) return &found->second;

  std::string path = editor_root_relative_path(root, value);
  std::string ext = lower_extension(path);
  try {
    BackgroundImage image;
    if (ext == ".jpg" || ext == ".jpeg") {
      image = load_background_jpeg(path, target_w, target_h);
    } else if (ext == ".png") {
      RgbaImage png;
      std::string png_error;
      if (!load_png_rgba(path, png, png_error)) {
        error = png_error;
        return nullptr;
      }
      image.width = png.width;
      image.height = png.height;
      image.rgba.swap(png.pixels);
      image.crop = centered_background_crop(image.width, image.height, target_w, target_h);
    } else if (ext == ".mp4") {
      error = "MP4 background preview is not available in the editor: " + value;
      return nullptr;
    } else {
      error = "unsupported enhanced background format: " + value;
      return nullptr;
    }
    auto inserted = image_cache_.insert(std::make_pair(key, image));
    return &inserted.first->second;
  } catch (const std::exception& e) {
    error = "cannot load enhanced background " + value + ": " + e.what();
    return nullptr;
  }
}

bool EditorAssets::make_scene(const EditorLevel& level, RgbaImage& out,
                              std::string& error) {
  out.width = kCanvasWidth;
  out.height = kCanvasHeight;
  out.pixels.assign(size_t(kCanvasWidth) * kCanvasHeight * 4, 0);
  fill_rgba(out, 12, 13, 16, 255);
  error.clear();

  const EditorBackground& background = level.background;
  if (background.kind == BackgroundKind::Original) {
    std::string background_error;
    const PuzzleBackground* picture = original_background(background.value, background_error);
    if (picture) {
      Image picture_image;
      picture_image.width = picture->width;
      picture_image.height = picture->height;
      picture_image.pixels = picture->indexed_pixels;
      blit_indexed(out, picture_image, picture->palette, background.rect_x,
                   background.rect_y, 255);
    } else if (error.empty()) {
      error = background_error;
    }
  } else if (background.kind == BackgroundKind::Enhanced) {
    std::string image_error;
    const BackgroundImage* image =
        enhanced_image(background.value, background.rect_w, background.rect_h, image_error);
    if (image) {
      int target_x = background.rect_x;
      int target_y = background.rect_y;
      int target_w = background.rect_w;
      int target_h = background.rect_h;
      for (int dy = 0; dy < target_h; ++dy) {
        int sy = image->crop.y + int((int64_t(dy) * image->crop.height) / target_h);
        for (int dx = 0; dx < target_w; ++dx) {
          int sx = image->crop.x + int((int64_t(dx) * image->crop.width) / target_w);
          if (sx < 0 || sy < 0 || sx >= image->width || sy >= image->height) continue;
          size_t at = (size_t(sy) * image->width + sx) * 4;
          blend_pixel(out, target_x + dx, target_y + dy, &image->rgba[at],
                      image->rgba[at + 3]);
        }
      }
    } else if (error.empty()) {
      error = image_error;
    }
  }

  for (const EditorCell& cell : level.cells) {
    const Image* image = outline(cell.group, cell.variant);
    if (!image) continue;
    blit_indexed(out, *image, palette, cell.x - image->origin_x,
                 cell.y - image->origin_y, 255);
  }
  return true;
}
