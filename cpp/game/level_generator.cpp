#include "level_generator.h"
#include "original_exe_data.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <iterator>
#include <limits>
#include <numeric>
#include <random>
#include <set>
#include <string>
#include <vector>

namespace {

const int kCols = 14;
const int kRows = 9;
const int kOriginX = 14;
const int kOriginY = 10;
const int kCell = 32;
const int kSub = 8;                  // samples per cell side
const int kWidth = kCols * kSub;     // 112
const int kHeight = kRows * kSub;    // 72
const double kPi = 3.14159265358979323846;

int clamp_int(int value, int low, int high) {
  return value < low ? low : value > high ? high : value;
}

struct TemplateParams {
  int arrow_dir = 0;  // 0 right, 1 left, 2 up, 3 down
  double ring_inner = 0.58;
  double frame_inner = 0.66;
  double star_inner = 0.46;
  double face_eye_x = 0.3;
  double face_eye_y = 0.2;
  double face_eye_r = 0.12;
  double wave_freq = 1.4;
  double wave_width = 0.26;
  double wave_phase = 0.0;
  int checker_n = 3;
  int abstract_count = 3;
  double abstract_angle[4] = {0.0, 0.0, 0.0, 0.0};
  double abstract_half_w[4] = {0.7, 0.7, 0.7, 0.7};
  double abstract_half_h[4] = {0.25, 0.25, 0.25, 0.25};
};

const char* kLowFillKinds[] = {
  "diamond", "triangle", "cross", "T", "H", "U", "X", "ring", "frame",
  "arrow", "key", "wave", "heart", "star"
};
const char* kMidFillKinds[] = {
  "diamond", "triangle", "cross", "T", "H", "U", "X", "ring", "frame",
  "arrow", "key", "wave", "heart", "star", "face", "house", "tree",
  "hourglass", "abstract"
};
const char* kHighFillKinds[] = {
  "heart", "star", "diamond", "ring", "frame", "face", "house", "tree",
  "arrow", "hourglass", "key", "H", "U", "cross", "T", "blob"
};
const char* kVeryHighFillKinds[] = {
  "face", "house", "tree", "blob", "heart", "abstract"
};

bool vertical_safe(const std::string& kind) {
  return kind == "diamond" || kind == "ring" || kind == "frame" ||
         kind == "X" || kind == "hourglass" || kind == "abstract" ||
         kind == "cross";
}

std::vector<std::string> choose_kinds(int fill_percent, std::mt19937& rng) {
  std::vector<std::string> choices;
  if (fill_percent < 30)
    choices.assign(std::begin(kLowFillKinds), std::end(kLowFillKinds));
  else if (fill_percent <= 60)
    choices.assign(std::begin(kMidFillKinds), std::end(kMidFillKinds));
  else if (fill_percent <= 70)
    choices.assign(std::begin(kHighFillKinds), std::end(kHighFillKinds));
  else
    choices.assign(std::begin(kVeryHighFillKinds), std::end(kVeryHighFillKinds));
  std::shuffle(choices.begin(), choices.end(), rng);
  if (choices.size() > 3) choices.resize(3);
  return choices;
}

char pick_symmetry(const std::string& kind, std::mt19937& rng) {
  int value = int(rng() % 100);
  if (vertical_safe(kind)) {
    if (value < 50) return 'h';
    if (value < 62) return 'v';
    if (value < 72) return 'b';
    return 'n';
  }
  return value < 60 ? 'h' : 'n';
}

void make_template_params(const std::string& kind, std::mt19937& rng,
                          TemplateParams& p) {
  std::uniform_real_distribution<double> unit(0.0, 1.0);
  p.arrow_dir = int(rng() % 4);
  p.ring_inner = 0.48 + unit(rng) * 0.24;
  p.frame_inner = 0.55 + unit(rng) * 0.23;
  p.star_inner = 0.38 + unit(rng) * 0.17;
  p.face_eye_x = 0.22 + unit(rng) * 0.18;
  p.face_eye_y = 0.10 + unit(rng) * 0.20;
  p.face_eye_r = 0.08 + unit(rng) * 0.10;
  p.wave_freq = 1.0 + unit(rng) * 1.0;
  p.wave_width = 0.18 + unit(rng) * 0.17;
  p.wave_phase = unit(rng) * kPi * 2.0;
  p.checker_n = 2 + int(rng() % 3);
  p.abstract_count = 2 + int(rng() % 3);
  for (int i = 0; i < p.abstract_count; ++i) {
    p.abstract_angle[i] = unit(rng) * kPi;
    p.abstract_half_w[i] = 0.5 + unit(rng) * 0.4;
    p.abstract_half_h[i] = 0.18 + unit(rng) * 0.18;
  }
  (void)kind;
}

bool render_template(const std::string& kind, const TemplateParams& p,
                     double cx, double cy, double sx, double sy,
                     std::vector<uint8_t>& mask) {
  mask.assign(size_t(kWidth) * kHeight, 0);
  bool any = false;
  for (int y = 0; y < kHeight; ++y) {
    for (int x = 0; x < kWidth; ++x) {
      double u = (x + 0.5) / kWidth;
      double v = (y + 0.5) / kHeight;
      double X = (u - cx) / sx + 0.5;
      double Y = (v - cy) / sy + 0.5;
      if (!(X >= 0.0 && X <= 1.0 && Y >= 0.0 && Y <= 1.0)) continue;
      double Xc = (X - 0.5) * 2.0;
      double Yc = (Y - 0.5) * 2.0;
      bool inside = false;
      if (kind == "heart") {
        double hy = 0.2 - Yc;
        double t = Xc * Xc + hy * hy - 0.55;
        double f = t * t * t - Xc * Xc * hy * hy * hy * 1.5;
        inside = f <= 0.0;
      } else if (kind == "star") {
        double theta = std::atan2(Yc, Xc) + kPi * 0.5;
        double sector = 2.0 * kPi / 5.0;
        double a = std::fmod(theta, sector);
        if (a < 0.0) a += sector;
        a /= sector;
        double radius = p.star_inner +
                        (1.0 - p.star_inner) * (1.0 - std::fabs(a * 2.0 - 1.0));
        inside = std::sqrt(Xc * Xc + Yc * Yc) <= radius * 0.95;
      } else if (kind == "diamond") {
        inside = std::fabs(Xc) + std::fabs(Yc) <= 1.0;
      } else if (kind == "triangle") {
        inside = Yc >= -1.0 + 2.0 * std::fabs(Xc);
      } else if (kind == "cross") {
        inside = std::fabs(Xc) <= 0.28 || std::fabs(Yc) <= 0.28;
      } else if (kind == "T") {
        inside = Yc <= -0.35 || std::fabs(Xc) <= 0.25;
      } else if (kind == "H") {
        inside = Xc <= -0.45 || Xc >= 0.45 || std::fabs(Yc) <= 0.18;
      } else if (kind == "U") {
        inside = Yc >= -0.1 || std::fabs(Xc) >= 0.5;
      } else if (kind == "X") {
        inside = std::fabs(std::fabs(Xc) - std::fabs(Yc)) <= 0.26;
      } else if (kind == "ring") {
        double r = std::sqrt(Xc * Xc + Yc * Yc);
        inside = r <= 1.0 && r >= p.ring_inner;
      } else if (kind == "frame") {
        inside = std::fabs(Xc) >= p.frame_inner ||
                 std::fabs(Yc) >= p.frame_inner;
      } else if (kind == "face") {
        double r = std::sqrt(Xc * Xc + Yc * Yc);
        inside = r <= 1.0;
        double left = (Xc - p.face_eye_x) * (Xc - p.face_eye_x) +
                      (Yc - p.face_eye_y) * (Yc - p.face_eye_y);
        double right = (Xc + p.face_eye_x) * (Xc + p.face_eye_x) +
                       (Yc - p.face_eye_y) * (Yc - p.face_eye_y);
        if (left <= p.face_eye_r * p.face_eye_r ||
            right <= p.face_eye_r * p.face_eye_r)
          inside = false;
        if (Yc > 0.25 && Yc < 0.55 && std::fabs(Xc) < 0.45 &&
            std::fabs(Xc) > 0.08)
          inside = false;
      } else if (kind == "house") {
        bool body = Yc >= 0.0 && Yc <= 0.9 && std::fabs(Xc) <= 0.75;
        bool roof = Yc < 0.0 && Yc >= -0.85 &&
                    std::fabs(Xc) <= (Yc + 0.85) * 0.9 + 0.05;
        inside = body || roof;
      } else if (kind == "tree") {
        bool trunk = std::fabs(Xc) <= 0.13 && Yc >= 0.1;
        double canopy = (Xc / 0.75) * (Xc / 0.75) +
                        ((Yc + 0.35) / 0.62) * ((Yc + 0.35) / 0.62);
        inside = trunk || canopy <= 1.0;
      } else if (kind == "arrow") {
        bool head = false, shaft = false;
        if (p.arrow_dir == 0) {
          head = Xc >= 0.0 && Xc <= 1.0 && std::fabs(Yc) <= (1.0 - Xc) * 0.55;
          shaft = std::fabs(Yc) <= 0.23 && Xc <= 0.1;
        } else if (p.arrow_dir == 1) {
          head = Xc <= 0.0 && Xc >= -1.0 && std::fabs(Yc) <= (Xc + 1.0) * 0.55;
          shaft = std::fabs(Yc) <= 0.23 && Xc >= -0.1;
        } else if (p.arrow_dir == 2) {
          head = Yc <= 0.0 && Yc >= -1.0 && std::fabs(Xc) <= (Yc + 1.0) * 0.55;
          shaft = std::fabs(Xc) <= 0.23 && Yc >= -0.1;
        } else {
          head = Yc >= 0.0 && Yc <= 1.0 && std::fabs(Xc) <= (1.0 - Yc) * 0.55;
          shaft = std::fabs(Xc) <= 0.23 && Yc <= 0.1;
        }
        inside = head || shaft;
      } else if (kind == "hourglass") {
        bool top = Yc <= 0.0 && std::fabs(Xc) <= (-Yc) * 0.9;
        bool bottom = Yc >= 0.0 && std::fabs(Xc) <= Yc * 0.9;
        inside = top || bottom;
      } else if (kind == "key") {
        double ring = std::fabs(std::sqrt(Xc * Xc + (Yc + 0.45) * (Yc + 0.45)) - 0.48) <= 0.16;
        bool shaft = std::fabs(Xc) <= 0.13 && Yc >= 0.0 && Yc <= 0.9;
        bool teeth = Yc >= 0.55 && Yc <= 0.9 && Xc >= 0.0 && Xc <= 0.45;
        inside = ring || shaft || teeth;
      } else if (kind == "wave") {
        inside = std::fabs(Yc - 0.25 * std::sin(Xc * kPi * p.wave_freq + p.wave_phase)) <= p.wave_width;
      } else if (kind == "checker") {
        int n = p.checker_n;
        int a = int(std::floor((X + 1.0) * n / 2.0));
        int b = int(std::floor((Y + 1.0) * n / 2.0));
        inside = ((a + b) & 1) == 0;
      } else if (kind == "abstract") {
        for (int i = 0; i < p.abstract_count; ++i) {
          double ca = std::cos(p.abstract_angle[i]);
          double sa = std::sin(p.abstract_angle[i]);
          double px = Xc * ca + Yc * sa;
          double py = -Xc * sa + Yc * ca;
          if (std::fabs(px) <= p.abstract_half_w[i] &&
              std::fabs(py) <= p.abstract_half_h[i]) {
            inside = true;
            break;
          }
        }
      } else if (kind == "blob") {
        // A large rounded body with one or two bites, useful for high fill.
        double body = (Xc / 0.95) * (Xc / 0.95) + (Yc / 0.95) * (Yc / 0.95) <= 1.0;
        bool bite = false;
        if (p.abstract_count >= 2) {
          double ca = std::cos(p.abstract_angle[0]);
          double sa = std::sin(p.abstract_angle[0]);
          double px = Xc * ca + Yc * sa - 0.75;
          double py = -Xc * sa + Yc * ca;
          bite = px * px + py * py <= p.abstract_half_h[1] * p.abstract_half_h[1];
        }
        inside = body && !bite;
      } else {
        inside = true;
      }
      if (inside) {
        mask[size_t(y) * kWidth + x] = 1;
        any = true;
      }
    }
  }
  return any;
}

void mirror_mask(std::vector<uint8_t>& mask, char mode) {
  if (mode == 'n') return;
  std::vector<uint8_t> source = mask;
  if (mode == 'h' || mode == 'b') {
    for (int y = 0; y < kHeight; ++y)
      for (int x = 0; x < kWidth; ++x)
        if (source[size_t(y) * kWidth + (kWidth - 1 - x)])
          mask[size_t(y) * kWidth + x] = 1;
  }
  if (mode == 'v' || mode == 'b') {
    std::vector<uint8_t> vertical_source = mask;
    for (int y = 0; y < kHeight; ++y)
      for (int x = 0; x < kWidth; ++x)
        if (vertical_source[size_t(kHeight - 1 - y) * kWidth + x])
          mask[size_t(y) * kWidth + x] = 1;
  }
}

std::vector<uint8_t> mask_to_cells(const std::vector<uint8_t>& mask) {
  std::vector<uint8_t> cells(size_t(kCols) * kRows, 0);
  for (int r = 0; r < kRows; ++r) {
    for (int c = 0; c < kCols; ++c) {
      int sum = 0;
      for (int sy = 0; sy < kSub; ++sy)
        for (int sx = 0; sx < kSub; ++sx)
          sum += mask[size_t(r * kSub + sy) * kWidth + c * kSub + sx];
      if (sum * 2 >= kSub * kSub) cells[size_t(r) * kCols + c] = 1;
    }
  }
  return cells;
}

void mirror_pair(int c, int r, char mode, int pair[4], int& count) {
  int cells[4][2] = {{c, r}, {-1, -1}, {-1, -1}, {-1, -1}};
  count = 1;
  auto add = [&](int nc, int nr) {
    if (nc < 0 || nc >= kCols || nr < 0 || nr >= kRows) return;
    for (int i = 0; i < count; ++i)
      if (cells[i][0] == nc && cells[i][1] == nr) return;
    cells[count][0] = nc;
    cells[count][1] = nr;
    ++count;
  };
  if (mode == 'h' || mode == 'b') add(kCols - 1 - c, r);
  if (mode == 'v' || mode == 'b') add(c, kRows - 1 - r);
  if (mode == 'b') add(kCols - 1 - c, kRows - 1 - r);
  for (int i = 0; i < count; ++i) {
    pair[i * 2] = cells[i][0];
    pair[i * 2 + 1] = cells[i][1];
  }
}

int cell_count(const std::vector<uint8_t>& cells) {
  int total = 0;
  for (uint8_t value : cells) total += value ? 1 : 0;
  return total;
}

void adjust_to_target(std::vector<uint8_t>& cells, int target, char mode,
                      std::mt19937& rng) {
  int count = cell_count(cells);
  if (count == 0) {
    cells[size_t(kRows / 2) * kCols + kCols / 2] = 1;
    count = 1;
  }
  std::uniform_real_distribution<double> noise(0.0, 1.0);
  int guard = 0;
  while (count < target && guard++ < 2000) {
    int best_x = -1, best_y = -1;
    double best_score = -1e30;
    for (int r = 0; r < kRows; ++r) {
      for (int c = 0; c < kCols; ++c) {
        if (cells[size_t(r) * kCols + c]) continue;
        int neighbors = 0;
        if (c > 0) neighbors += cells[size_t(r) * kCols + c - 1];
        if (c + 1 < kCols) neighbors += cells[size_t(r) * kCols + c + 1];
        if (r > 0) neighbors += cells[size_t(r - 1) * kCols + c];
        if (r + 1 < kRows) neighbors += cells[size_t(r + 1) * kCols + c];
        if (!neighbors) continue;
        double score = neighbors * 2.0 + noise(rng) * 2.0;
        if (score > best_score) {
          best_score = score;
          best_x = c;
          best_y = r;
        }
      }
    }
    if (best_x < 0) break;
    int pair[8], pair_count = 0;
    mirror_pair(best_x, best_y, mode, pair, pair_count);
    bool all_empty = true;
    for (int i = 0; i < pair_count; ++i)
      if (cells[size_t(pair[i * 2 + 1]) * kCols + pair[i * 2]])
        all_empty = false;
    if (all_empty && count + pair_count <= target) {
      for (int i = 0; i < pair_count; ++i)
        cells[size_t(pair[i * 2 + 1]) * kCols + pair[i * 2]] = 1;
      count += pair_count;
    } else {
      cells[size_t(best_y) * kCols + best_x] = 1;
      ++count;
    }
  }
  guard = 0;
  while (count > target && guard++ < 2000) {
    int best_x = -1, best_y = -1;
    double best_score = 1e30;
    for (int r = 0; r < kRows; ++r) {
      for (int c = 0; c < kCols; ++c) {
        if (!cells[size_t(r) * kCols + c]) continue;
        int neighbors = 0;
        if (c > 0) neighbors += cells[size_t(r) * kCols + c - 1];
        if (c + 1 < kCols) neighbors += cells[size_t(r) * kCols + c + 1];
        if (r > 0) neighbors += cells[size_t(r - 1) * kCols + c];
        if (r + 1 < kRows) neighbors += cells[size_t(r + 1) * kCols + c];
        if (neighbors >= 4) continue;
        double score = neighbors + noise(rng) * 0.5;
        if (score < best_score) {
          best_score = score;
          best_x = c;
          best_y = r;
        }
      }
    }
    if (best_x < 0) break;
    int pair[8], pair_count = 0;
    mirror_pair(best_x, best_y, mode, pair, pair_count);
    bool all_full = true;
    for (int i = 0; i < pair_count; ++i)
      if (!cells[size_t(pair[i * 2 + 1]) * kCols + pair[i * 2]])
        all_full = false;
    if (all_full && count - pair_count >= target) {
      for (int i = 0; i < pair_count; ++i)
        cells[size_t(pair[i * 2 + 1]) * kCols + pair[i * 2]] = 0;
      count -= pair_count;
    } else {
      cells[size_t(best_y) * kCols + best_x] = 0;
      --count;
    }
  }
}

std::vector<std::pair<int, int>> occupied_cells(const std::vector<uint8_t>& cells) {
  std::vector<std::pair<int, int>> out;
  for (int r = 0; r < kRows; ++r)
    for (int c = 0; c < kCols; ++c)
      if (cells[size_t(r) * kCols + c]) out.push_back({c, r});
  return out;
}

void ensure_all_groups(std::vector<int>& group, int groups) {
  if (groups <= 1) {
    for (int& value : group) if (value >= 0) value = 0;
    return;
  }
  std::vector<int> sizes(size_t(groups), 0);
  for (int value : group) if (value >= 0) ++sizes[size_t(value)];
  for (int g = 0; g < groups; ++g) {
    if (sizes[size_t(g)]) continue;
    int donor = 0;
    for (int i = 1; i < groups; ++i)
      if (sizes[size_t(i)] > sizes[size_t(donor)]) donor = i;
    for (size_t i = 0; i < group.size(); ++i) {
      if (group[i] == donor) {
        group[i] = g;
        --sizes[size_t(donor)];
        ++sizes[size_t(g)];
        break;
      }
    }
  }
}

void partition_bands(const std::vector<uint8_t>& cells, std::vector<int>& group,
                     int groups, std::mt19937& rng) {
  int min_x = kCols, max_x = -1, min_y = kRows, max_y = -1;
  for (int r = 0; r < kRows; ++r) {
    for (int c = 0; c < kCols; ++c) {
      if (!cells[size_t(r) * kCols + c]) continue;
      min_x = std::min(min_x, c);
      max_x = std::max(max_x, c);
      min_y = std::min(min_y, r);
      max_y = std::max(max_y, r);
    }
  }
  int axis = int(rng() % 3);
  std::uniform_real_distribution<double> jitter(-0.09, 0.09);
  group.assign(cells.size(), -1);
  for (int r = 0; r < kRows; ++r) {
    for (int c = 0; c < kCols; ++c) {
      size_t index = size_t(r) * kCols + c;
      if (!cells[index]) continue;
      double t = 0.0;
      if (axis == 0)
        t = double(c - min_x) / std::max(1, max_x - min_x);
      else if (axis == 1)
        t = double(r - min_y) / std::max(1, max_y - min_y);
      else
        t = 0.5 * (double(c - min_x) / std::max(1, max_x - min_x) +
                   double(r - min_y) / std::max(1, max_y - min_y));
      int g = int(t * groups + jitter(rng));
      group[index] = clamp_int(g, 0, groups - 1);
    }
  }
  ensure_all_groups(group, groups);
}

void partition_voronoi(const std::vector<uint8_t>& cells, std::vector<int>& group,
                       int groups, std::mt19937& rng) {
  std::vector<std::pair<int, int>> points = occupied_cells(cells);
  group.assign(cells.size(), -1);
  if (points.empty()) return;
  if (int(points.size()) < groups) groups = int(points.size());
  std::vector<std::pair<int, int>> seeds;
  seeds.push_back(points[rng() % points.size()]);
  while (int(seeds.size()) < groups) {
    std::pair<int, int> best = points[0];
    int best_distance = -1;
    for (const auto& p : points) {
      int nearest = std::numeric_limits<int>::max();
      for (const auto& s : seeds) {
        int d = std::abs(p.first - s.first) + std::abs(p.second - s.second);
        nearest = std::min(nearest, d);
      }
      if (nearest > best_distance) {
        best_distance = nearest;
        best = p;
      }
    }
    seeds.push_back(best);
  }
  for (const auto& p : points) {
    int best = 0;
    int best_distance = std::numeric_limits<int>::max();
    for (int i = 0; i < int(seeds.size()); ++i) {
      int d = std::abs(p.first - seeds[size_t(i)].first) +
              std::abs(p.second - seeds[size_t(i)].second);
      if (d < best_distance || (d == best_distance && (rng() & 1))) {
        best_distance = d;
        best = i;
      }
    }
    group[size_t(p.second) * kCols + p.first] = best;
  }
  // Majority smoothing removes isolated colour specks.
  for (int pass = 0; pass < 2; ++pass) {
    std::vector<int> next = group;
    for (const auto& p : points) {
      int counts[6] = {0, 0, 0, 0, 0, 0};
      auto note = [&](int c, int r) {
        if (c < 0 || c >= kCols || r < 0 || r >= kRows) return;
        int g = group[size_t(r) * kCols + c];
        if (g >= 0 && g < 6) ++counts[g];
      };
      note(p.first - 1, p.second);
      note(p.first + 1, p.second);
      note(p.first, p.second - 1);
      note(p.first, p.second + 1);
      int best = group[size_t(p.second) * kCols + p.first];
      for (int g = 0; g < 6; ++g)
        if (counts[g] > counts[best]) best = g;
      next[size_t(p.second) * kCols + p.first] = best;
    }
    group.swap(next);
  }
  ensure_all_groups(group, groups);
}

void shuffle_groups(std::vector<int>& group, int groups, std::mt19937& rng) {
  std::vector<int> labels;
  labels.resize(size_t(groups));
  std::iota(labels.begin(), labels.end(), 0);
  std::shuffle(labels.begin(), labels.end(), rng);
  for (int& value : group)
    if (value >= 0 && value < groups) value = labels[size_t(value)];
}

int variant_for_cell(const std::vector<uint8_t>& cells, int c, int r) {
  if (!cells[size_t(r) * kCols + c]) return -1;
  auto filled = [&](int x, int y) {
    return x >= 0 && x < kCols && y >= 0 && y < kRows &&
           cells[size_t(y) * kCols + x] != 0;
  };
  bool n = filled(c, r - 1);
  bool s = filled(c, r + 1);
  bool w = filled(c - 1, r);
  bool e = filled(c + 1, r);
  int missing = (!n ? 1 : 0) + (!s ? 1 : 0) + (!w ? 1 : 0) + (!e ? 1 : 0);
  if (missing != 2) return 0;
  // The variant's empty half must face the missing corner:
  // 1 empties NW (filled SE), 2 empties NE (filled SW),
  // 3 empties SE (filled NW), 4 empties SW (filled NE).
  if (!n && !w) return 1;
  if (!n && !e) return 2;
  if (!s && !e) return 3;
  if (!s && !w) return 4;
  return 0;
}

std::vector<std::string> unique_original_backgrounds() {
  std::vector<std::string> out;
  for (size_t i = 0; i < original_level_data_count(); ++i) {
    const OriginalLevelData& data = original_level_data(unsigned(i));
    if (data.graphics_setup && *data.graphics_setup) {
      std::string value = data.graphics_setup;
      if (std::find(out.begin(), out.end(), value) == out.end())
        out.push_back(value);
    }
  }
  return out;
}

std::vector<std::string> unique_original_music() {
  std::vector<std::string> out;
  for (size_t i = 0; i < original_level_data_count(); ++i) {
    const OriginalLevelData& data = original_level_data(unsigned(i));
    if (data.music_member && *data.music_member) {
      std::string value = data.music_member;
      if (std::find(out.begin(), out.end(), value) == out.end())
        out.push_back(value);
    }
  }
  return out;
}

}  // namespace

GeneratedLevel generate_level(const LevelGenerateOptions& options) {
  GeneratedLevel level;
  level.seed = options.seed;
  level.fill_percent = clamp_int(options.fill_percent, 5, 85);
  level.group_count = clamp_int(options.groups, 1, 6);

  std::mt19937 rng(options.seed ^ 0x9e3779b9u);
  int target = int(std::lround(level.fill_percent / 100.0 * double(kCols * kRows)));
  target = clamp_int(target, 1, kCols * kRows);

  std::vector<std::string> kinds = choose_kinds(level.fill_percent, rng);
  std::vector<uint8_t> best_cells;
  char best_symmetry = 'n';
  int best_distance = std::numeric_limits<int>::max();
  std::uniform_real_distribution<double> unit(0.0, 1.0);
  for (const std::string& kind : kinds) {
    char symmetry = pick_symmetry(kind, rng);
    for (int attempt = 0; attempt < 24; ++attempt) {
      TemplateParams params;
      make_template_params(kind, rng, params);
      double cx = 0.35 + unit(rng) * 0.30;
      double cy = 0.35 + unit(rng) * 0.30;
      double sx = 0.25 + unit(rng) * 0.85;
      double sy = sx * (0.60 + unit(rng) * 0.90);
      std::vector<uint8_t> mask;
      if (!render_template(kind, params, cx, cy, sx, sy, mask)) continue;
      mirror_mask(mask, symmetry);
      std::vector<uint8_t> cells = mask_to_cells(mask);
      int count = cell_count(cells);
      int distance = std::abs(count - target);
      if (distance < best_distance) {
        best_distance = distance;
        best_cells.swap(cells);
        best_symmetry = symmetry;
      }
    }
  }
  if (best_cells.empty()) {
    best_cells.assign(size_t(kCols) * kRows, 0);
    best_cells[size_t(kRows / 2) * kCols + kCols / 2] = 1;
  }
  adjust_to_target(best_cells, target, best_symmetry, rng);

  int groups = std::min(level.group_count, cell_count(best_cells));
  groups = std::max(1, groups);
  level.group_count = groups;
  std::vector<int> group;
  if (groups == 1 || (rng() % 100) < 45) {
    partition_bands(best_cells, group, groups, rng);
  } else {
    partition_voronoi(best_cells, group, groups, rng);
  }
  shuffle_groups(group, groups, rng);

  for (int r = 0; r < kRows; ++r) {
    for (int c = 0; c < kCols; ++c) {
      size_t index = size_t(r) * kCols + c;
      if (!best_cells[index]) continue;
      int variant = variant_for_cell(best_cells, c, r);
      if (variant < 0) variant = 0;
      GeneratedLevelCell cell;
      cell.group = uint8_t(group[index] < 0 ? 0 : group[index]);
      cell.variant = uint8_t(variant);
      cell.x = int16_t(kOriginX + c * kCell);
      cell.y = int16_t(kOriginY + r * kCell);
      level.cells.push_back(cell);
    }
  }

  std::sort(level.cells.begin(), level.cells.end(),
            [](const GeneratedLevelCell& a, const GeneratedLevelCell& b) {
              if (a.group != b.group) return a.group < b.group;
              if (a.y != b.y) return a.y < b.y;
              return a.x < b.x;
            });

  level.name = "Generated " + std::to_string(level.seed);
  std::vector<std::string> backgrounds = unique_original_backgrounds();
  std::vector<std::string> music = unique_original_music();
  level.background = backgrounds.empty() ? "buddha2" : backgrounds[rng() % backgrounds.size()];
  level.music = music.empty() ? "ORIGAM4.XMI" : music[rng() % music.size()];
  int score = int(level.cells.size()) * 40;
  level.score = std::max(200, (score / 50) * 50);
  level.belt = 0;
  level.speed = int(rng() % 3);
  level.spacing = (rng() % 2) ? 40 : 80;
  return level;
}
