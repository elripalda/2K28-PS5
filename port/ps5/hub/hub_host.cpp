// SOFTDRINK 2K28 PS5 - the hub on the screen (see hub_ui.h): drawn with Dear ImGui through the Vulkan device's
// overlay hook (d3d8_vk.h), before the game starts. The controller comes from the host (ps5_hub_pad), the menu
// sounds go out through SDL, as the game's own sound does later.
#include "hub_host.h"

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include <SDL3/SDL.h>
#include <vulkan/vulkan.h>

#include "d3d8_vk.h"
#include "hub_core.h"
#include "hub_sfx.h"
#include "hub_ui.h"
#include "imgui.h"
#include "imgui_impl_vulkan.h"
#include "imgui_internal.h"  // ImGui::RegisterUserTexture, for the hub's pictures

#define STB_IMAGE_IMPLEMENTATION
#define STB_IMAGE_STATIC
#define STBI_ONLY_PNG
#define STBI_ONLY_JPEG
#include "stb_image.h"

extern "C" void d3d8_PresentFrame(void);

namespace {

using namespace softdrink::hub;
namespace fs = std::filesystem;

struct State {
  HubPaths p{};
  Hub hub;
  bool ready = false, done = false;
  unsigned drawn = 0;  // frames the overlay drew
  // the pad
  uint32_t pad_last = 0;
  bool pad_first = true;
  Uint64 repeat_at = 0;
  // the menu sounds
  SDL_AudioStream* audio = nullptr;
  std::vector<float> sfx[8];
};
State* g;

std::vector<fs::path> Split(const char* list) {
  std::vector<fs::path> out;
  std::string s = list ? list : "";
  size_t at = 0;
  while (at <= s.size()) {
    const size_t end = s.find(':', at);
    const std::string part = s.substr(at, end == std::string::npos ? std::string::npos : end - at);
    if (!part.empty()) out.emplace_back(part);
    if (end == std::string::npos) break;
    at = end + 1;
  }
  return out;
}

// The pad, with what was already held when the hub opened ignored, and held directions repeating (after 0.4 s,
// every 0.09 s).
Pad ReadPad() {
  constexpr uint32_t kDirs = kUp | kDown | kLeft | kRight;
  const uint32_t b = ps5_hub_pad();
  const Uint64 now = SDL_GetTicks();
  Pad p;
  p.held = b;
  p.pressed = b & ~g->pad_last;
  if (b & kDirs) {
    if ((b & kDirs) != (g->pad_last & kDirs)) {
      g->repeat_at = now + 400;
    } else if (now >= g->repeat_at) {
      p.pressed |= b & kDirs;
      g->repeat_at = now + 90;
    }
  }
  g->pad_last = b;
  if (g->pad_first) {
    g->pad_first = false;
    p.pressed = 0;
  }
  return p;
}

Image LoadPicture(const fs::path& file) {
  int w = 0, h = 0, n = 0;
  unsigned char* px = stbi_load(file.string().c_str(), &w, &h, &n, 4);
  if (!px) {
    std::fprintf(stderr, "[HUB] no picture at %s\n", file.string().c_str());
    return {};
  }
  // (kept for the app's life: a frame that is still being drawn may name it)
  ImTextureData* tex = IM_NEW(ImTextureData)();
  tex->Create(ImTextureFormat_RGBA32, w, h);
  std::memcpy(tex->GetPixels(), px, size_t(w) * size_t(h) * 4);
  tex->UseColors = true;
  ImGui::RegisterUserTexture(tex);
  Image img;
  img.tex = tex->GetTexRef();
  img.ok = true;
  img.width = float(w), img.height = float(h);
  MeasureFill(img, px, w, h);
  stbi_image_free(px);
  return img;
}

ImFont* LoadFont(const fs::path& file, float size) {
  std::error_code ec;
  if (!fs::is_regular_file(file, ec)) {
    std::fprintf(stderr, "[HUB] no font at %s\n", file.string().c_str());
    return nullptr;
  }
  ImFontConfig cfg;
  cfg.OversampleH = 2;
  return ImGui::GetIO().Fonts->AddFontFromFileTTF(file.string().c_str(), size, &cfg);
}

// ImGui itself, shared with the frame counter (hub_core.h).
struct Core {
  bool made = false;
  uint32_t generation = 0;
  Uint64 last_ns = 0;
  CoreFonts fonts;
};
Core core;

void InitBackend(const D3D8VkOverlayFrame* f) {
  ImGui_ImplVulkan_InitInfo info = {};
  info.ApiVersion = VK_API_VERSION_1_1;
  info.Instance = static_cast<VkInstance>(f->instance);
  info.PhysicalDevice = static_cast<VkPhysicalDevice>(f->physical_device);
  info.Device = static_cast<VkDevice>(f->device);
  info.QueueFamily = f->queue_family;
  info.Queue = static_cast<VkQueue>(f->queue);
  info.DescriptorPoolSize = IMGUI_IMPL_VULKAN_MINIMUM_IMAGE_SAMPLER_POOL_SIZE + 64;
  info.MinImageCount = 2;
  info.ImageCount = f->image_count < 2 ? 2 : f->image_count;
  info.PipelineInfoMain.RenderPass = static_cast<VkRenderPass>(f->render_pass);
  ImGui_ImplVulkan_Init(&info);
  core.generation = f->generation;
}

}  // namespace

namespace softdrink::hub {

const CoreFonts& CoreBegin(const D3D8VkOverlayFrame* f, const fs::path& assets, float* dt) {
  if (!core.made) {
    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
    ImGuiIO& io = ImGui::GetIO();
    io.IniFilename = nullptr;
    io.LogFilename = nullptr;
    InitBackend(f);
    // Sized for the 4K screen (what draws with them scales them to the display).
    CoreFonts& a = core.fonts;
    a.display = LoadFont(assets / "fonts" / "oswald-latin-700-normal.ttf", 72.0f * 2);
    a.nav = LoadFont(assets / "fonts" / "oswald-latin-600-normal.ttf", 34.0f * 2);
    a.body = LoadFont(assets / "fonts" / "inter-latin-400-normal.ttf", 26.0f * 2);
    a.body_bold = LoadFont(assets / "fonts" / "inter-latin-600-normal.ttf", 26.0f * 2);
    if (!a.display || !a.nav || !a.body || !a.body_bold) io.Fonts->AddFontDefault();
    core.made = true;
    std::fprintf(stderr, "[HUB] Dear ImGui %s on Vulkan, %ux%u\n", IMGUI_VERSION, f->width, f->height);
  } else if (f->generation != core.generation) {
    // The window's image has another format: the pipelines were built for the old pass.
    ImGui_ImplVulkan_Shutdown();
    InitBackend(f);
  }
  ImGuiIO& io = ImGui::GetIO();
  const Uint64 now = SDL_GetTicksNS();
  io.DisplaySize = ImVec2(float(f->width), float(f->height));
  io.DisplayFramebufferScale = ImVec2(1, 1);
  io.DeltaTime = core.last_ns ? float(double(now - core.last_ns) / 1e9) : 1.0f / 60.0f;
  if (io.DeltaTime < 0.0001f) io.DeltaTime = 0.0001f;
  if (io.DeltaTime > 0.25f) io.DeltaTime = 0.25f;
  core.last_ns = now;
  ImGui_ImplVulkan_NewFrame();
  ImGui::NewFrame();
  if (dt) *dt = io.DeltaTime;
  return core.fonts;
}

void CoreEnd(const D3D8VkOverlayFrame* f) {
  ImGui::Render();
  ImGui_ImplVulkan_RenderDrawData(ImGui::GetDrawData(), static_cast<VkCommandBuffer>(f->command_buffer));
}

}  // namespace softdrink::hub

namespace {

// The hub's first frame: the pictures, the hub itself.
void Setup(const CoreFonts& fonts) {
  const fs::path dir = g->p.assets ? g->p.assets : "hub";
  Assets a;
  a.display = fonts.display, a.nav = fonts.nav, a.body = fonts.body, a.body_bold = fonts.body_bold;
  a.logo = LoadPicture(dir / "logo.png");
  a.hero = LoadPicture(dir / "hero.jpg");
  // the button pictures (hub/buttons/<name>.png; drawn ones where missing)
  const std::pair<uint32_t, const char*> names[] = {
      {kCross, "Cross"}, {kCircle, "Circle"}, {kSquare, "Square"}, {kTriangle, "Triangle"}, {kL1, "L1"}, {kR1, "R1"},
      {kL2, "L2"}, {kR2, "R2"}, {kOptions, "Options"}, {kTouch, "Touch Pad"}, {kLeft | kRight, "D-Pad"}, {kR3, "R3"}};
  for (const auto& [b, n] : names)
    if (Image img = LoadPicture(dir / "buttons" / (std::string(n) + ".png"))) a.buttons[b] = img;
  for (const auto& [b, n] : names)
    if (b & (kCross | kCircle | kSquare | kTriangle | kL1 | kR1 | kL2 | kR2 | kOptions | kTouch))
      if (Image img = LoadPicture(dir / "buttons" / "big" / (std::string(n) + ".png"))) a.big[b] = img;

  Paths paths;
  paths.game = g->p.game ? g->p.game : "";
  paths.save = g->p.save ? g->p.save : "";
  paths.home = g->p.home ? g->p.home : "";
  paths.config = g->p.config ? g->p.config : "";
  paths.iso_places = Split(g->p.iso_places);
  paths.save_places = Split(g->p.save_places);
  g->hub.Init(paths, a, g->p.version ? g->p.version : "");
  Audio hooks;
  hooks.sfx = [](Sound s) {
    const int k = int(s);
    if (!g->audio || k < 0 || k >= 8) return;
    if (g->sfx[k].empty()) g->sfx[k] = SynthSound(s);
    // (the newest sound wins: quick presses don't queue up behind each other)
    SDL_ClearAudioStream(g->audio);
    SDL_PutAudioStreamData(g->audio, g->sfx[k].data(), int(g->sfx[k].size() * sizeof(float)));
  };
  g->hub.SetAudio(std::move(hooks));
  g->ready = true;
}

int Active(void*) { return g && !g->done; }

void Draw(const D3D8VkOverlayFrame* f, void*) {
  if (!g || g->done) return;
  float dt = 0;
  const CoreFonts& fonts = CoreBegin(f, g->p.assets ? g->p.assets : "hub", &dt);
  if (!g->ready) Setup(fonts);
  const bool go = g->hub.Draw(ReadPad(), dt);
  CoreEnd(f);
  g->drawn++;
  if (go) g->done = true;
}

}  // namespace

extern "C" void hub_run(const HubPaths* paths) {
  g = new State;
  g->p = *paths;
  const D3D8VkOverlay overlay = {Active, Draw, nullptr};
  d3d8_vk_set_overlay(&overlay);
  {
    const char* off = SDL_getenv("PORT_HUB_SOUND");
    if (!(off && *off == '0') && SDL_InitSubSystem(SDL_INIT_AUDIO)) {
      const SDL_AudioSpec spec = {SDL_AUDIO_F32, 2, 48000};
      g->audio = SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &spec, nullptr, nullptr);
      if (g->audio) SDL_ResumeAudioStreamDevice(g->audio);
      else std::fprintf(stderr, "[HUB] no sound for the menu: %s\n", SDL_GetError());
    }
  }
  std::fprintf(stderr, "[HUB] shown\n");
  Uint64 next = SDL_GetTicksNS();
  for (unsigned frame = 0; !g->done; ++frame) {
    d3d8_PresentFrame();
    if (frame == 180 && !g->drawn) {  // (three seconds and nothing drew it: no screen)
      std::fprintf(stderr, "[HUB] there is no screen to show the hub on: starting the game\n");
      break;
    }
    // 60 pictures a second, whatever the display does
    next += 16666667;
    const Uint64 now = SDL_GetTicksNS();
    if (next > now) SDL_DelayNS(next - now);
    else next = now;
  }
  d3d8_vk_set_overlay(nullptr);
  d3d8_PresentFrame();  // (a frame without it: black, until the game draws)
  if (g->audio) {
    SDL_Delay(250);     // (the start sound's tail)
    SDL_DestroyAudioStream(g->audio);
  }
  std::fprintf(stderr, "[HUB] closed after %u pictures\n", g->drawn);
  State* old = g;
  g = nullptr;
  delete old;           // (the hub's threads end here; ImGui and its pictures stay for the app's life)
}
