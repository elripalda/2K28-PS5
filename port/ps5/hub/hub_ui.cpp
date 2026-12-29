// SOFTDRINK 2K28 PS5 - the hub (see hub_ui.h): the frame, the Home, Install, Settings, Saves, Controls and About
// pages, and the controls. The drawing helpers, the top bar and the question box are the Hub Kit's, unchanged.
#include "hub_ui.h"

#include <sys/stat.h>

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <iterator>
#include <sstream>
#include <utility>

#include "hub_style.h"

namespace softdrink::hub {

namespace fs = std::filesystem;
using install::Bytes;
using install::CopyInto;
using install::FolderBytes;
using install::ListDir;

static const char* const kTabNames[kTabCount] = {"HOME", "INSTALL", "SETTINGS", "SAVES", "CONTROLS", "ABOUT"};
// ESPN NFL 2K5's title ID: the game keeps its saves in UserData/53450030.
static const char kTitle[] = "53450030";

namespace {

int64_t Modified(const fs::path& p) {
  struct stat st {};
  return stat(p.string().c_str(), &st) == 0 ? int64_t(st.st_mtime) : 0;
}

// The newest change in a folder (its files').
int64_t NewestIn(const fs::path& dir) {
  int64_t t = Modified(dir);
  std::error_code ec;
  for (fs::recursive_directory_iterator it(dir, ec), end; !ec && it != end; it.increment(ec))
    if (it->is_regular_file(ec)) t = std::max(t, Modified(it->path()));
  return t;
}

std::string Date(int64_t t) {
  if (!t) return "-";
  const std::time_t tt = std::time_t(t);
  std::tm tm{};
  localtime_r(&tt, &tm);
  char buf[48];
  std::strftime(buf, sizeof(buf), "%b %d, %Y  %H:%M", &tm);
  return buf;
}

// A save's name as the game wrote it: SaveMeta.xbx is UTF-16 text with a "Name=..." line.
std::string SaveName(const fs::path& folder) {
  std::ifstream in(folder / "SaveMeta.xbx", std::ios::binary);
  if (!in) return {};
  const std::string raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
  std::string text;
  for (size_t i = 0; i + 1 < raw.size() && text.size() < 512; i += 2) {
    const unsigned c = static_cast<unsigned char>(raw[i]) | static_cast<unsigned char>(raw[i + 1]) << 8;
    if (c == 0xFEFF) continue;
    text += c >= 32 && c < 127 ? char(c) : c == '\r' || c == '\n' ? '\n' : '?';
  }
  const size_t at = text.find("Name=");
  if (at == std::string::npos) return {};
  const size_t end = text.find('\n', at);
  return text.substr(at + 5, end == std::string::npos ? std::string::npos : end - at - 5);
}

bool IsDir(const fs::path& p) {
  std::error_code ec;
  return fs::is_directory(p, ec);
}

// How many of a folder's folders are saves (each has a SaveMeta.xbx).
uint32_t SavesIn(const fs::path& dir) {
  uint32_t n = 0;
  std::error_code ec;
  for (const auto& e : ListDir(dir))
    if (e.is_directory(ec) && fs::exists(e.path() / "SaveMeta.xbx", ec)) ++n;
  return n;
}

std::string Count(uint64_t n, const char* one, const char* many) {
  return std::to_string(n) + " " + (n == 1 ? one : many);
}

std::string Where(const fs::path& p) {
  return p.string().rfind("/mnt/usb", 0) == 0 ? "USB drive" : "This PS5";
}

}  // namespace

// ----------------------------------------------------------------- settings

struct Hub::Setting {
  const char* section;
  const char* key;
  const char* label;
  const char* help;
  std::vector<const char*> values;  // as written to the file
  std::vector<const char*> labels;
  const char* fallback;             // the value when the file has none
};

// What can be changed about how the game is drawn. The PS5 always sends the TV its own mode (4K on a 4K TV); these
// are about the picture the game draws before it is scaled to that. main_ps5.c reads the same names.
static const std::vector<Hub::Setting>& Settings() {
  static const std::vector<Hub::Setting> rows = {
      {"PICTURE", "PORT_LINES", "Resolution",
       "How sharp the game is drawn. The Xbox drew 480 lines; here the game itself is drawn with more, not stretched "
       "up from 480. Lower is faster.",
       {"480", "720", "1080", "1440", "2160"}, {"480p (Original)", "720p", "1080p", "1440p", "4K"}, "2160"},
      {"PICTURE", "PORT_UPSCALE", "Upscaling",
       "When the Resolution is lower than your TV's, the picture has to be scaled up to it. AMD FSR 1 follows the "
       "edges in the picture and sharpens it, so a 1440p picture comes close to 4K for less work. Standard simply "
       "stretches it. With Resolution at your TV's own, nothing is scaled.",
       {"1", "0"}, {"AMD FSR 1", "Standard"}, "1"},
      {"PICTURE", "PORT_SHARP", "Sharpness",
       "Sharpens the finished picture, the menus and text included, with FSR 1's sharpening pass. It works at any "
       "Resolution. FSR 1 upscaling adds a little of its own even when this is off.",
       {"0", "1", "2", "3"}, {"Off", "Low", "Medium", "High"}, "0"},
      {"PICTURE", "PORT_AA", "Anti-Aliasing",
       "Smooths the jagged edges of players, lines and the stadium by measuring every pixel in several places. "
       "Higher is smoother and costs more.",
       {"1", "2", "4"}, {"Off", "2x", "4x"}, "1"},
      {"PICTURE", "PORT_ANISO", "Texture Filtering",
       "Keeps the field, the yard lines and the stands sharp when they are seen at a low angle.",
       {"1", "4", "8", "16"}, {"Off", "4x", "8x", "16x"}, "16"},
      {"PICTURE", "PORT_CRT", "CRT Filter",
       "Shows the game the way a tube television did: 480 scan lines drawn by a beam that widens where the picture "
       "is bright, behind red, green and blue phosphor stripes. Curved adds the bulge, rounded corners and darker "
       "edges of an older set. It replaces Upscaling and Sharpness, and looks best on a 4K TV.",
       {"0", "1", "2"}, {"Off", "Flat", "Curved"}, "0"},
      {"PICTURE", "PORT_FPS", "Frame Rate",
       "The Xbox game picked 30 or 60 pictures a second by scene: 30 in replays and cut scenes. This aims for 60 "
       "everywhere.",
       {"60", "30"}, {"60 everywhere", "30 or 60 (Original)"}, "60"},
      {"ON SCREEN", "PORT_BUTTONS", "Button Prompts",
       "The buttons the game shows in its menus and on the field. PlayStation redraws the game's own glossy buttons "
       "in black with the DualSense's symbols, each where the pad has it: A becomes Cross, Start becomes Options. "
       "Xbox leaves the game's pictures as they are.",
       {"1", "0"}, {"PlayStation", "Xbox (Original)"}, "1"},
      {"ON SCREEN", "PORT_FPS_METER", "Frame Counter",
       "Basic shows the frame rate in the top-left corner while you play. Advanced adds the milliseconds a picture "
       "takes, a graph of the last four seconds, the resolution the game is drawn with and where the time goes.",
       {"0", "1", "2"}, {"Off", "Basic", "Advanced"}, "1"},
      {"HELP", "PORT_PERF_LOG", "Performance Log",
       "Writes where the game spends its time into the log file, to find the cause of a slowdown. It costs a little "
       "speed: leave it off unless you are asked for a log.",
       {"0", "1"}, {"Off", "On"}, "0"},
  };
  return rows;
}

// --------------------------------------------------------------------- data

Hub::~Hub() {
  if (progress_) progress_->cancel = true;
  if (job_.joinable()) job_.join();
  if (look_.joinable()) look_.join();
}

void Hub::Init(const Paths& paths, const Assets& assets, std::string version) {
  paths_ = paths;
  a_ = assets;
  version_ = std::move(version);
  Load();
}

void Hub::Load() {
  config_.clear();
  std::ifstream in(paths_.config);
  for (std::string line; std::getline(in, line);) {
    const size_t a = line.find_first_not_of(" \t");
    if (a == std::string::npos || line[a] == '#') continue;
    const size_t eq = line.find('=');
    if (eq == std::string::npos) continue;
    std::string k = line.substr(a, eq - a), v = line.substr(eq + 1);
    k.erase(k.find_last_not_of(" \t") + 1);
    v.erase(0, v.find_first_not_of(" \t"));
    v.erase(v.find_last_not_of(" \t\r") + 1);
    config_.emplace_back(k, v);
  }
  LoadSaves();
  state_ = install::Look(paths_.game);
  LookForIsos();
}

void Hub::LoadSaves() {
  save_items_.clear();
  backups_.clear();
  imports_.clear();
  std::error_code ec;
  const fs::path mine = paths_.save / "UserData" / kTitle;
  for (const auto& e : ListDir(mine)) {
    if (!e.is_directory(ec)) continue;
    SaveItem s;
    s.folder = e.path();
    s.name = SaveName(e.path());
    if (s.name.empty()) s.name = e.path().filename().string();
    s.kind = "Saved game";
    s.bytes = FolderBytes(e.path(), &s.files);
    s.modified = NewestIn(e.path());
    save_items_.push_back(std::move(s));
  }
  std::sort(save_items_.begin(), save_items_.end(), [](const SaveItem& a, const SaveItem& b) { return a.name < b.name; });
  for (const auto& e : ListDir(paths_.home / "SaveBackups")) {
    if (!e.is_directory(ec)) continue;
    Backup b;
    b.name = e.path().filename().string();
    b.bytes = FolderBytes(e.path(), &b.files);
    backups_.push_back(std::move(b));
  }
  // newest first (their names start with the date)
  std::sort(backups_.begin(), backups_.end(), [](const Backup& a, const Backup& b) { return a.name > b.name; });
  // Saves to bring in: the game's save folder as an Xbox or an emulator has it, on a drive or in Import.
  for (const fs::path& place : paths_.save_places) {
    for (const fs::path& sub : {fs::path(kTitle), fs::path("UDATA") / kTitle, fs::path("UserData") / kTitle,
                                fs::path("E") / "UDATA" / kTitle, fs::path()}) {
      const fs::path dir = sub.empty() ? place : place / sub;
      if (!IsDir(dir) || fs::equivalent(dir, mine, ec)) continue;
      const uint32_t n = SavesIn(dir);
      if (!n) continue;
      ImportSet s;
      s.folder = dir;
      s.where = Where(dir);
      s.saves = n;
      s.bytes = FolderBytes(dir, &s.files);
      imports_.push_back(std::move(s));
      break;
    }
  }
}

void Hub::BackUpSaves(const std::string& why) {
  const std::time_t now = std::time(nullptr);
  std::tm tm{};
  localtime_r(&now, &tm);
  char stamp[32];
  std::strftime(stamp, sizeof(stamp), "%Y-%m-%d %H-%M-%S", &tm);
  const fs::path root = paths_.home / "SaveBackups";
  fs::path dest = root / (std::string(stamp) + why);
  std::error_code ec;
  for (int k = 2; fs::exists(dest, ec); ++k) dest = root / (std::string(stamp) + why + " " + std::to_string(k));
  bool ok = true, any = false;
  for (const char* part : {"UserData", "TitleData"})
    if (IsDir(paths_.save / part)) ok = CopyInto(paths_.save / part, dest / part) && ok, any = true;
  if (!any) {
    if (why.empty()) Toast("There are no saves to back up yet");
  } else if (ok) {
    if (why.empty()) Toast("Saves backed up");
  } else {
    Toast("The backup couldn't be made");
    Play(Sound::kError);
  }
  LoadSaves();
}

void Hub::RestoreSaves(const Backup& b) {
  BackUpSaves(" (before restore)");
  bool ok = true;
  for (const char* part : {"UserData", "TitleData"}) {
    const fs::path from = paths_.home / "SaveBackups" / b.name / part;
    if (!IsDir(from)) continue;
    std::error_code ec;
    fs::remove_all(paths_.save / part, ec);
    ok = CopyInto(from, paths_.save / part) && ok;
  }
  if (ok) {
    Toast("Backup restored");
    Play(Sound::kOn);
  } else {
    Toast("Restoring didn't finish: your saves are in the newest backup");
    Play(Sound::kError);
  }
  LoadSaves();
  item_[kSavesTab] = 0;
}

void Hub::ImportSaves(const ImportSet& s) {
  BackUpSaves(" (before import)");
  if (CopyInto(s.folder, paths_.save / "UserData" / kTitle)) {
    Toast(Count(s.saves, "save", "saves") + " imported");
    Play(Sound::kOn);
  } else {
    Toast("Importing didn't finish: your own saves are in the newest backup");
    Play(Sound::kError);
  }
  LoadSaves();
}

std::string Hub::Value(const std::string& key, const std::string& fallback) const {
  for (const auto& [k, v] : config_)
    if (k == key) return v;
  return fallback;
}

void Hub::Save(const std::string& key, const std::string& value) {
  bool found = false;
  for (auto& [k, v] : config_)
    if (k == key) v = value, found = true;
  if (!found) config_.emplace_back(key, value);
  // The file: that key's line replaced, or added at the end. Other lines stay as they are.
  std::vector<std::string> lines;
  {
    std::ifstream in(paths_.config);
    for (std::string line; std::getline(in, line);) lines.push_back(line);
  }
  const std::string entry = key + "=" + value;
  bool done = false;
  for (std::string& l : lines) {
    const size_t first = l.find_first_not_of(" \t");
    const size_t eq = l.find('=');
    if (first == std::string::npos || eq == std::string::npos || l[first] == '#') continue;
    std::string k = l.substr(first, eq - first);
    k.erase(k.find_last_not_of(" \t") + 1);
    if (k == key) {
      l = entry;
      done = true;
      break;
    }
  }
  if (!done) lines.push_back(entry);
  std::error_code ec;
  fs::create_directories(paths_.config.parent_path(), ec);
  const fs::path tmp = paths_.config.string() + ".tmp";
  {
    std::ofstream out(tmp, std::ios::trunc);
    for (const std::string& l : lines) out << l << "\n";
  }
  fs::rename(tmp, paths_.config, ec);
}

// The ISOs, looked for on a thread of its own: a drive can take a moment to list, and each image's file list and
// game program are read.
void Hub::LookForIsos() {
  if (looking_) return;
  if (look_.joinable()) look_.join();
  looking_ = true;
  look_done_ = false;
  look_ = std::thread([this, places = paths_.iso_places] {
    std::vector<install::Iso> found = install::FindIsos(places);
    for (install::Iso& i : found) i.where = Where(i.file);
    std::lock_guard l(look_m_);
    looked_ = std::move(found);
    look_done_ = true;
  });
}

void Hub::StartInstall(const install::Iso& iso) {
  if (progress_) return;
  if (job_.joinable()) job_.join();
  progress_ = std::make_unique<install::Progress>();
  progress_->total = iso.total;
  progress_->file_count = uint32_t(iso.files.size());
  progress_->running = true;
  bar_ = 0;
  job_ = std::thread([iso, game = paths_.game, p = progress_.get()] { install::Install(iso, game, p); });
}

// Once a frame: what the threads have finished.
void Hub::PollJobs() {
  if (looking_) {
    std::lock_guard l(look_m_);
    if (look_done_) {
      isos_ = std::move(looked_);
      looked_.clear();
      looking_ = false;
      item_[kInstallTab] = std::clamp(item_[kInstallTab], 0, int(isos_.size()));
    }
  }
  if (progress_ && progress_->finished) {
    if (job_.joinable()) job_.join();
    const bool ok = progress_->ok;
    const std::string why = progress_->result;
    progress_.reset();
    confirm_ = nullptr;  // (a "stop installing?" still up)
    state_ = install::Look(paths_.game);
    if (ok && state_.Installed()) {
      Toast("The game is installed");
      Play(Sound::kOn);
      GoTo(kHome, -1);
    } else {
      Play(Sound::kError);
      Notice("The game isn't installed", why.empty() ? "The copy didn't finish. Try again." : why);
    }
  }
}

// ------------------------------------------------------------------ drawing

float Hub::Ease(float& v, float target, float speed) {
  v = v < -0.5f ? target : v + (target - v) * (1.0f - std::exp(-dt_ * speed));
  return v;
}

void Hub::Fade(int first_vertex, float alpha) {
  if (alpha >= 0.999f) return;
  for (int i = first_vertex; i < dl_->VtxBuffer.Size; ++i) {
    ImU32& c = dl_->VtxBuffer[i].col;
    c = WithAlpha(c, alpha);
  }
}

void Hub::Text(ImFont* f, float size, float x, float y, ImU32 col, const std::string& t, float align, float spacing) {
  if (!f) f = ImGui::GetFont();
  float px = x - TextWidth(f, size, t, spacing) * align;
  if (spacing <= 0) {
    dl_->AddText(f, size * s_, P(px, y), col, t.c_str());
    return;
  }
  // (letter by letter: a UTF-8 letter's bytes stay together)
  for (size_t i = 0; i < t.size();) {
    size_t n = 1;
    const unsigned char c = static_cast<unsigned char>(t[i]);
    if (c >= 0xF0) n = 4;
    else if (c >= 0xE0) n = 3;
    else if (c >= 0xC0) n = 2;
    const char* a = t.c_str() + i;
    const char* b = t.c_str() + std::min(t.size(), i + n);
    dl_->AddText(f, size * s_, P(px, y), col, a, b);
    px += f->CalcTextSizeA(size, FLT_MAX, 0, a, b).x + spacing;
    i += n;
  }
}

float Hub::TextWidth(ImFont* f, float size, const std::string& t, float spacing) const {
  if (!f) f = ImGui::GetFont();
  if (spacing <= 0) return f->CalcTextSizeA(size, FLT_MAX, 0, t.c_str()).x;
  float w = 0;
  for (size_t i = 0; i < t.size();) {
    size_t n = 1;
    const unsigned char c = static_cast<unsigned char>(t[i]);
    if (c >= 0xF0) n = 4;
    else if (c >= 0xE0) n = 3;
    else if (c >= 0xC0) n = 2;
    w += f->CalcTextSizeA(size, FLT_MAX, 0, t.c_str() + i, t.c_str() + std::min(t.size(), i + n)).x + spacing;
    i += n;
  }
  return t.empty() ? 0 : w - spacing;
}

std::string Hub::Fit(ImFont* f, float size, const std::string& t, float width) const {
  if (TextWidth(f, size, t) <= width) return t;
  std::string s = t;
  while (!s.empty() && TextWidth(f, size, s + "...") > width) {
    s.pop_back();
    while (!s.empty() && (static_cast<unsigned char>(s.back()) & 0xC0) == 0x80) s.pop_back();  // (whole UTF-8 letters)
  }
  return s + "...";
}

// Text broken into lines of at most `width`; returns the height used.
// Text wrapped to a width, a line per '\n' at least.
std::vector<std::string> Hub::WrapLines(ImFont* f, float size, float width, const std::string& t) {
  std::vector<std::string> lines;
  size_t start = 0;
  for (;;) {
    const size_t nl = t.find('\n', start);
    std::istringstream words(t.substr(start, nl == std::string::npos ? std::string::npos : nl - start));
    std::string word, cur;
    while (words >> word) {
      const std::string next = cur.empty() ? word : cur + " " + word;
      if (!cur.empty() && TextWidth(f, size, next) > width) {
        lines.push_back(cur);
        cur = word;
      } else {
        cur = next;
      }
    }
    if (!cur.empty()) lines.push_back(Fit(f, size, cur, width));
    if (nl == std::string::npos) break;
    start = nl + 1;
  }
  return lines;
}

float Hub::Wrapped(ImFont* f, float size, float x, float y, float width, ImU32 col, const std::string& t, float line) {
  float yy = y;
  for (const std::string& l : WrapLines(f, size, width, t)) Text(f, size, x, yy, col, l), yy += size * line;
  return yy - y;
}

void Hub::Rect(float x, float y, float w, float h, ImU32 col, float r) {
  dl_->AddRectFilled(P(x, y), P(x + w, y + h), col, r * s_);
}

namespace {
const ImFontGlyph* CapGlyph(ImFont* f) {
  ImFontBaked* baked = f->GetFontBaked(f->LegacySize);
  return baked ? baked->FindGlyphNoFallback('H') : nullptr;
}
}  // namespace

float Hub::CapMid(ImFont* f, float size) const {
  if (!f) f = ImGui::GetFont();
  const ImFontGlyph* g = CapGlyph(f);
  return g ? (g->Y0 + g->Y1) * 0.5f * size / f->LegacySize : size * 0.5f;
}

float Hub::Baseline(ImFont* f, float size) const {
  if (!f) f = ImGui::GetFont();
  const ImFontGlyph* g = CapGlyph(f);
  return g ? g->Y1 * size / f->LegacySize : size * 0.8f;
}

void Hub::TextMid(ImFont* f, float size, float x, float cy, ImU32 col, const std::string& t, float align,
                  float spacing) {
  Text(f, size, x, cy - CapMid(f, size), col, t, align, spacing);
}

// The DualSense's buttons: the pictures in hub/buttons (each drawn centred in
// its square, ps5/tools/hub_buttons.py), else drawn in one colour. `size` is
// the button's longer side: a face button's width, the options button's height.
const Image* Hub::ButtonPicture(uint32_t button, float size) const {
  if (size >= 96)
    if (auto it = a_.big.find(button); it != a_.big.end() && it->second) return &it->second;
  if (auto it = a_.buttons.find(button); it != a_.buttons.end() && it->second) return &it->second;
  return nullptr;
}

float Hub::GlyphWidth(uint32_t button, float size) const {
  if (const Image* img = ButtonPicture(button, size)) return size * img->fill_w / std::max(img->fill_w, img->fill_h);
  switch (button) {
    case kL1:
    case kR1: return size;
    case kOptions: return size * 26 / 22;
    default: return size;
  }
}

float Hub::Glyph(uint32_t button, float cx, float cy, ImU32 col, float size) {
  if (const Image* picture = ButtonPicture(button, size)) {
    const Image& img = *picture;
    const float h = size * 0.5f / std::max(img.fill_w, img.fill_h);
    dl_->AddImage(img.tex, P(cx - h, cy - h), P(cx + h, cy + h), ImVec2(0, 0), ImVec2(1, 1), col);
    return GlyphWidth(button, size);
  }
  const ImVec2 c = P(cx, cy);
  // (drawn: a face button 30 across, L1 / R1 40, the options button 22 tall)
  const float u = size / (button == kL1 || button == kR1 ? 40 : button == kOptions ? 22 : 30) * s_;
  const float R = 15 * u, k = 6.2f * u, t = 2.2f * u;
  switch (button) {
    case kCross:
    case kCircle:
    case kSquare:
    case kTriangle:
      dl_->AddCircle(c, R, col, 40, 1.6f * u);
      if (button == kCross) {
        dl_->AddLine(ImVec2(c.x - k, c.y - k), ImVec2(c.x + k, c.y + k), col, t);
        dl_->AddLine(ImVec2(c.x - k, c.y + k), ImVec2(c.x + k, c.y - k), col, t);
      } else if (button == kCircle) {
        dl_->AddCircle(c, k * 1.1f, col, 28, t);
      } else if (button == kSquare) {
        dl_->AddRect(ImVec2(c.x - k * 0.95f, c.y - k * 0.95f), ImVec2(c.x + k * 0.95f, c.y + k * 0.95f), col, 0, 0, t);
      } else {
        dl_->AddTriangle(ImVec2(c.x, c.y - k * 1.15f), ImVec2(c.x + k * 1.1f, c.y + k * 0.8f),
                         ImVec2(c.x - k * 1.1f, c.y + k * 0.8f), col, t);
      }
      break;
    case kLeft | kRight: {
      const float a = 7 * u, gap = 5 * u;
      dl_->AddTriangleFilled(ImVec2(c.x - gap, c.y - a), ImVec2(c.x - gap, c.y + a), ImVec2(c.x - gap - a * 1.2f, c.y), col);
      dl_->AddTriangleFilled(ImVec2(c.x + gap, c.y - a), ImVec2(c.x + gap, c.y + a), ImVec2(c.x + gap + a * 1.2f, c.y), col);
      break;
    }
    case kOptions:
      dl_->AddRect(ImVec2(c.x - 13 * u, c.y - 11 * u), ImVec2(c.x + 13 * u, c.y + 11 * u), col, 6 * u, 0, 1.6f * u);
      for (int i = -1; i <= 1; ++i)
        dl_->AddLine(ImVec2(c.x - 6 * u, c.y + i * 4.5f * u), ImVec2(c.x + 6 * u, c.y + i * 4.5f * u), col, 1.8f * u);
      break;
    case kR3:
      dl_->AddCircle(c, R, col, 40, 1.6f * u);
      dl_->AddCircleFilled(c, R - 4 * u, col, 40);
      TextMid(a_.body_bold, 13 * u / s_, cx, cy, Black(1), "R3", 0.5f);
      break;
    case kL1:
    case kR1:
      dl_->AddRect(ImVec2(c.x - 20 * u, c.y - 13 * u), ImVec2(c.x + 20 * u, c.y + 13 * u), col, 7 * u, 0, 1.6f * u);
      TextMid(a_.body_bold, 15 * u / s_, cx, cy, col, button == kL1 ? "L1" : "R1", 0.5f);
      break;
  }
  return GlyphWidth(button, size);
}

// One hint at the bottom, right-aligned at `right`: the button, then what it
// does, both centred on the hints' line.
float Hub::Hint(float right, uint32_t button, const char* label) {
  constexpr float kLine = 1022, kSize = 20, kButton = 28, kGap = 11, kBetween = 40;
  const float tw = TextWidth(a_.body_bold, kSize, label);
  const float gw = GlyphWidth(button, kButton);
  const float x = right - tw;
  TextMid(a_.body_bold, kSize, x, kLine, White(0.78f), label);
  Glyph(button, x - kGap - gw * 0.5f, kLine, White(0.9f), kButton);
  return x - kGap - gw - kBetween;
}

void Hub::PageTitle(const char* title, const std::string& subtitle) {
  Text(a_.display, 60, 112, 132, kText, title, 0, 1);
  Text(a_.body, 22, 114, 214, White(0.6f), subtitle);
}

void Hub::List(std::vector<Row>& rows, int sel, float rh, const std::function<void(int, float, float)>& draw) {
  const float hh = 50, view = kListView, x = kListX, w = kListW, y0 = kListY;
  float yy = 0;
  int sel_row = -1;
  for (size_t k = 0; k < rows.size(); ++k) {
    Row& r = rows[k];
    if (r.item < 0) {
      yy += k ? 14 : 0;
      r.y = yy;
      yy += hh;
    } else {
      r.y = yy;
      if (r.item == sel) sel_row = int(k);
      yy += rh;
    }
  }
  const float total = yy;
  if (sel_row < 0) return;
  // keep the focused row in view (with its heading, when it's the first under it)
  {
    float top = rows[size_t(sel_row)].y, bottom = top + rh;
    if (sel_row > 0 && rows[size_t(sel_row) - 1].item < 0) top = rows[size_t(sel_row) - 1].y;
    float target = scroll_px_;
    if (top < target) target = top;
    if (bottom > target + view) {
      // (to the first row or heading that keeps it in view: no row cut in half at the top)
      target = bottom - view;
      for (const Row& r : rows)
        if (r.y >= target - 0.5f) {
          target = r.y;
          break;
        }
    }
    scroll_px_ = std::clamp(target, 0.0f, std::max(0.0f, total - view));
  }
  Ease(scroll_f_, scroll_px_, 18);
  Ease(focus_y_, rows[size_t(sel_row)].y, 20);
  dl_->PushClipRect(P(0, y0 - 2), P(kW, y0 + view), true);
  const float push = press_ * 4;
  Rect(x + push, y0 + focus_y_ - scroll_f_ + push * 0.5f, w - push * 2, rh - 6 - push, kText, 10);
  for (size_t k = 0; k < rows.size(); ++k) {
    const Row& row = rows[k];
    const float ry = y0 + row.y - scroll_f_;
    if (ry < y0 - rh - 20 || ry > y0 + view + 20) continue;
    if (row.item < 0) {
      Text(a_.body_bold, 15, x + 24, ry + 20, White(0.45f), row.heading, 0, 3);
      continue;
    }
    const float over = std::clamp(1 - std::fabs(focus_y_ - row.y) / (rh * 0.7f), 0.0f, 1.0f);
    // (a thin line between rows that sit together)
    if (k + 1 < rows.size() && rows[k + 1].item >= 0)
      Rect(x + 24, ry + rh - 3, w - 48, 1, White(0.06f * (1 - over)));
    draw(row.item, ry, over);
  }
  dl_->PopClipRect();
  if (total > view) {  // where the list is
    const float bh = view * view / total;
    const float by = y0 + (view - bh) * scroll_f_ / (total - view);
    Rect(x + w + 16, y0, 3, view - 6, White(0.08f), 1.5f);
    Rect(x + w + 16, by, 3, bh - 6, White(0.5f), 1.5f);
  }
}

void Hub::Panel(const std::function<void(float, float, float)>& draw) {
  const int v0 = dl_->VtxBuffer.Size;
  draw(kPanelX + (1 - Smooth(panel_in_)) * 16, kPanelY, kPanelW);
  Fade(v0, Smooth(panel_in_));
}

float Hub::Facts(float x, float y, float w, const std::vector<std::pair<std::string, std::string>>& facts) {
  for (const auto& [k, v] : facts) {
    Text(a_.body_bold, 15, x, y + 5, White(0.45f), k, 0, 2.5f);
    y += std::max(44.0f, Wrapped(a_.body_bold, 22, x + 160, y, w - 160, White(0.82f), v) + 14);
  }
  return y;
}

void Hub::DrawBackdrop() {
  const ImVec2 size = ImGui::GetIO().DisplaySize;
  dl_->AddRectFilled(ImVec2(0, 0), size, Rgba(8, 9, 11));
  if (a_.hero) {
    // The picture covers the screen, slowly zooming in and out (a 50 s breath) and drifting sideways with the
    // pages. This cover is nearly white with its player right of the middle, so it sits a little further right
    // and the left side, where the logo and the lists go, is taken down to the background.
    const float breath = 0.5f - 0.5f * std::cos(time_ * 6.2832f / 50.0f);
    const float zoom = 1.04f + 0.06f * breath;
    Ease(hero_x_, (float(tab_) / float(kTabCount - 1) - 0.5f) * 0.024f, 3);
    const float sa = size.x / size.y, ia = a_.hero.width / a_.hero.height;
    float uw = 1, vh = 1;
    if (ia > sa) uw = sa / ia;
    else vh = ia / sa;
    uw /= zoom, vh /= zoom;
    const float cx = 0.5f - 0.11f * uw + hero_x_ + 0.004f * std::sin(time_ * 0.07f);
    const ImVec2 uv0(cx - uw * 0.5f, 0.42f - vh * 0.42f), uv1(cx + uw * 0.5f, 0.42f + vh * 0.58f);
    dl_->AddImage(a_.hero.tex, ImVec2(0, 0), size, uv0, uv1);
    // (what the picture's own left edge leaves open)
    if (uv0.x < 0) dl_->AddRectFilled(ImVec2(0, 0), ImVec2(size.x * (-uv0.x / (uv1.x - uv0.x)) + 1, size.y), Rgba(8, 9, 11));
  }
  {
    // the left side: solid, then letting the picture through
    const ImU32 c0 = Rgba(8, 9, 11, 255), c1 = Rgba(8, 9, 11, 224), c2 = Rgba(8, 9, 11, 102), c3 = Rgba(8, 9, 11, 0);
    const float x0 = P(250, 0).x, x1 = P(576, 0).x, x2 = P(902, 0).x, x3 = P(1190, 0).x;
    dl_->AddRectFilled(ImVec2(0, 0), ImVec2(x0, size.y), c0);
    dl_->AddRectFilledMultiColor(ImVec2(x0, 0), ImVec2(x1, size.y), c0, c1, c1, c0);
    dl_->AddRectFilledMultiColor(ImVec2(x1, 0), ImVec2(x2, size.y), c1, c2, c2, c1);
    dl_->AddRectFilledMultiColor(ImVec2(x2, 0), ImVec2(x3, size.y), c2, c3, c3, c2);
  }
  // The pages over it: the picture steps back (further than a dark picture needs to)
  Ease(shade_, tab_ == kHome ? 0.0f : 0.93f, 7);
  if (shade_ > 0.003f) dl_->AddRectFilled(ImVec2(0, 0), size, Rgba(5, 6, 8, int(shade_ * 255)));
  // the top bar and the bottom stay readable over a bright picture
  dl_->AddRectFilledMultiColor(ImVec2(0, 0), ImVec2(size.x, P(0, 230).y), Rgba(8, 9, 11, 210), Rgba(8, 9, 11, 210),
                               Rgba(8, 9, 11, 0), Rgba(8, 9, 11, 0));
  dl_->AddRectFilledMultiColor(ImVec2(0, P(0, 680).y), ImVec2(size.x, P(0, 1010).y), Rgba(8, 9, 11, 0), Rgba(8, 9, 11, 0),
                               Rgba(8, 9, 11, 245), Rgba(8, 9, 11, 245));
  dl_->AddRectFilled(ImVec2(0, P(0, 1010).y), size, Rgba(8, 9, 11, 245));
}

void Hub::DrawTopBar() {
  // the pages, between L1 and R1: the buttons centred on the names' capitals,
  // as far from the first and last names
  constexpr float kSize = 26, kSpacing = 2.2f, kGap = 40, kTop = 52, kButton = 42, kButtonGap = 22;
  const float cy = kTop + CapMid(a_.nav, kSize);
  float x = 112;
  const float l1 = GlyphWidth(kL1, kButton);
  Glyph(kL1, x + l1 * 0.5f, cy, White(0.55f), kButton);
  x += l1 + kButtonGap;
  float sel_x = 0, sel_w = 0;
  for (int i = 0; i < kTabCount; ++i) {
    const bool sel = i == tab_;
    const float w = TextWidth(a_.nav, kSize, kTabNames[i], kSpacing);
    Text(a_.nav, kSize, x, kTop, sel ? kText : White(0.5f), kTabNames[i], 0, kSpacing);
    if (sel) sel_x = x, sel_w = w;
    x += w + kGap;
  }
  x -= kGap;
  Glyph(kR1, x + kButtonGap + GlyphWidth(kR1, kButton) * 0.5f, cy, White(0.55f), kButton);
  // the underline, just under the names: it glides to the page, stretching on the way
  const float before = tab_x_;
  Ease(tab_x_, sel_x, 16);
  Ease(tab_w_, sel_w, 22);
  const float travel = std::min(60.0f, std::fabs(sel_x - before) * 0.25f);
  Rect(tab_x_ - travel * 0.5f, kTop + Baseline(a_.nav, kSize) + 4, tab_w_ + travel, 3, kAccent, 1.5f);
}

void Hub::DrawHints() {
  float r = 1808;
  if (confirm_) {
    if (confirm_yes_ != "OK") r = Hint(r, kCircle, "Cancel");
    r = Hint(r, kCross, confirm_yes_.c_str());
  } else if (progress_) {
    r = Hint(r, kCircle, "Stop");
  } else {
    if (tab_ != kHome && state_.Installed() && state_.xbe_ok) r = Hint(r, kOptions, "Start Game");
    if (tab_ != kHome) r = Hint(r, kCircle, "Home");
    switch (tab_) {
      case kHome: r = Hint(r, kCross, state_.Installed() ? "Start Game" : "Install Game"); break;
      case kInstallTab: r = Hint(r, kCross, item_[tab_] < int(isos_.size()) ? "Install" : "Look Again"); break;
      case kSettingsTab: r = Hint(r, kLeft | kRight, "Change"); break;
      case kSavesTab:
        if (item_[tab_] <= 1 + int(backups_.size()))
          r = Hint(r, kCross, item_[tab_] == 0 ? "Back Up" : item_[tab_] == 1 ? "Import" : "Restore");
        break;
    }
  }
  // a message (bottom left, rising in)
  if (toast_time_ > 0) {
    const float a = Smooth(std::min(toast_time_ * 3, (3.0f - toast_time_) * 6));
    const float w = TextWidth(a_.body_bold, 20, toast_) + 44;
    const float y = 1002 + (1 - a) * 14;
    Rect(112, y, w, 42, White(0.14f * a), 21);
    dl_->AddCircleFilled(P(132, y + 21), 4.5f * s_, WithAlpha(kAccent, a), 16);
    TextMid(a_.body_bold, 20, 146, y + 21, White(0.92f * a), toast_);
  }
}

// A question over everything (restore a backup?), rising in.
void Hub::DrawConfirm() {
  Ease(confirm_in_, confirm_ ? 1.0f : 0.0f, 14);
  if (confirm_in_ < 0.01f) return;
  const float a = Smooth(confirm_in_);
  const ImVec2 size = ImGui::GetIO().DisplaySize;
  dl_->AddRectFilled(ImVec2(0, 0), size, Black(0.6f * a));
  const float w = 760, x = (kW - w) * 0.5f;
  const int v0 = dl_->VtxBuffer.Size;
  const float y = 360 + (1 - a) * 30;
  // (its height: the text's lines, wrapped as Wrapped does)
  const int lines = int(WrapLines(a_.body, 22, w - 96, confirm_text_).size());
  const float h = 120 + lines * 22 * 1.4f + 48;
  Rect(x, y, w, h, Rgba(24, 25, 29), 16);
  dl_->AddRectFilled(P(x, y), P(x + 6, y + h), kAccent, 16 * s_, ImDrawFlags_RoundCornersLeft);
  Text(a_.display, 40, x + 48, y + 44, kText, confirm_title_);
  Wrapped(a_.body, 22, x + 48, y + 120, w - 96, White(0.72f), confirm_text_);
  Fade(v0, a);
}

// The copy from the ISO, over everything: how far it is.
void Hub::DrawProgress() {
  Ease(progress_in_, progress_ ? 1.0f : 0.0f, 14);
  if (progress_in_ < 0.01f || !progress_) return;
  const float a = Smooth(progress_in_);
  const ImVec2 size = ImGui::GetIO().DisplaySize;
  dl_->AddRectFilled(ImVec2(0, 0), size, Black(0.6f * a));
  const float w = 760, h = 300, x = (kW - w) * 0.5f, y = 380 + (1 - a) * 30;
  const int v0 = dl_->VtxBuffer.Size;
  const uint64_t done = progress_->done, total = std::max<uint64_t>(1, progress_->total);
  Ease(bar_, float(std::min(1.0, double(done) / double(total))), 6);
  Rect(x, y, w, h, Rgba(24, 25, 29), 16);
  dl_->AddRectFilled(P(x, y), P(x + 6, y + h), kAccent, 16 * s_, ImDrawFlags_RoundCornersLeft);
  Text(a_.display, 40, x + 48, y + 44, kText, "Installing");
  char pct[16];
  std::snprintf(pct, sizeof(pct), "%d%%", int(bar_ * 100 + 0.5f));
  Text(a_.display, 40, x + w - 48, y + 44, kText, pct, 1);
  Rect(x + 48, y + 132, w - 96, 8, White(0.12f), 4);
  if (bar_ > 0.004f) Rect(x + 48, y + 132, (w - 96) * bar_, 8, kAccent, 4);
  Text(a_.body_bold, 22, x + 48, y + 168, White(0.86f),
       Bytes(done) + " of " + Bytes(progress_->total) + "  \xC2\xB7  file " + std::to_string(progress_->file_no.load()) +
           " of " + std::to_string(progress_->file_count.load()));
  Text(a_.body, 20, x + 48, y + 206, White(0.6f), Fit(a_.body, 20, progress_->File(), w - 96));
  Text(a_.body, 20, x + 48, y + 246, White(0.6f), "Keep the drive plugged in until it is done.");
  Fade(v0, a);
}

// ------------------------------------------------------------------- pages

void Hub::DrawHome() {
  // first open: the logo rises in, then the button
  const float in_logo = Smooth((time_ - 0.15f) / 0.8f), in_btn = Smooth((time_ - 0.45f) / 0.6f);
  const float lx = 104, lw = 700;
  int v0 = dl_->VtxBuffer.Size;
  if (a_.logo) {
    const float lh = lw * a_.logo.height / a_.logo.width;
    const float ly = 862 - 36 - lh + (1 - in_logo) * 40;
    for (int i = 0; i < 8; ++i) {  // a soft shadow under it
      const float a = float(i) * 0.785f, d = 10;
      const float dx = std::cos(a) * d, dy = std::sin(a) * d + 8;
      dl_->AddImage(a_.logo.tex, P(lx + dx, ly + dy), P(lx + lw + dx, ly + lh + dy), ImVec2(0, 0), ImVec2(1, 1), Black(0.1f));
    }
    dl_->AddImage(a_.logo.tex, P(lx, ly), P(lx + lw, ly + lh));
  } else {
    Text(a_.display, 64, lx + 8, 640, kText, "SOFTDRINK");
    Text(a_.display, 96, lx + 8, 706, kText, "2K28");
  }
  Fade(v0, in_logo);

  // START GAME (INSTALL GAME until the game's files are there): breathes softly; pressed, it gives a little
  v0 = dl_->VtxBuffer.Size;
  const char* label = state_.Installed() ? "START GAME" : "INSTALL GAME";
  const float push = press_ * 6;
  const float bx = 112 + push, by = 862 + push + (1 - in_btn) * 24, bw = 420 - push * 2, bh = 84 - push * 2;
  const float pulse = 0.5f + 0.5f * std::sin(time_ * 2.4f);
  const float ring = 5 + 3 * pulse;
  dl_->AddRect(P(bx - ring, by - ring), P(bx + bw + ring, by + bh + ring), White(0.14f + 0.2f * pulse), (12 + ring) * s_, 0,
               2 * s_);
  Rect(bx, by, bw, bh, Mix(kText, kAccent, press_ * 0.9f), 12);
  const ImU32 ink = Mix(kInk, kText, press_);
  // the arrow and the words as one, centred in the button, the arrow on the words' capitals
  constexpr float kArrowW = 24, kArrowH = 28, kArrowGap = 20, kSize = 40, kSpacing = 2;
  const float cy = by + bh * 0.5f;
  const float tw = TextWidth(a_.display, kSize, label, kSpacing);
  const float tx = bx + (bw - (kArrowW + kArrowGap + tw)) * 0.5f;
  dl_->AddTriangleFilled(P(tx, cy - kArrowH * 0.5f), P(tx + kArrowW, cy), P(tx, cy + kArrowH * 0.5f), ink);
  TextMid(a_.display, kSize, tx + kArrowW + kArrowGap, cy, ink, label, 0, kSpacing);
  Fade(v0, in_btn);
}

void Hub::DrawInstall() {
  PageTitle("INSTALL", !state_.Installed() ? "The game isn't installed yet."
                       : !state_.xbe_ok ? "A different version of the game is installed. It won't start with this build."
                       : "The game is installed: " + Count(state_.files, "file", "files") + ", " + Bytes(state_.bytes) + ".");
  const int n = int(isos_.size());
  const int sel = item_[tab_] = std::clamp(item_[tab_], 0, n);
  std::vector<Row> rows;
  rows.push_back({-1, looking_ ? "LOOKING FOR ISO FILES..." : n ? "ISO FILES FOUND  " + std::to_string(n) : "NO ISO FILE FOUND"});
  for (int i = 0; i <= n; ++i) rows.push_back({i});
  const float x = kListX, w = kListW;
  List(rows, sel, 76, [&](int i, float ry, float over) {
    std::string name, sub;
    if (i < n) {
      const install::Iso& iso = isos_[size_t(i)];
      name = iso.file.filename().string();
      sub = iso.where + "  \xC2\xB7  " + Bytes(iso.bytes) + "  \xC2\xB7  " +
            (iso.xbe_ok ? "SOFTDRINK 2K28, right for this build" : iso.has_xbe ? "another game or version" : "not a game disc");
      // (a tick for the one that fits)
      if (iso.xbe_ok) {
        const ImU32 c = Mix(kAccent, kInk, over);
        dl_->AddLine(P(x + w - 50, ry + 35), P(x + w - 41, ry + 44), c, 3 * s_);
        dl_->AddLine(P(x + w - 41, ry + 44), P(x + w - 24, ry + 26), c, 3 * s_);
      }
    } else {
      name = "Look Again", sub = "After plugging in a drive or copying an ISO over";
    }
    Text(a_.body_bold, 24, x + 24, ry + 9, Mix(White(0.94f), kInk, over), Fit(a_.body_bold, 24, name, w - 120));
    Text(a_.body, 18, x + 24, ry + 41, Mix(White(0.5f), Black(0.6f), over), Fit(a_.body, 18, sub, w - 120));
  });
  Panel([&](float px, float py, float pw) {
    if (sel < n) {
      const install::Iso& iso = isos_[size_t(sel)];
      Text(a_.display, 44, px, py, kText, iso.xbe_ok ? "Install From This ISO" : "Not For This Build");
      py += 72;
      py += Wrapped(a_.body, 22, px, py, pw, White(0.68f),
                    iso.xbe_ok ? "Copies the game out of the ISO onto this PS5. It takes a few minutes. The ISO is "
                                 "only read: nothing in it is changed, and your saves are not touched."
                               : "This build plays one exact SOFTDRINK 2K28 game program, and this ISO has a different "
                                 "one, so the game would not start from it.") + 26;
      Facts(px, py, pw,
            {{"FROM", iso.where}, {"FILES", std::to_string(iso.files.size())}, {"SIZE", Bytes(iso.total)}});
    } else {
      Text(a_.display, 44, px, py, kText, "Add Your ISO");
      py += 72;
      py += Wrapped(a_.body, 22, px, py, pw, White(0.68f),
                    "Build your SOFTDRINK 2K28 ISO with 2K5 Mod Studio, then put the file where this PS5 can see it:") + 20;
      for (const char* step : {"On a USB drive (exFAT), plugged into the PS5", "Or copied to /data/SOFTDRINK2K28 on the PS5"}) {
        dl_->AddCircleFilled(P(px + 8, py + 14), 5 * s_, kAccent, 16);
        py += Wrapped(a_.body_bold, 22, px + 30, py, pw - 30, White(0.86f), step) + 12;
      }
      Wrapped(a_.body, 22, px, py + 10, pw, White(0.68f), "Then press Look Again. The ISO is only read, never changed.");
    }
  });
}

int Hub::SettingIndex(const Setting& r) const {
  const std::string v = Value(r.key, r.fallback);
  for (size_t k = 0; k < r.values.size(); ++k)
    if (v == r.values[k]) return int(k);
  for (size_t k = 0; k < r.values.size(); ++k)
    if (std::string(r.fallback) == r.values[k]) return int(k);
  return 0;
}

void Hub::DrawSettings() {
  PageTitle("SETTINGS", "Saved as you change them. They take effect when the game starts.");
  const auto& set = Settings();
  const int sel = std::clamp(item_[tab_], 0, int(set.size()) - 1);
  std::vector<Row> rows;
  for (int i = 0; i < int(set.size()); ++i) {
    if (i == 0 || std::strcmp(set[size_t(i)].section, set[size_t(i) - 1].section)) rows.push_back({-1, set[size_t(i)].section});
    rows.push_back({i});
  }
  const float x = kListX, w = kListW;
  List(rows, sel, 54, [&](int i, float yy, float over) {
    const auto& r = set[size_t(i)];
    const float cy = yy + 24;  // (the row's middle: its highlight is 48 tall)
    TextMid(a_.body_bold, 23, x + 24, cy, Mix(White(0.92f), kInk, over), r.label);
    const std::string v = r.labels[size_t(SettingIndex(r))];
    if (i == sel) {
      // the value slides in from the side it was changed toward
      const float vr = x + w - 46;
      const float slide = (1 - Smooth(value_in_)) * 18 * value_dir_;
      const int v0 = dl_->VtxBuffer.Size;
      TextMid(a_.body_bold, 23, vr + slide, cy, kInk, v, 1);
      Fade(v0, 0.25f + 0.75f * Smooth(value_in_));
      const float vl = vr - TextWidth(a_.body_bold, 23, v) - 18;
      const float nudge_l = value_dir_ < 0 ? (1 - Smooth(value_in_)) * 6 : 0;
      const float nudge_r = value_dir_ > 0 ? (1 - Smooth(value_in_)) * 6 : 0;
      dl_->AddTriangleFilled(P(vl - nudge_l, cy - 7), P(vl - nudge_l, cy + 7), P(vl - 9 - nudge_l, cy), Black(0.75f * over));
      dl_->AddTriangleFilled(P(vr + 14 + nudge_r, cy - 7), P(vr + 14 + nudge_r, cy + 7), P(vr + 23 + nudge_r, cy),
                             Black(0.75f * over));
    } else {
      TextMid(a_.body, 23, x + w - 24, cy, Mix(White(0.6f), kInk, over), v, 1);
    }
  });
  // the focused setting, explained
  const auto& r = set[size_t(sel)];
  Panel([&](float px, float py, float pw) {
    Text(a_.display, 44, px, py, kText, r.label);
    py += 72;
    py += Wrapped(a_.body, 23, px, py, pw, White(0.68f), r.help);
    py += 34;
    const int cur = SettingIndex(r);
    for (int k = 0; k < int(r.labels.size()); ++k) {
      const bool c = k == cur;
      const float pop = c ? 1 + 0.6f * (1 - Smooth(value_in_)) : 1;
      if (c) dl_->AddCircleFilled(P(px + 8, py + 14), 6 * pop * s_, kAccent, 20);
      else dl_->AddCircle(P(px + 8, py + 14), 5.5f * s_, White(0.3f), 20, 1.5f * s_);
      TextMid(c ? a_.body_bold : a_.body, 22, px + 30, py + 14, c ? kText : White(0.5f), r.labels[size_t(k)]);
      py += 42;
    }
  });
}

void Hub::DrawSaves() {
  PageTitle("SAVES", Count(save_items_.size(), "save", "saves") + ", " + Count(backups_.size(), "backup", "backups") + ".");
  const int nb = int(backups_.size()), nf = int(save_items_.size());
  const int n = 2 + nb + nf;
  const int sel = item_[tab_] = std::clamp(item_[tab_], 0, n - 1);
  std::vector<Row> rows;
  rows.push_back({-1, "BACKUPS"});
  for (int i = 0; i < 2 + nb; ++i) rows.push_back({i});
  if (nf) {
    rows.push_back({-1, "YOUR SAVES  " + std::to_string(nf)});
    for (int i = 0; i < nf; ++i) rows.push_back({2 + nb + i});
  }
  const float x = kListX, w = kListW;
  List(rows, sel, 76, [&](int i, float ry, float over) {
    std::string name, sub;
    const ImU32 c = Mix(White(0.9f), kInk, over);
    if (i == 0) {
      name = "Back Up Now", sub = "Copies your saves into SaveBackups";
      Rect(x + w - 24 - 26, ry + 34, 26, 3, c, 1.5f);  // (a plus sign)
      Rect(x + w - 24 - 14.5f, ry + 22.5f, 3, 26, c, 1.5f);
    } else if (i == 1) {
      name = "Import Saves";
      sub = imports_.empty() ? "From a USB drive or the Import folder"
                             : Count(imports_[0].saves, "save", "saves") + " found: " + imports_[0].where;
      Rect(x + w - 24 - 14.5f, ry + 20, 3, 24, c, 1.5f);  // (an arrow down into a tray)
      dl_->AddTriangleFilled(P(x + w - 24 - 22, ry + 36), P(x + w - 24 - 4, ry + 36), P(x + w - 24 - 13, ry + 47), c);
      Rect(x + w - 24 - 26, ry + 50, 26, 3, c, 1.5f);
    } else if (i < 2 + nb) {
      const Backup& b = backups_[size_t(i - 2)];
      name = b.name, sub = Count(b.files, "file", "files") + "  \xC2\xB7  " + Bytes(b.bytes);
    } else {
      const SaveItem& f = save_items_[size_t(i - 2 - nb)];
      name = f.name, sub = f.kind + "  \xC2\xB7  " + Bytes(f.bytes) + "  \xC2\xB7  " + Date(f.modified);
    }
    Text(a_.body_bold, 24, x + 24, ry + 9, Mix(White(0.94f), kInk, over), Fit(a_.body_bold, 24, name, w - 120));
    Text(a_.body, 18, x + 24, ry + 41, Mix(White(0.5f), Black(0.6f), over), Fit(a_.body, 18, sub, w - 120));
  });
  Panel([&](float px, float py, float pw) {
    if (sel == 0) {
      Text(a_.display, 44, px, py, kText, "Back Up Now");
      Wrapped(a_.body, 22, px, py + 72, pw, White(0.68f),
              "Copies all of your saves into SaveBackups, named by the date and time: your VIP profiles, franchises, "
              "rosters and settings.");
    } else if (sel == 1) {
      Text(a_.display, 44, px, py, kText, "Import Saves");
      py += 72;
      py += Wrapped(a_.body, 22, px, py, pw, White(0.68f),
                    "Brings in saves from an Xbox or an emulator. Put the game's save folder, 53450030 (it is in "
                    "UDATA), on a USB drive or in /data/SOFTDRINK2K28/Import, then press Import.") + 16;
      py += Wrapped(a_.body, 22, px, py, pw, White(0.68f),
                    "The saves you have now are backed up first. A save made on another console may be refused by "
                    "the game.") + 26;
      if (!imports_.empty())
        Facts(px, py, pw, {{"FOUND", Count(imports_[0].saves, "save", "saves")}, {"ON", imports_[0].where},
                           {"SIZE", Bytes(imports_[0].bytes)}});
    } else if (sel < 2 + nb) {
      const Backup& b = backups_[size_t(sel - 2)];
      py += Wrapped(a_.display, 44, px, py, pw, kText, b.name, 1.15f) + 22;
      py = Facts(px, py, pw, {{"FILES", std::to_string(b.files)}, {"SIZE", Bytes(b.bytes)}});
      Wrapped(a_.body, 21, px, py + 20, pw, White(0.64f),
              "Restoring puts these saves back. The saves you have now are backed up first.");
    } else {
      const SaveItem& f = save_items_[size_t(sel - 2 - nb)];
      py += Wrapped(a_.display, 44, px, py, pw, kText, f.name, 1.15f) + 22;
      Facts(px, py, pw,
            {{"TYPE", f.kind}, {"FILES", std::to_string(f.files)}, {"SIZE", Bytes(f.bytes)}, {"CHANGED", Date(f.modified)}});
    }
  });
}

namespace {
struct Control {
  const char* section;
  uint32_t button;
  const char* name;   // on the DualSense
  const char* xbox;   // what the game calls it
  const char* help;
};
// Which of the original Xbox's buttons each DualSense button is: the port's fixed layout (host_ps5.c). The game shows
// PlayStation buttons (the texture pack in mods/playstation) unless Button Prompts is set to Xbox.
const Control kControls[] = {
    {"BUTTONS", kCross, "Cross", "A", "A on the Xbox, the green button. In the menus it selects."},
    {"BUTTONS", kCircle, "Circle", "B", "B on the Xbox, the red button. In the menus it goes back."},
    {"BUTTONS", kSquare, "Square", "X", "X on the Xbox, the blue button."},
    {"BUTTONS", kTriangle, "Triangle", "Y", "Y on the Xbox, the yellow button."},
    {"SHOULDERS", kL1, "L1", "Black", "The Xbox's small black button."},
    {"SHOULDERS", kR1, "R1", "White", "The Xbox's small white button."},
    {"SHOULDERS", kL2, "L2", "Left trigger", "The Xbox's left trigger, which the original game shows as L."},
    {"SHOULDERS", kR2, "R2", "Right trigger", "The Xbox's right trigger, which the original game shows as R."},
    {"MENU", kOptions, "Options", "Start", "Start on the Xbox. It pauses the game."},
    {"MENU", kTouch, "Touch Pad", "Back", "Back on the Xbox. Press the touch pad."},
};
constexpr int kControlCount = int(sizeof(kControls) / sizeof(kControls[0]));
}  // namespace

void Hub::DrawControls() {
  PageTitle("CONTROLS", "Which Xbox button each of yours is. The game shows PlayStation buttons unless Button Prompts says Xbox.");
  const int sel = item_[tab_] = std::clamp(item_[tab_], 0, kControlCount - 1);
  std::vector<Row> rows;
  for (int i = 0; i < kControlCount; ++i) {
    if (i == 0 || std::strcmp(kControls[i].section, kControls[i - 1].section)) rows.push_back({-1, kControls[i].section});
    rows.push_back({i});
  }
  const float x = kListX, w = kListW;
  List(rows, sel, 54, [&](int i, float yy, float over) {
    const Control& c = kControls[i];
    const float cy = yy + 24;
    Glyph(c.button, x + 24 + 17, cy, Mix(White(0.92f), kInk, over), 34);
    TextMid(a_.body_bold, 23, x + 24 + 52, cy, Mix(White(0.92f), kInk, over), c.name);
    TextMid(a_.body, 23, x + w - 24, cy, Mix(White(0.6f), Rgba(60, 62, 66), over), c.xbox, 1);
  });
  const Control& c = kControls[sel];
  Panel([&](float px, float py, float pw) {
    const float gw = GlyphWidth(c.button, 132);
    Glyph(c.button, px + gw * 0.5f, py + 72, kText, 132);
    py += 168;
    Text(a_.display, 44, px, py, kText, c.name);
    Wrapped(a_.body, 23, px, py + 72, pw, White(0.68f), c.help);
  });
}

void Hub::DrawAbout() {
  PageTitle("ABOUT", "SOFTDRINK 2K28 for PlayStation 5" + (version_.empty() ? "" : "  \xC2\xB7  Build " + version_));
  struct Credit {
    const char* who;
    const char* what;
  };
  const Credit people[] = {
      {"Soft Drink TV", "Made SOFTDRINK 2K28 and 2K5 Mod Studio: the 2026 season this plays, with its teams, players, "
                        "uniforms, stadiums and menus."},
      {"@elripalda", "Brought it to PlayStation 5: the PS5 port and this hub."},
      {"xboxrecomp", "The static recompiler and runtime that turn the original Xbox game into a native program."},
      {"The mod's sources", "nflverse, OpenStreetMap, Wikipedia, extract-xiso and the others listed in 2K5 Mod "
                            "Studio's notice."},
  };
  float y = 276;
  for (const Credit& c : people) {
    Text(a_.display, 32, 112, y, kText, c.who);
    y += 46;
    y += Wrapped(a_.body, 21, 112, y, 860, White(0.64f), c.what) + 36;
  }
  const float px = kPanelX;
  float py = 286;
  Text(a_.body_bold, 15, px, py, White(0.5f), "BUILT WITH", 0, 3);
  py += 40;
  const char* parts[] = {"PS5 Payload SDK", "Mesa RADV (Vulkan)", "SDL", "Dear ImGui and stb_image", "glslang",
                         "Oswald and Inter fonts (SIL Open Font License)"};
  for (const char* part : parts) {
    Text(a_.body, 21, px, py, White(0.8f), part);
    py += 36;
  }
  py += 30;
  Text(a_.body_bold, 15, px, py, White(0.5f), "PLEASE NOTE", 0, 3);
  py += 40;
  Wrapped(a_.body, 19, px, py, 680, White(0.6f),
          "An unofficial fan project, not affiliated with or endorsed by the NFL, its teams or players, ESPN, 2K, "
          "Sega, Visual Concepts, Microsoft or Sony. All names belong to their owners. No game files are included: "
          "you need your own SOFTDRINK 2K28 ISO.");
}

// --------------------------------------------------------------- behaviour

int Hub::Items() const {
  switch (tab_) {
    case kInstallTab: return int(isos_.size()) + 1;
    case kSettingsTab: return int(Settings().size());
    case kSavesTab: return 2 + int(backups_.size()) + int(save_items_.size());
    case kControlsTab: return kControlCount;
    default: return 0;
  }
}

void Hub::Activate(int dir) {
  const int item = item_[tab_];
  switch (tab_) {
    case kInstallTab: {
      if (item >= int(isos_.size())) {
        state_ = install::Look(paths_.game);
        LookForIsos();
        Play(Sound::kSelect);
        break;
      }
      const install::Iso iso = isos_[size_t(item)];
      if (!iso.xbe_ok) {
        Play(Sound::kError);
        Notice(iso.has_xbe ? "This ISO isn't for this build" : "This isn't a game disc",
               iso.has_xbe ? "This build plays one exact SOFTDRINK 2K28 game program, and this ISO has a different one, "
                             "so the game would not start from it. Use the SOFTDRINK 2K28 ISO this build was made for."
                           : "There is no game program (default.xbe) in this ISO.");
        break;
      }
      Play(Sound::kSelect);
      Confirm("Install from this ISO?",
              "Copies the game (" + Bytes(iso.total) + ") onto this PS5. It takes a few minutes." +
                  (state_.Installed() ? " The game that is installed now is replaced." : "") +
                  " Your saves and the ISO are not touched.",
              "Install", [this, iso] { StartInstall(iso); });
      break;
    }
    case kSettingsTab: {
      const auto& r = Settings()[size_t(item)];
      const int n = int(r.values.size());
      const int idx = (SettingIndex(r) + dir + n) % n;
      Save(r.key, r.values[size_t(idx)]);
      value_in_ = 0;
      value_dir_ = float(dir);
      Play(Sound::kSelect);
      break;
    }
    case kSavesTab: {
      if (item == 0) {
        BackUpSaves("");
        Play(Sound::kSelect);
      } else if (item == 1) {
        LoadSaves();  // (a drive plugged in since)
        if (imports_.empty()) {
          Play(Sound::kError);
          Notice("No saves found to import",
                 "Put the game's save folder, 53450030 (it is in UDATA on an Xbox), on a USB drive or in "
                 "/data/SOFTDRINK2K28/Import, then press Import again.");
        } else {
          const ImportSet s = imports_[0];
          Play(Sound::kSelect);
          Confirm("Import these saves?",
                  Count(s.saves, "save", "saves") + " from " + (s.where == "USB drive" ? "the USB drive" : "the Import folder") +
                      " are copied in. A save of yours with the same name is replaced. The saves you have now are "
                      "backed up first, so nothing is lost.",
                  "Import", [this, s] { ImportSaves(s); });
        }
      } else if (item - 2 < int(backups_.size())) {
        const Backup b = backups_[size_t(item - 2)];
        Play(Sound::kSelect);
        Confirm("Restore this backup?", "Your saves are replaced by the ones from " + b.name +
                                            ". The saves you have now are backed up first, so nothing is lost.",
                "Restore", [this, b] { RestoreSaves(b); });
      }
      break;
    }
  }
}

void Hub::Navigate(const Pad& pad) {
  const uint32_t p = pad.pressed;
  if (leaving_) return;
  if (confirm_) {  // a question: Cross does it, Circle doesn't
    if ((p & kCross) && confirm_in_ > 0.6f) {  // (not before it has been seen)
      auto action = std::move(confirm_);
      confirm_ = nullptr;
      action();
    } else if ((p & kCircle) && confirm_in_ > 0.6f && confirm_yes_ != "OK") {
      confirm_ = nullptr;
      Play(Sound::kBack);
    }
    return;
  }
  if (progress_) {  // installing: nothing but stopping it
    if (p & kCircle) {
      Play(Sound::kSelect);
      Confirm("Stop installing?", "The copy stops and the game is not installed. You can start it again any time.",
              "Stop", [this] {
                if (progress_) progress_->cancel = true;
              });
    }
    return;
  }
  // START GAME: once the game is installed
  auto start = [&] {
    state_ = install::Look(paths_.game);
    if (!state_.Installed()) {
      GoTo(kInstallTab, 1);
      Play(Sound::kPage);
      if (tab_ == kInstallTab) Toast("Install the game first");
    } else if (!state_.xbe_ok) {
      Play(Sound::kError);
      Notice("A different version is installed",
             "This build plays one exact SOFTDRINK 2K28 game program, and the one in GameData is different, so the "
             "game would not start. Install from the SOFTDRINK 2K28 ISO this build was made for.");
    } else {
      press_ = 1, launch_ = true;
    }
  };
  if (p & kOptions) {
    start();
    return;
  }
  if (p & (kL1 | kR1)) {
    GoTo((tab_ + ((p & kR1) ? 1 : kTabCount - 1)) % kTabCount, (p & kR1) ? 1.0f : -1.0f);
    Play(Sound::kPage);
    return;
  }
  if ((p & kCircle) && tab_ != kHome) {
    GoTo(kHome, -1);
    Play(Sound::kBack);
    return;
  }
  if (tab_ == kHome) {
    if (p & kCross) start();
    return;
  }
  const int n = Items();
  if (n == 0) return;
  int& sel = item_[tab_];
  const int before = sel;
  if (p & kUp) sel = (sel + n - 1) % n;
  if (p & kDown) sel = (sel + 1) % n;
  if (sel != before) Play(Sound::kMove);
  switch (tab_) {
    case kSettingsTab:
      if (p & kLeft) Activate(-1);
      if (p & (kRight | kCross)) Activate(1);
      if (p & (kLeft | kRight | kCross)) press_ = 0.6f;
      break;
    case kInstallTab:
    case kSavesTab:
      if (p & kCross) press_ = 1, Activate(0);
      break;
  }
}

void Hub::GoTo(int tab, float dir) {
  if (tab == tab_) return;
  tab_ = tab;
  scroll_f_ = -1;
  scroll_px_ = 0;
  focus_y_ = -1;  // (the highlight starts where the page's row is)
  page_in_ = 0;
  page_dir_ = dir;
  panel_in_ = 1;
  panel_item_ = item_[tab_];
  // (what these pages show can change while the hub is open: looked at again)
  if (tab == kSavesTab) LoadSaves();
  if (tab == kInstallTab) {
    state_ = install::Look(paths_.game);
    LookForIsos();
  }
}

bool Hub::Draw(const Pad& pad, float dt) {
  dt_ = std::clamp(dt, 0.0f, 0.1f);
  time_ += dt_;
  toast_time_ = std::max(0.0f, toast_time_ - dt_);
  PollJobs();
  Navigate(pad);
  if (launch_ && !leaving_) {
    leaving_ = true, press_ = 1;
    Play(Sound::kStart);
  }
  if (item_[tab_] != panel_item_) panel_item_ = item_[tab_], panel_in_ = 0;
  Ease(panel_in_, 1, 10);
  Ease(value_in_, 1, 12);
  Ease(press_, 0, 9);
  const ImVec2 size = ImGui::GetIO().DisplaySize;
  s_ = std::min(size.x / kW, size.y / kH);
  ox_ = (size.x - kW * s_) * 0.5f;
  oy_ = (size.y - kH * s_) * 0.5f;
  dl_ = ImGui::GetForegroundDrawList();
  DrawBackdrop();
  DrawTopBar();
  // the page slides in from the side it came from, fading up
  Ease(page_in_, 1, 11);
  const int first = dl_->VtxBuffer.Size;
  const float shift = (1 - page_in_) * 48 * page_dir_;
  ox_ += shift * s_;
  switch (tab_) {
    case kHome: DrawHome(); break;
    case kInstallTab: DrawInstall(); break;
    case kSettingsTab: DrawSettings(); break;
    case kSavesTab: DrawSaves(); break;
    case kControlsTab: DrawControls(); break;
    case kAboutTab: DrawAbout(); break;
  }
  ox_ -= shift * s_;
  Fade(first, Smooth(page_in_));
  DrawHints();
  DrawProgress();
  DrawConfirm();
  // opening: up from black; START GAME: down to black
  const float open = Smooth(time_ / 0.7f);
  if (leaving_) leave_ = std::min(1.0f, leave_ + dt_ / 0.6f);
  const float black = std::max(1 - open, Smooth(leave_));
  if (black > 0.002f) dl_->AddRectFilled(ImVec2(0, 0), size, Black(black));
  return leaving_ && leave_ >= 1;
}

}  // namespace softdrink::hub
