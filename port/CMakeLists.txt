cmake_minimum_required(VERSION 3.20)
# SOFTDRINK 2K28 (ESPN NFL 2K5, Xbox) -- Windows bring-up host.
# src/recomp/gen holds C lifted from the player's own executable: never commit it.
project(nfl2k28_recomp C CXX)
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
add_compile_definitions(WIN32_LEAN_AND_MEAN NOMINMAX
    # The image ends at 0x01677000; the runtime's own memory starts above it.
    XBOX_RUNTIME_BASE=0x01680000u
    # Checks while the game is being brought up: a call that leaves the guest stack wrong names itself in the log.
    RECOMP_ESP_CHECK RECOMP_FELL_OFF_LOG
    # Lifted returns note where they go: the mod's detours can return past their call site.
    RECOMP_RET_TRACK
    # Where the mod's code starts: a detour there that pushes an address and returns into it has jumped.
    RECOMP_CAVE_BASE=0x014BA000u
    # The game's registers in one block, handed to each translated function (patch_reg_block.py).
    RECOMP_REG_BLOCK)
set(XBOXRECOMP_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../recomp/defjam-ps5/tools/xboxrecomp" CACHE PATH "Toolkit")
set(XBOXRECOMP_SDL3 OFF CACHE BOOL "" FORCE)
add_subdirectory(${XBOXRECOMP_DIR} ${CMAKE_BINARY_DIR}/xboxrecomp)
file(GLOB GEN CONFIGURE_DEPENDS "src/recomp/gen/*.c")
add_executable(${PROJECT_NAME} src/main.c src/threads.c src/logpipe.c src/peek.c src/input.c src/recomp_manual.c src/video.c src/frame_meter.c src/port_common.c
    src/hooks/ac97_bm.c src/hooks/nv2a_regs.c ${GEN})
target_include_directories(${PROJECT_NAME} PRIVATE src src/recomp ${XBOXRECOMP_DIR}/include
    ${XBOXRECOMP_DIR}/src/platform ${XBOXRECOMP_DIR}/src/d3d ${XBOXRECOMP_DIR}/src/nv2a ${XBOXRECOMP_DIR}/src/kernel)
target_link_libraries(${PROJECT_NAME} PRIVATE xboxrecomp d3d11 dxgi dxguid xinput winmm dbghelp shell32)
target_compile_options(${PROJECT_NAME} PRIVATE /bigobj /Zi)
# Fixed load address and no identical-code folding, so a crash names the right guest function.
target_link_options(${PROJECT_NAME} PRIVATE /DEBUG /LARGEADDRESSAWARE /DYNAMICBASE:NO /OPT:NOICF
    /MAP:${CMAKE_BINARY_DIR}/nfl2k28_recomp.map)

# Bodies this large defeat the optimiser (one took over ten minutes); build them without it.
# Three files with functions of 10,000 instructions and more: over ten minutes each with the registers marked unaliased.
set_source_files_properties(src/recomp/gen/recomp_0086.c src/recomp/gen/recomp_0112.c src/recomp/gen/recomp_0121.c
    PROPERTIES COMPILE_DEFINITIONS RECOMP_NO_RESTRICT)
set(NOOPT "" CACHE STRING "Generated files to build unoptimised, e.g. recomp_0070.c;recomp_0071.c")
foreach(f ${NOOPT})
    set_source_files_properties(src/recomp/gen/${f} PROPERTIES COMPILE_OPTIONS "/Od;/Ob0")
endforeach()
