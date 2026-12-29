// SOFTDRINK 2K28 PS5 - the frame counter drawn over the game, in the hub's style: its fonts, its one orange, dark
// glass. Two sizes:
//
//   Basic      the rate, top left: "60 FPS"
//   Advanced   the rate and the milliseconds a picture takes, a graph of the last four seconds against the 16.7 ms
//              a picture has at 60 a second, and what the picture is: the size it is drawn with, the TV's size and
//              what scales one to the other, anti-aliasing and texture filtering, the slowest one in a hundred, the
//              drawing thread's own work, its wait for the graphics chip, draw calls
//
// The numbers are the frame meter's (port/src/frame_meter.c); this only draws them, through the Vulkan device's
// overlay hook, so nothing is added to the game's own picture and screenshots of the picture stay clean.
#include "hud.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <string>

#include "d3d8_vk.h"
#include "frame_stats.h"
#include "hub_core.h"
#include "hub_style.h"
#include "imgui.h"

namespace {

using namespace softdrink::hub;

struct Hud {
  int mode = 0;
  std::string assets = "hub", effect;
  unsigned width = 0, height = 0, samples = 1;
  int aniso = 1, target_fps = 60;
};
Hud hud;

struct Pen {
  ImDrawList* dl;
  float s;  // the screen against 1080 lines
  ImVec2 P(float x, float y) const { return ImVec2(x * s, y * s); }
};

float Width(ImFont* f, float size, const char* t, float spacing = 0) {
  if (!f) f = ImGui::GetFont();
  float w = f->CalcTextSizeA(size, FLT_MAX, 0, t).x;
  if (spacing > 0) w += spacing * float(std::strlen(t) > 0 ? std::strlen(t) - 1 : 0);
  return w;
}

// The middle of the font's capitals below the top of its line (text is placed by its line's top).
float CapMid(ImFont* f, float size) {
  if (!f) f = ImGui::GetFont();
  ImFontBaked* baked = f->GetFontBaked(f->LegacySize);
  const ImFontGlyph* g = baked ? baked->FindGlyphNoFallback('H') : nullptr;
  return g ? (g->Y0 + g->Y1) * 0.5f * size / f->LegacySize : size * 0.5f;
}

// Text with its capitals' middle at cy. align: 0 from x on, 1 ending at x. spacing: between letters (labels; ASCII).
void Put(const Pen& p, ImFont* f, float size, float x, float cy, ImU32 col, const char* t, float align = 0,
         float spacing = 0) {
  if (!f) f = ImGui::GetFont();
  float px = x - Width(f, size, t, spacing) * align;
  const float y = cy - CapMid(f, size);
  if (spacing <= 0) {
    p.dl->AddText(f, size * p.s, p.P(px, y), col, t);
    return;
  }
  for (const char* c = t; *c; ++c) {
    p.dl->AddText(f, size * p.s, p.P(px, y), col, c, c + 1);
    px += f->CalcTextSizeA(size, FLT_MAX, 0, c, c + 1).x + spacing;
  }
}

constexpr float kX = 40, kY = 34;           // the counter's corner, in the 1920x1080 grid
const ImU32 kGlass = IM_COL32(12, 13, 16, 236);
const ImU32 kEdge = IM_COL32(255, 255, 255, 26);

void Glass(const Pen& p, float x, float y, float w, float h, float round) {
  p.dl->AddRectFilled(p.P(x, y), p.P(x + w, y + h), kGlass, round * p.s);
  p.dl->AddRect(p.P(x, y), p.P(x + w, y + h), kEdge, round * p.s, 0, std::max(1.0f, p.s));
}

void Basic(const Pen& p, const CoreFonts& a, const FrameMeterStats& st) {
  char num[16];
  std::snprintf(num, sizeof num, "%.0f", st.fps);
  const float nw = Width(a.display, 30, num), lw = Width(a.body_bold, 13, "FPS", 1.6f);
  const float w = 18 + nw + 9 + lw + 18, h = 46;
  Glass(p, kX, kY, w, h, 10);
  p.dl->AddRectFilled(p.P(kX, kY + 11), p.P(kX + 3, kY + h - 11), kAccent, 1.5f * p.s);
  Put(p, a.display, 30, kX + 18, kY + h * 0.5f, kText, num);
  Put(p, a.body_bold, 13, kX + 18 + nw + 9, kY + h * 0.5f + 5.5f, White(0.6f), "FPS", 0, 1.6f);
}

void Row(const Pen& p, const CoreFonts& a, float x, float w, float cy, const char* label, const char* value) {
  Put(p, a.body_bold, 12, x, cy, White(0.5f), label, 0, 1.3f);
  Put(p, a.body_bold, 15.5f, x + w, cy, kText, value, 1);
}

void Advanced(const Pen& p, const CoreFonts& a, const FrameMeterStats& st, unsigned tv_w, unsigned tv_h) {
  constexpr float kW = 372, kPad = 20, kGraphH = 74, kRow = 26;
  constexpr int kRows = 8;
  const float inner = kW - 2 * kPad;
  const float h = kPad + 44 + 16 + kGraphH + 18 + kRow * kRows + kPad - 8;
  char t[96];
  Glass(p, kX, kY, kW, h, 14);

  // the rate, and the milliseconds a picture takes
  float x = kX + kPad, y = kY + kPad;
  std::snprintf(t, sizeof t, "%.0f", st.fps);
  const float nw = Width(a.display, 44, t);
  Put(p, a.display, 44, x, y + 22, kText, t);
  Put(p, a.body_bold, 13, x + nw + 10, y + 22 + 9, White(0.6f), "FPS", 0, 1.6f);
  std::snprintf(t, sizeof t, "%.1f", st.ms);
  const float mw = Width(a.body_bold, 13, "MS", 1.6f);
  Put(p, a.body_bold, 13, x + inner, y + 22 + 9, White(0.6f), "MS", 1, 1.6f);
  Put(p, a.nav, 28, x + inner - mw - 8, y + 22 + 3, White(0.92f), t, 1);
  y += 44 + 16;

  // the graph: the last 240 pictures, 0 to 33.3 ms, a line where 60 a second is
  {
    constexpr int kN = 240;
    constexpr float kTop = 33.34f;
    static float ms[kN];
    static ImVec2 pts[kN + 2];
    const unsigned n = frame_meter_history(ms, kN);
    const float x0 = x, x1 = x + inner, y0 = y, y1 = y + kGraphH;
    p.dl->AddRectFilled(p.P(x0, y0), p.P(x1, y1), IM_COL32(255, 255, 255, 14), 6 * p.s);
    const float y60 = y1 - kGraphH * (16.67f / kTop);
    p.dl->AddLine(p.P(x0, y60), p.P(x1, y60), White(0.22f), std::max(1.0f, p.s));
    if (n > 1) {
      const float step = inner / float(kN - 1), start = x1 - step * float(n - 1);
      bool late = false;
      for (unsigned i = 0; i < n; ++i) {
        const float v = std::min(ms[i], kTop);
        late = late || ms[i] > 18.5f;
        pts[i] = p.P(start + step * float(i), y1 - 1.5f - (kGraphH - 3) * (v / kTop));
      }
      // filled under the line, the line on top
      for (unsigned i = 0; i + 1 < n; ++i) {
        const ImVec2 q[4] = {pts[i], pts[i + 1], ImVec2(pts[i + 1].x, y1 * p.s), ImVec2(pts[i].x, y1 * p.s)};
        p.dl->AddConvexPolyFilled(q, 4, WithAlpha(kAccent, 0.16f));
      }
      p.dl->AddPolyline(pts, int(n), kAccent, 0, std::max(1.5f, 1.8f * p.s));
      (void)late;
    }
    // (the scale, over the line so it reads on a busy graph)
    Put(p, a.body_bold, 10.5f, x0 + 7, y60 - 9, White(0.55f), "16.7 ms");
    Put(p, a.body_bold, 10.5f, x0 + 7, y0 + 10, White(0.55f), "33.3 ms");
    y += kGraphH + 18;
  }

  // what the picture is, and where the time goes
  float cy = y + 8;
  std::snprintf(t, sizeof t, "%u \xC3\x97 %u", hud.width, hud.height);
  Row(p, a, x, inner, cy, "RESOLUTION", t);
  cy += kRow;
  if (!hud.effect.empty()) std::snprintf(t, sizeof t, "%u \xC3\x97 %u  \xC2\xB7  %s", tv_w, tv_h, hud.effect.c_str());
  else std::snprintf(t, sizeof t, "%u \xC3\x97 %u", tv_w, tv_h);
  Row(p, a, x, inner, cy, "TV", t);
  cy += kRow;
  if (hud.samples > 1) std::snprintf(t, sizeof t, "%ux MSAA", hud.samples);
  else std::snprintf(t, sizeof t, "Off");
  Row(p, a, x, inner, cy, "ANTI-ALIASING", t);
  cy += kRow;
  if (hud.aniso > 1) std::snprintf(t, sizeof t, "%dx", hud.aniso);
  else std::snprintf(t, sizeof t, "Off");
  Row(p, a, x, inner, cy, "TEXTURE FILTERING", t);
  cy += kRow;
  p.dl->AddLine(p.P(x, cy - kRow * 0.5f), p.P(x + inner, cy - kRow * 0.5f), White(0.08f), std::max(1.0f, p.s));
  std::snprintf(t, sizeof t, "%.0f fps", st.low_fps);
  Row(p, a, x, inner, cy, "1% LOW", t);
  cy += kRow;
  std::snprintf(t, sizeof t, "%.1f ms", st.worst_ms);
  Row(p, a, x, inner, cy, "SLOWEST", t);
  cy += kRow;
  if (st.have_gpu) std::snprintf(t, sizeof t, "%.1f ms  \xC2\xB7  %.1f ms", st.work_ms, st.gpu_ms);
  else std::snprintf(t, sizeof t, "%.1f ms", st.work_ms);
  Row(p, a, x, inner, cy, st.have_gpu ? "GAME / GPU WAIT" : "GAME", t);
  cy += kRow;
  std::snprintf(t, sizeof t, "%u", st.draws);
  Row(p, a, x, inner, cy, "DRAW CALLS", t);
}

int Active(void*) { return hud.mode != 0; }

void Draw(const D3D8VkOverlayFrame* f, void*) {
  const CoreFonts& a = CoreBegin(f, hud.assets, nullptr);
  FrameMeterStats st;
  frame_meter_stats(&st);
  if (st.frames) {
    const Pen p{ImGui::GetForegroundDrawList(), float(f->height) / 1080.0f};
    if (hud.mode >= 2) Advanced(p, a, st, f->width, f->height);
    else Basic(p, a, st);
  }
  CoreEnd(f);
}

}  // namespace

extern "C" void hud_show(const HudInfo* info) {
  if (!info || !info->mode) {
    hud.mode = 0;
    d3d8_vk_set_overlay(nullptr);
    return;
  }
  hud.assets = info->assets ? info->assets : "hub";
  hud.effect = info->effect ? info->effect : "";
  hud.width = info->width, hud.height = info->height, hud.samples = info->samples;
  hud.aniso = info->aniso, hud.target_fps = info->target_fps;
  hud.mode = info->mode;
  const D3D8VkOverlay overlay = {Active, Draw, nullptr};
  d3d8_vk_set_overlay(&overlay);
}
