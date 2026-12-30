cmake_minimum_required(VERSION 3.20)
project(GameCheatKit LANGUAGES C CXX)

cmake_policy(SET CMP0091 NEW)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")

if(NOT WIN32)
  message(FATAL_ERROR "These templates target Windows (MSVC). For Linux see references/02 section 5.")
endif()

set(COMMON_MSVC /W4 /permissive- /utf-8 /EHa)
add_compile_definitions(_WIN32_WINNT=0x0A00 WINVER=0x0A00 NOMINMAX)

# ---------------------------------------------------------------------------
# 1) External overlay (no third-party deps)
#    cmake -S templates -B build-ext -A x64
#    cmake --build build-ext --config Release
# ---------------------------------------------------------------------------
add_executable(external_overlay external_overlay.cpp external_core.cpp)
target_compile_options(external_overlay PRIVATE
  $<$<CXX_COMPILER_ID:MSVC>:${COMMON_MSVC}>
  $<$<CXX_COMPILER_ID:MSVC>:/O2 /GL /LTCG>)
target_link_libraries(external_overlay PRIVATE user32 gdi32)

# ---------------------------------------------------------------------------
# 2) Internal DLL (optional; needs Dear ImGui + MinHook sources)
#    git clone --depth 1 https://github.com/ocornut/imgui.git third_party/imgui
#    git clone --depth 1 https://github.com/TsudaKageyu/minhook.git third_party/minhook
#    cmake -S templates -B build-int -A x64 -DBUILD_INTERNAL=ON ^
#          -DIMGUI_DIR=${CMAKE_SOURCE_DIR}/third_party/imgui ^
#          -DMINHOOK_DIR=${CMAKE_SOURCE_DIR}/third_party/minhook
#    cmake --build build-int --config Release
# ---------------------------------------------------------------------------
option(BUILD_INTERNAL "Build internal_dll (requires IMGUI_DIR and MINHOOK_DIR)" OFF)
if(BUILD_INTERNAL)
  if(NOT IMGUI_DIR OR NOT MINHOOK_DIR)
    message(FATAL_ERROR "Set -DIMGUI_DIR=... and -DMINHOOK_DIR=... when BUILD_INTERNAL=ON")
  endif()
  add_library(internal_dll SHARED
    internal_dll.cpp
    "${IMGUI_DIR}/imgui.cpp"
    "${IMGUI_DIR}/imgui_draw.cpp"
    "${IMGUI_DIR}/imgui_tables.cpp"
    "${IMGUI_DIR}/imgui_widgets.cpp"
    "${IMGUI_DIR}/backends/imgui_impl_win32.cpp"
    "${IMGUI_DIR}/backends/imgui_impl_dx11.cpp"
    "${MINHOOK_DIR}/src/hook.c"
    "${MINHOOK_DIR}/src/buffer.c"
    "${MINHOOK_DIR}/src/trampoline.c"
    "${MINHOOK_DIR}/src/hde/hde64.c")
  target_include_directories(internal_dll PRIVATE
    "${IMGUI_DIR}" "${IMGUI_DIR}/backends" "${MINHOOK_DIR}/include")
  target_compile_options(internal_dll PRIVATE
    $<$<COMPILE_LANGUAGE:CXX>:$<$<CXX_COMPILER_ID:MSVC>:${COMMON_MSVC}>>
    $<$<COMPILE_LANGUAGE:C>:$<$<C_COMPILER_ID:MSVC>:/utf-8>>
    $<$<CXX_COMPILER_ID:MSVC>:/O2 /GL /LTCG>)
  target_link_libraries(internal_dll PRIVATE d3d11 dxgi user32 gdi32)
  set_target_properties(internal_dll PROPERTIES
    PREFIX "" OUTPUT_NAME "RenderService")
endif()
