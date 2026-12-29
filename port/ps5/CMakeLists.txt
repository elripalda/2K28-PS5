cmake_minimum_required(VERSION 3.20)
# SOFTDRINK 2K28 for the PS5, configured and built by build.sh (in Ubuntu). The translated game is compiled by gen.sh
# and linked from its objects; package.sh does the final link with the graphics driver and makes the app folder.
project(nfl2k28_ps5 C CXX)
set(CMAKE_C_STANDARD 11)
set(ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../..")
set(DEFJAM "${ROOT}/recomp/defjam-ps5")
set(XBOXRECOMP_DIR "${DEFJAM}/tools/xboxrecomp")
set(GEN_OBJ "" CACHE PATH "Objects of the translated game (gen.sh)")
# As the Windows build (port/CMakeLists.txt)
add_compile_definitions(XBOX_RUNTIME_BASE=0x01680000u RECOMP_ESP_CHECK RECOMP_FELL_OFF_LOG RECOMP_RET_TRACK RECOMP_CAVE_BASE=0x014BA000u RECOMP_REG_BLOCK)
set(XBOXRECOMP_SDL3 ON CACHE BOOL "" FORCE)
# ps5.cmake lists the Def Jam sources that call Vulkan; the entry points are generated from this port's instead.
set(DEFJAM_PS5_DIR_OVERRIDE "${DEFJAM}/ps5")
include("${CMAKE_CURRENT_SOURCE_DIR}/ps5.cmake")
add_subdirectory(${XBOXRECOMP_DIR} ${CMAKE_BINARY_DIR}/xboxrecomp)
find_package(SDL3 REQUIRED CONFIG)
file(GLOB GEN CONFIGURE_DEPENDS "${GEN_OBJ}/*.o")
# The hub (hub/, from the Hub Kit) is drawn with Dear ImGui through the Vulkan device's overlay hook.
set(IMGUI_DIR "${CMAKE_CURRENT_SOURCE_DIR}/third_party/imgui")
add_library(hub_imgui STATIC ${IMGUI_DIR}/imgui.cpp ${IMGUI_DIR}/imgui_draw.cpp ${IMGUI_DIR}/imgui_tables.cpp
    ${IMGUI_DIR}/imgui_widgets.cpp ${IMGUI_DIR}/backends/imgui_impl_vulkan.cpp)
target_include_directories(hub_imgui PUBLIC ${IMGUI_DIR} ${IMGUI_DIR}/backends)
target_compile_definitions(hub_imgui PUBLIC IMGUI_DISABLE_DEBUG_TOOLS IMGUI_DISABLE_DEMO_WINDOWS IMGUI_DISABLE_DEFAULT_SHELL_FUNCTIONS)
target_link_libraries(hub_imgui PUBLIC Vulkan::Vulkan)
set_target_properties(hub_imgui PROPERTIES CXX_STANDARD 20)
add_executable(nfl2k28 main_ps5.c host_ps5.c ${DEFJAM}/ps5/src/ps5_libc_compat.c ${DEFJAM}/ps5/src/ps5_profile.c
    ${DEFJAM}/ps5/src/ps5_gamewatch.c ../src/port_common.c ../src/recomp_manual.c ../src/frame_meter.c
    ../src/hooks/ac97_bm.c ../src/hooks/nv2a_regs.c
    post_fx.c third_party/fsr1/fsr1_text.c
    hub/hub_host.cpp hub/hub_ui.cpp hub/hub_install.cpp hub/hub_sfx.cpp hub/hud.cpp ${GEN})
set_target_properties(nfl2k28 PROPERTIES CXX_STANDARD 20 CXX_STANDARD_REQUIRED ON)
set_source_files_properties(${GEN} PROPERTIES EXTERNAL_OBJECT TRUE GENERATED TRUE)
target_include_directories(nfl2k28 PRIVATE ../src ../src/recomp ${XBOXRECOMP_DIR}/include ${XBOXRECOMP_DIR}/src/platform
    ${XBOXRECOMP_DIR}/src/d3d ${XBOXRECOMP_DIR}/src/nv2a ${XBOXRECOMP_DIR}/src/input ${XBOXRECOMP_DIR}/src/kernel
    hub third_party/stb)
target_compile_options(nfl2k28 PRIVATE -fno-strict-aliasing -fwrapv -ffp-contract=off)
target_link_libraries(nfl2k28 PRIVATE xboxrecomp hub_imgui SDL3::SDL3 Vulkan::Vulkan SceUserService ScePad SceSystemService SceAudioOut ps5platform pthread m)
