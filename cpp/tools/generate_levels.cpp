// Generate custom Origamo levels from Primer Octicons SVG files.
//
// Usage: generate_levels <octicons-icons-dir> <output-levels-dir> [icon ...]
//
// Each icon is rendered at a high resolution, fitted into the 14x9 cell
// playfield (14,10 .. 461,297), and quantized to the game's five outline tile
// shapes: a full 32x32 square plus the four 32x32 right triangles.  The tile
// variant per cell is chosen by minimizing the silhouette error, with a small
// bias that keeps thin strokes visible and snaps flat edges to whole cells
// instead of creating saw-tooth diagonal boundaries.
//
// The optional icon arguments select by base name (bookmark) or by file name
// (bookmark-24.svg).  Without them every SVG is converted.  --prefix adds a
// prefix to the generated file names and --preview-dir writes PPM masks for
// inspecting the quantization.
//
// Connected components of the quantized silhouette become colour groups (up to
// six), matching how original levels partition their target shapes.

#define NANOSVG_IMPLEMENTATION
#define NANOSVGRAST_IMPLEMENTATION
#include "nanosvg.h"
#include "nanosvgrast.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef _WIN32
#include <windows.h>
#else
#include <dirent.h>
#include <sys/stat.h>
#endif

namespace {

const int kCellPixels = 32;
const int kGridOriginX = 14;
const int kGridOriginY = 10;
const int kDefaultMaxCols = 14;
const int kDefaultMaxRows = 9;
int g_max_cols = kDefaultMaxCols;
int g_max_rows = kDefaultMaxRows;

// Pixels per cell used while rasterizing the SVG.  One cell ends up exactly
// 32x32 samples, which also matches the outline tile masks.
const int kSamplesPerCell = 32;

// Grow the source silhouette by a couple of samples before quantizing.  The
// Octicons strokes are about half a cell wide once scaled to nine cells; a
// tiny outward bias keeps them from disappearing when a stroke straddles a
// cell boundary.
const int kDilatePixels = 2;

// Leave this many pixels of slack so the icon can be shifted by a fraction of
// a cell.  A better phase keeps a one-cell stroke inside one cell instead of
// splitting it across two neighbouring cells (which would double its width).
const int kPhaseSlackPixels = 14;
const int kPhaseStep = 1;

// Per-cell classification thresholds, in fractions of a cell.
const double kEmptyCoverage = 0.06;
const double kFullCoverage = 0.94;
const double kKeepCoverage = 0.22;
const double kTrianglePenalty = 0.045;
const double kTriangleImprovement = 0.025;
// A triangle is only used when the ink in the cell is genuinely diagonal.
// Horizontal/vertical strokes are kept as whole cells; otherwise a thin
// horizontal band can be mistaken for a row of alternating triangles.
const double kDiagonalCorrelation = 0.28;

struct Cell {
  int x;       // grid column
  int y;       // grid row
  int group;   // 0..5
  int variant; // 0 square, 1..4 triangles
};

std::string join(const std::string& a, const std::string& b) {
  return a + (a.empty() || a.back() == '/' || a.back() == '\\' ? "" : "/") + b;
}

std::string to_lower(std::string s) {
  std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return char(std::tolower(c)); });
  return s;
}

bool ends_with_ci(const std::string& s, const std::string& suffix) {
  if (s.size() < suffix.size()) return false;
  return to_lower(s.substr(s.size() - suffix.size())) == to_lower(suffix);
}

std::vector<std::string> list_svg_files(const std::string& dir) {
  std::vector<std::string> out;
#ifdef _WIN32
  WIN32_FIND_DATAA data;
  HANDLE h = FindFirstFileA((dir + "\\*").c_str(), &data);
  if (h == INVALID_HANDLE_VALUE) return out;
  do {
    std::string name = data.cFileName;
    if (name == "." || name == "..") continue;
    if ((data.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0) continue;
    if (ends_with_ci(name, ".svg")) out.push_back(name);
  } while (FindNextFileA(h, &data));
  FindClose(h);
#else
  DIR* d = opendir(dir.c_str());
  if (!d) return out;
  while (dirent* e = readdir(d)) {
    std::string name = e->d_name;
    if (name == "." || name == "..") continue;
    std::string path = join(dir, name);
    struct stat st;
    if (stat(path.c_str(), &st) == 0 && S_ISREG(st.st_mode) && ends_with_ci(name, ".svg"))
      out.push_back(name);
  }
  closedir(d);
#endif
  std::sort(out.begin(), out.end());
  return out;
}

std::string read_text(const std::string& path) {
  std::ifstream f(path, std::ios::binary);
  if (!f) throw std::runtime_error("cannot open " + path);
  return std::string((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
}

// icon-24.svg -> icon, icon-16.svg -> icon, icon-12.svg -> icon
std::string icon_base_name(const std::string& filename) {
  std::string s = filename;
  if (ends_with_ci(s, ".svg")) s = s.substr(0, s.size() - 4);
  if (s.size() > 3 && s[s.size() - 3] == '-') {
    std::string size = s.substr(s.size() - 2);
    if (size == "12" || size == "16" || size == "24") s = s.substr(0, s.size() - 3);
  }
  return s;
}

int icon_size_hint(const std::string& filename) {
  std::string s = to_lower(filename);
  if (ends_with_ci(s, "-24.svg")) return 24;
  if (ends_with_ci(s, "-16.svg")) return 16;
  if (ends_with_ci(s, "-12.svg")) return 12;
  return 0;
}

std::string title_case(const std::string& s) {
  std::string out;
  bool up = true;
  for (char ch : s) {
    if (ch == '-' || ch == '_') {
      out.push_back(' ');
      up = true;
    } else if (up) {
      out.push_back(char(std::toupper((unsigned char)ch)));
      up = false;
    } else {
      out.push_back(ch);
    }
  }
  return out;
}

// The five outline shapes as measured from OUTLINES.CEP:
//   0 = full square, 1 = south-east triangle, 2 = south-west triangle,
//   3 = north-west triangle, 4 = north-east triangle.
bool tile_mask(int variant, int x, int y) {
  switch (variant) {
    case 0: return true;
    case 1: return x + y >= kCellPixels - 1;
    case 2: return y >= x;
    case 3: return x + y <= kCellPixels - 1;
    case 4: return x >= y;
    default: return false;
  }
}

struct Raster {
  int grid_w = 0;
  int grid_h = 0;
  int width = 0;
  int height = 0;
  // Slack around the fitted drawing, in samples.  The quantizer may shift its
  // window by this much to align the drawing to whole cells.
  int slack_x = 0;
  int slack_y = 0;
  std::vector<float> alpha;
};

Raster rasterize_icon(const std::string& path) {
  std::string svg = read_text(path);
  std::vector<char> buf(svg.begin(), svg.end());
  buf.push_back('\0');
  NSVGimage* image = nsvgParse(buf.data(), "px", 96.0f);
  if (!image) throw std::runtime_error("cannot parse " + path);
  if (!image->shapes) { nsvgDelete(image); throw std::runtime_error("no shapes in " + path); }

  float bx0 = 1e30f, by0 = 1e30f, bx1 = -1e30f, by1 = -1e30f;
  for (NSVGshape* shape = image->shapes; shape; shape = shape->next) {
    if (!(shape->flags & NSVG_FLAGS_VISIBLE)) continue;
    bx0 = std::min(bx0, shape->bounds[0]);
    by0 = std::min(by0, shape->bounds[1]);
    bx1 = std::max(bx1, shape->bounds[2]);
    by1 = std::max(by1, shape->bounds[3]);
  }
  float bw = bx1 - bx0;
  float bh = by1 - by0;
  if (!(bw > 0.0f) || !(bh > 0.0f)) { nsvgDelete(image); throw std::runtime_error("empty bounds in " + path); }

  const double avail_w = double(g_max_cols) * kCellPixels;
  const double avail_h = double(g_max_rows) * kCellPixels;
  double scale = std::min(avail_w / bw, avail_h / bh);

  Raster out;
  out.grid_w = std::max(1, std::min(g_max_cols, int(std::ceil(bw * scale / kCellPixels - 1e-6))));
  out.grid_h = std::max(1, std::min(g_max_rows, int(std::ceil(bh * scale / kCellPixels - 1e-6))));

  // Reserve a little room inside the grid for phase alignment.  The loss in
  // resolution is small and the gain from keeping strokes on whole cells is
  // usually much larger.
  const double max_draw_w = std::max(1.0, out.grid_w * double(kCellPixels) - kPhaseSlackPixels);
  const double max_draw_h = std::max(1.0, out.grid_h * double(kCellPixels) - kPhaseSlackPixels);
  scale = std::min(scale, std::min(max_draw_w / bw, max_draw_h / bh));

  out.width = (out.grid_w + 2) * kSamplesPerCell;
  out.height = (out.grid_h + 2) * kSamplesPerCell;
  out.alpha.assign(size_t(out.width) * out.height, 0.0f);

  const double draw_w = bw * scale;
  const double draw_h = bh * scale;
  out.slack_x = std::max(0, int(std::floor(out.grid_w * double(kCellPixels) - draw_w)));
  out.slack_y = std::max(0, int(std::floor(out.grid_h * double(kCellPixels) - draw_h)));
  const double tx = (out.width - draw_w) * 0.5 - bx0 * scale;
  const double ty = (out.height - draw_h) * 0.5 - by0 * scale;

  NSVGrasterizer* rast = nsvgCreateRasterizer();
  if (!rast) { nsvgDelete(image); throw std::runtime_error("no rasterizer"); }
  std::vector<unsigned char> rgba(size_t(out.width) * out.height * 4, 0);
  nsvgRasterize(rast, image, float(tx), float(ty), float(scale), rgba.data(),
                out.width, out.height, out.width * 4);
  nsvgDeleteRasterizer(rast);
  nsvgDelete(image);

  for (size_t i = 0; i < out.alpha.size(); ++i)
    out.alpha[i] = float(rgba[i * 4 + 3]) / 255.0f;

  if (kDilatePixels > 0) {
    std::vector<float> grown(out.alpha.size(), 0.0f);
    const int r = kDilatePixels;
    for (int y = 0; y < out.height; ++y) {
      for (int x = 0; x < out.width; ++x) {
        float value = 0.0f;
        for (int dy = -r; dy <= r; ++dy) {
          int sy = y + dy;
          if (sy < 0 || sy >= out.height) continue;
          for (int dx = -r; dx <= r; ++dx) {
            int sx = x + dx;
            if (sx < 0 || sx >= out.width) continue;
            value = std::max(value, out.alpha[size_t(sy) * out.width + sx]);
          }
        }
        grown[size_t(y) * out.width + x] = value;
      }
    }
    out.alpha.swap(grown);
  }
  return out;
}

int choose_variant(const Raster& raster, int origin_x, int origin_y,
                   int cell_x, int cell_y, double* out_coverage, double* out_error) {
  const int px = origin_x + cell_x * kSamplesPerCell;
  const int py = origin_y + cell_y * kSamplesPerCell;
  double coverage = 0.0;
  double error_empty = 0.0;
  double error_full = 0.0;
  double triangle_error[5] = {0.0, 0.0, 0.0, 0.0, 0.0};
  double sum_x = 0.0, sum_y = 0.0;
  double sum_xx = 0.0, sum_yy = 0.0, sum_xy = 0.0;

  for (int y = 0; y < kSamplesPerCell; ++y) {
    for (int x = 0; x < kSamplesPerCell; ++x) {
      double a = raster.alpha[size_t(py + y) * raster.width + px + x];
      double inverted = 1.0 - a;
      coverage += a;
      error_empty += a;
      error_full += inverted;
      for (int v = 1; v <= 4; ++v)
        triangle_error[v] += tile_mask(v, x, y) ? inverted : a;
      sum_x += a * x;
      sum_y += a * y;
      sum_xx += a * x * x;
      sum_yy += a * y * y;
      sum_xy += a * x * y;
    }
  }
  const double total = double(kSamplesPerCell) * kSamplesPerCell;
  coverage /= total;
  double correlation = 0.0;
  if (coverage > 1e-6) {
    double mean_x = sum_x / (coverage * total);
    double mean_y = sum_y / (coverage * total);
    double var_x = sum_xx / (coverage * total) - mean_x * mean_x;
    double var_y = sum_yy / (coverage * total) - mean_y * mean_y;
    double cov_xy = sum_xy / (coverage * total) - mean_x * mean_y;
    double denom = std::sqrt(std::max(0.0, var_x * var_y));
    if (denom > 1e-9) correlation = cov_xy / denom;
  }
  const bool diagonal_ink = std::fabs(correlation) >= kDiagonalCorrelation;

  if (out_coverage) *out_coverage = coverage;

  int best_triangle = -1;
  double best_triangle_error = 1e30;
  for (int v = 1; v <= 4; ++v) {
    if (triangle_error[v] < best_triangle_error) {
      best_triangle_error = triangle_error[v];
      best_triangle = v;
    }
  }

  int choice = -1;
  double choice_error = error_empty;
  if (coverage < kEmptyCoverage) {
    choice = -1;
    choice_error = error_empty;
  } else if (coverage > kFullCoverage) {
    choice = 0;
    choice_error = error_full;
  } else {
    const double flat_error = std::min(error_empty, error_full);
    const bool diagonal = diagonal_ink && best_triangle >= 0 &&
        best_triangle_error + kTrianglePenalty * total <
            flat_error - kTriangleImprovement * total;
    if (diagonal && coverage >= kKeepCoverage) {
      choice = best_triangle;
      choice_error = best_triangle_error + kTrianglePenalty * total;
    } else if (coverage >= kKeepCoverage) {
      // Flat edges are better represented by whole cells than by saw-tooth
      // diagonals.  Keep sparse cells filled only when they carry a stroke.
      choice = 0;
      choice_error = error_full;
    }
  }
  if (out_error) *out_error = choice_error;
  return choice;
}

std::vector<int> choose_variants(const Raster& raster, int origin_x, int origin_y,
                                 double* out_error = nullptr) {
  std::vector<int> variant(size_t(raster.grid_w) * raster.grid_h, -1);
  double total_error = 0.0;
  for (int y = 0; y < raster.grid_h; ++y) {
    for (int x = 0; x < raster.grid_w; ++x) {
      double error = 0.0;
      int v = choose_variant(raster, origin_x, origin_y, x, y, nullptr, &error);
      variant[size_t(y) * raster.grid_w + x] = v;
      total_error += error;
    }
  }
  if (out_error) *out_error = total_error;
  return variant;
}

std::vector<Cell> build_cells(const Raster& raster, const std::vector<int>& variant) {
  std::vector<Cell> cells;

  // Connected components (4-neighbourhood) of the non-empty cells.  Largest
  // components become distinct colour groups; any remainder joins group 5.
  std::vector<int> label(size_t(raster.grid_w) * raster.grid_h, -1);
  std::vector<std::vector<std::pair<int,int>>> components;
  const int dx[4] = {1, -1, 0, 0};
  const int dy[4] = {0, 0, 1, -1};
  for (int y = 0; y < raster.grid_h; ++y) {
    for (int x = 0; x < raster.grid_w; ++x) {
      int idx = y * raster.grid_w + x;
      if (variant[size_t(idx)] < 0 || label[size_t(idx)] >= 0) continue;
      std::vector<std::pair<int,int>> comp;
      std::vector<std::pair<int,int>> stack = {{x, y}};
      label[size_t(idx)] = int(components.size());
      while (!stack.empty()) {
        auto p = stack.back(); stack.pop_back();
        comp.push_back(p);
        for (int dir = 0; dir < 4; ++dir) {
          int nx = p.first + dx[dir], ny = p.second + dy[dir];
          if (nx < 0 || nx >= raster.grid_w || ny < 0 || ny >= raster.grid_h) continue;
          int nidx = ny * raster.grid_w + nx;
          if (variant[size_t(nidx)] < 0 || label[size_t(nidx)] >= 0) continue;
          label[size_t(nidx)] = int(components.size());
          stack.push_back({nx, ny});
        }
      }
      components.push_back(std::move(comp));
    }
  }

  if (components.empty()) return cells;

  std::vector<int> order(components.size());
  for (size_t i = 0; i < order.size(); ++i) order[i] = int(i);
  std::sort(order.begin(), order.end(), [&](int a, int b) {
    return components[size_t(a)].size() > components[size_t(b)].size();
  });

  std::vector<int> group_for_label(components.size(), 5);
  for (size_t rank = 0; rank < order.size(); ++rank) {
    int label = order[rank];
    // Tiny disconnected specks look like noise in a different pattern; let
    // them share the largest component's pattern.  Larger separate details
    // (a check mark, an archive slot) keep their own group.
    if (components[size_t(label)].size() < 3)
      group_for_label[size_t(label)] = 0;
    else
      group_for_label[size_t(label)] = rank < 5 ? int(rank) : 5;
  }

  for (int y = 0; y < raster.grid_h; ++y) {
    for (int x = 0; x < raster.grid_w; ++x) {
      int idx = y * raster.grid_w + x;
      int v = variant[size_t(idx)];
      if (v < 0) continue;
      cells.push_back({x, y, group_for_label[size_t(label[size_t(idx)])], v});
    }
  }
  return cells;
}

const char* kBackgrounds[] = {
  "buddha2", "demon2", "dragon2", "elep2", "fish2", "brain2", "viper2",
  "lung2", "pyr2", "elcas2", "eyes2", "heart2", "sha2", "cs7b", "cs5b",
  "cs6b", "tod2", "tol2", "sis2", "for2", "sphynx2", "drag4", "sheba2",
  "story2", "mummy2", "know2", "ignore2", "elron2", "totem2", "out2"
};

const char* kMusic[] = {
  "ORIGAM4.XMI", "ORIGAM5.XMI", "ORIGAM6.XMI", "ORIGAM7.XMI",
  "ORIGAM8.XMI", "ORIGAM9.XMI", "ORIGAM10.XMI", "ORIGAM12.XMI"
};

size_t stable_index(const std::string& text, size_t count) {
  size_t h = 2166136261u;
  for (unsigned char c : text) {
    h ^= c;
    h *= 16777619u;
  }
  return h % count;
}

bool matches_filter(const std::string& file, const std::string& base, const std::string& filter) {
  std::string f = to_lower(filter);
  bool has_svg = ends_with_ci(f, ".svg");
  std::string stem = has_svg ? f.substr(0, f.size() - 4) : f;
  // A filter with an explicit size (bookmark-16) selects that exact drawing
  // rather than the paired base name.
  if (icon_size_hint(stem + ".svg") != 0)
    return to_lower(file) == stem + ".svg";
  std::string base_filter = icon_base_name(stem);
  return to_lower(file) == stem + ".svg" || to_lower(base) == to_lower(base_filter);
}

void write_ppm(const std::string& path, int width, int height,
               const std::vector<unsigned char>& rgb) {
  std::ofstream out(path, std::ios::binary | std::ios::trunc);
  if (!out) throw std::runtime_error("cannot write " + path);
  out << "P6\n" << width << " " << height << "\n255\n";
  out.write(reinterpret_cast<const char*>(rgb.data()), std::streamsize(rgb.size()));
  if (!out) throw std::runtime_error("write failed " + path);
}

void write_previews(const std::string& dir, const std::string& base, const Raster& raster,
                    int origin_x, int origin_y, const std::vector<int>& variant) {
  const int width = raster.grid_w * kSamplesPerCell;
  const int height = raster.grid_h * kSamplesPerCell;
  std::vector<unsigned char> target(size_t(width) * height * 3, 0);
  std::vector<unsigned char> quantized(size_t(width) * height * 3, 0);
  for (int y = 0; y < height; ++y) {
    for (int x = 0; x < width; ++x) {
      size_t at = (size_t(y) * width + x) * 3;
      float a = raster.alpha[size_t(origin_y + y) * raster.width + origin_x + x];
      unsigned char t = (unsigned char)std::min(255.0f, std::max(0.0f, a * 255.0f));
      target[at] = target[at + 1] = target[at + 2] = t;
      int cx = x / kSamplesPerCell, cy = y / kSamplesPerCell;
      int v = variant[size_t(cy) * raster.grid_w + cx];
      bool m = v >= 0 && tile_mask(v, x % kSamplesPerCell, y % kSamplesPerCell);
      unsigned char q = m ? 235 : 24;
      quantized[at] = quantized[at + 1] = quantized[at + 2] = q;
    }
  }
  write_ppm(join(dir, base + "-target.ppm"), width, height, target);
  write_ppm(join(dir, base + "-quantized.ppm"), width, height, quantized);
}

bool choose_phase(const Raster& raster, int* out_x, int* out_y) {
  const int base_x = kSamplesPerCell;
  const int base_y = kSamplesPerCell;
  const int limit_x = std::max(0, raster.slack_x / 2);
  const int limit_y = std::max(0, raster.slack_y / 2);

  double best_error = 1e300;
  int best_x = base_x;
  int best_y = base_y;
  for (int dy = -limit_y; dy <= limit_y; dy += kPhaseStep) {
    for (int dx = -limit_x; dx <= limit_x; dx += kPhaseStep) {
      double error = 0.0;
      (void)choose_variants(raster, base_x + dx, base_y + dy, &error);
      if (error < best_error) {
        best_error = error;
        best_x = base_x + dx;
        best_y = base_y + dy;
      }
    }
  }
  *out_x = best_x;
  *out_y = best_y;
  return true;
}

void usage(const char* argv0) {
  std::cerr << "Usage: " << (argv0 ? argv0 : "generate_levels")
            << " <octicons-icons-dir> <output-levels-dir> [options] [icon ...]\n"
            << "  icon may be a base name (bookmark) or an SVG file name (bookmark-24.svg).\n"
            << "  --preview-dir DIR  write target and quantized PPM masks for inspection.\n"
            << "  --prefix TEXT      prepend TEXT to the generated level file names.\n"
            << "  --max-cols N       fit inside N columns (default 14; cells stay centred).\n"
            << "  --max-rows N       fit inside N rows (default 9; cells stay centred).\n";
}

} // namespace

int main(int argc, char** argv) {
  if (argc < 3) { usage(argc > 0 ? argv[0] : nullptr); return 2; }
  std::string icons_dir = argv[1];
  std::string out_dir = argv[2];
  std::vector<std::string> filters;
  std::string preview_dir;
  std::string output_prefix;
  for (int i = 3; i < argc; ++i) {
    std::string arg = argv[i];
    if (arg == "--preview-dir") {
      if (++i >= argc) { usage(argv[0]); return 2; }
      preview_dir = argv[i];
    } else if (arg == "--prefix") {
      if (++i >= argc) { usage(argv[0]); return 2; }
      output_prefix = argv[i];
    } else if (arg == "--max-cols") {
      if (++i >= argc) { usage(argv[0]); return 2; }
      g_max_cols = std::max(1, std::min(kDefaultMaxCols, std::atoi(argv[i])));
    } else if (arg == "--max-rows") {
      if (++i >= argc) { usage(argv[0]); return 2; }
      g_max_rows = std::max(1, std::min(kDefaultMaxRows, std::atoi(argv[i])));
    } else {
      filters.push_back(arg);
    }
  }

#ifdef _WIN32
  CreateDirectoryA(out_dir.c_str(), nullptr);
  if (!preview_dir.empty()) CreateDirectoryA(preview_dir.c_str(), nullptr);
#else
  mkdir(out_dir.c_str(), 0755);
  if (!preview_dir.empty()) mkdir(preview_dir.c_str(), 0755);
#endif

  std::vector<std::string> files = list_svg_files(icons_dir);
  std::map<std::string, std::string> chosen;
  for (const std::string& f : files) {
    std::string base = icon_base_name(f);
    if (!chosen.count(base)) {
      chosen[base] = f;
      continue;
    }
    const std::string& old = chosen[base];
    // Prefer the largest available drawing.
    int new_size = icon_size_hint(f);
    int old_size = icon_size_hint(old);
    if (new_size > old_size || (new_size == old_size && f > old)) chosen[base] = f;
  }

  // An explicit-size filter (bookmark-16.svg) overrides the default pairing so
  // the small drawing can be compared with the 24px one.
  for (const std::string& filter : filters) {
    std::string stem = to_lower(filter);
    if (ends_with_ci(stem, ".svg")) stem = stem.substr(0, stem.size() - 4);
    if (icon_size_hint(stem + ".svg") == 0) continue;
    for (const std::string& f : files) {
      if (to_lower(f) == stem + ".svg") {
        chosen[icon_base_name(f)] = f;
        break;
      }
    }
  }

  size_t generated = 0;
  size_t considered = 0;
  for (const auto& kv : chosen) {
    const std::string& base = kv.first;
    const std::string& file = kv.second;
    if (!filters.empty()) {
      bool wanted = false;
      for (const std::string& filter : filters)
        if (matches_filter(file, base, filter)) { wanted = true; break; }
      if (!wanted) continue;
    }
    ++considered;
    try {
      Raster raster = rasterize_icon(join(icons_dir, file));
      int origin_x = kSamplesPerCell;
      int origin_y = kSamplesPerCell;
      choose_phase(raster, &origin_x, &origin_y);
      std::vector<int> variant = choose_variants(raster, origin_x, origin_y);
      std::vector<Cell> cells = build_cells(raster, variant);
      if (cells.empty()) throw std::runtime_error("empty silhouette");
      if (!preview_dir.empty())
        write_previews(preview_dir, base, raster, origin_x, origin_y, variant);

      // Centre the shape in the standard puzzle cell grid.
      int off_x = kGridOriginX + ((kDefaultMaxCols - raster.grid_w) / 2) * kCellPixels;
      int off_y = kGridOriginY + ((kDefaultMaxRows - raster.grid_h) / 2) * kCellPixels;

      const size_t seed = stable_index(base, 1u << 20);
      const char* background = kBackgrounds[seed % (sizeof(kBackgrounds) / sizeof(kBackgrounds[0]))];
      const char* music = kMusic[seed % (sizeof(kMusic) / sizeof(kMusic[0]))];

      int score = int(cells.size()) * 40;
      score = std::max(200, (score / 50) * 50);

      std::ostringstream body;
      body << "# Generated from " << file << " by generate_levels\n";
      body << "format=origamo-level\n";
      body << "version=1\n";
      body << "name=" << title_case(base) << "\n";
      body << "source=octicons:" << file << "\n";
      body << "background=original:" << background << "\n";
      body << "background_rect=14,10,448,288\n";
      body << "music=original:" << music << "\n";
      body << "score=" << score << "\n";
      body << "belt=0\n";
      body << "speed=1\n";
      body << "spacing=40\n";
      body << "grid=32\n";
      body << "grid_origin=14,10\n";
      for (const Cell& c : cells) {
        int hx = off_x + c.x * kCellPixels;
        int hy = off_y + c.y * kCellPixels;
        body << "cell=" << c.group << "," << c.variant << "," << hx << "," << hy << "\n";
      }

      std::string out_path = join(out_dir, output_prefix + base + ".txt");
      std::ofstream out(out_path, std::ios::binary | std::ios::trunc);
      if (!out) throw std::runtime_error("cannot write " + out_path);
      out << body.str();
      if (!out) throw std::runtime_error("write failed " + out_path);
      std::cout << out_path << " (" << raster.grid_w << "x" << raster.grid_h
                << " cells, " << cells.size() << " tiles)\n";
      ++generated;
    } catch (const std::exception& e) {
      std::cerr << "skipped " << file << ": " << e.what() << "\n";
    }
  }

  if (considered == 0) {
    std::cerr << "No matching icons.";
    if (!filters.empty()) {
      std::cerr << " Requested:";
      for (const std::string& f : filters) std::cerr << " " << f;
    }
    std::cerr << "\n";
    return 1;
  }
  std::cout << "Generated " << generated << " level(s) in " << out_dir << "\n";
  return generated ? 0 : 1;
}
