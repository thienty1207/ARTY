# The pose spike's JNI bridge to libyuv (SPEC-003, ADR-028). Built only with -Party.poseSpike=true.
cmake_minimum_required(VERSION 3.22.1)
project(arty_yuv LANGUAGES C CXX)

if(NOT LIBYUV_DIR OR NOT EXISTS "${LIBYUV_DIR}/include/libyuv.h")
  message(FATAL_ERROR "libyuv sources are missing: run scripts/prepare_libyuv.py")
endif()

set(LIBYUV_DISABLE_JPEG ON CACHE BOOL "No JPEG support" FORCE)
# As AOSP builds its own libyuv (Android.bp): without it the blue coefficient is clamped to 2.0,
# which is wrong for BT.709 (2.112) and slightly wrong for BT.601 (2.018).
add_compile_definitions(LIBYUV_UNLIMITED_DATA)
# Only the targets this library links are built, not libyuv's tools.
add_subdirectory("${LIBYUV_DIR}" libyuv EXCLUDE_FROM_ALL)

add_library(arty_yuv SHARED arty_yuv.cpp)
target_include_directories(arty_yuv PRIVATE "${LIBYUV_DIR}/include")
target_compile_options(arty_yuv PRIVATE -Wall -Wextra -Werror)
target_link_libraries(arty_yuv PRIVATE yuv jnigraphics)
