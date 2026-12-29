// SOFTDRINK 2K28 PS5 - Dear ImGui on the Vulkan device's overlay hook, shared by the hub (hub_host.cpp) and the frame
// counter that is drawn over the game (hud.cpp). Made the first time either draws and kept for the app's life.
#pragma once

#include <filesystem>

#include "d3d8_vk.h"
#include "imgui.h"

namespace softdrink::hub {

struct CoreFonts {
  ImFont* display = nullptr;    // Oswald Bold
  ImFont* nav = nullptr;        // Oswald SemiBold
  ImFont* body = nullptr;       // Inter Regular
  ImFont* body_bold = nullptr;  // Inter SemiBold
};

// Starts a frame of the overlay: ImGui, its Vulkan backend and the fonts (assets/fonts) are made at the first call.
// dt: seconds since the last frame either drew.
const CoreFonts& CoreBegin(const D3D8VkOverlayFrame* f, const std::filesystem::path& assets, float* dt);
// Ends it: what was drawn goes into the overlay's pass.
void CoreEnd(const D3D8VkOverlayFrame* f);

}  // namespace softdrink::hub
