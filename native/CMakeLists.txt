cmake_minimum_required(VERSION 3.24)
project(puzzlegpu_native LANGUAGES CXX CUDA)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CUDA_STANDARD 17)
set(CMAKE_CUDA_STANDARD_REQUIRED ON)

if(NOT DEFINED CMAKE_CUDA_ARCHITECTURES)
  # T4; A100; A10/RTX30; L4/L40/RTX40; H100/H200; and current Blackwell
  # families. Build a narrower image once the selected rental GPU is known.
  set(CMAKE_CUDA_ARCHITECTURES 75 80 86 89 90 100 103 120 121)
endif()

add_executable(puzzlegpu-cuda puzzlegpu_cuda.cu)
target_include_directories(puzzlegpu-cuda PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
target_compile_options(puzzlegpu-cuda PRIVATE
  $<$<COMPILE_LANGUAGE:CUDA>:-O3>
  $<$<COMPILE_LANGUAGE:CUDA>:--lineinfo>
  $<$<COMPILE_LANGUAGE:CXX>:-O3>
  $<$<COMPILE_LANGUAGE:CXX>:-Wall>
  $<$<COMPILE_LANGUAGE:CXX>:-Wextra>
  $<$<COMPILE_LANGUAGE:CXX>:-Wpedantic>
)
set_target_properties(puzzlegpu-cuda PROPERTIES
  CUDA_SEPARABLE_COMPILATION OFF
  CUDA_RESOLVE_DEVICE_SYMBOLS ON
)

add_executable(puzzlegpu-host-selftest selftest.cpp)
target_include_directories(puzzlegpu-host-selftest PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
target_compile_options(puzzlegpu-host-selftest PRIVATE -O2 -Wall -Wextra -Wpedantic)

include(CTest)
if(BUILD_TESTING)
  add_test(NAME native-host-crypto-vectors COMMAND puzzlegpu-host-selftest)
  add_test(NAME native-cuda-host-crypto-vectors COMMAND puzzlegpu-cuda --selftest)
endif()
