# SPDX-License-Identifier: CPAL-1.0
#
# The contents of this file are subject to the Common Public Attribution License Version
# 1.0 (the “License”); you may not use this file except in compliance with the License.
# You may obtain a copy of the License at https://opensource.org/license/CPAL-1.0. The
# License is based on the Mozilla Public License Version 1.1 but Sections 14 and 15 have
# been added to cover use of software over a computer network and provide for limited
# attribution for the Original Developer. In addition, Exhibit A has been modified to be
# consistent with Exhibit B.
# Software distributed under the License is distributed on an “AS IS” basis, WITHOUT
# WARRANTY OF ANY KIND, either express or implied. See the License for the specific
# language governing rights and limitations under the License.
# The Original Code is Miai Riichi Viewer.
# The Initial Developer of the Original Code is nanomena.
# All portions of the code written by nanomena are Copyright (c) 2026 nanomena. All Rights
# Reserved.
cmake_minimum_required(VERSION 3.16)
project(RiichiViewer LANGUAGES CXX)
set(engine "${CMAKE_CURRENT_SOURCE_DIR}/../mikiri")
add_subdirectory("${engine}" mikiri-build EXCLUDE_FROM_ALL)

add_library(distance_host SHARED riichi_runtime/game/host/distance.cpp)
target_compile_features(distance_host PRIVATE cxx_std_17)
set_target_properties(distance_host PROPERTIES PREFIX "" WINDOWS_EXPORT_ALL_SYMBOLS ON)
add_custom_target(viewer_native ALL DEPENDS mikiri_c distance_host)

install(TARGETS distance_host LIBRARY DESTINATION riichi_runtime/game/host RUNTIME DESTINATION riichi_runtime/game/host)
install(TARGETS mikiri_c LIBRARY DESTINATION mikiri RUNTIME DESTINATION mikiri)
install(FILES "${engine}/bindings/python/mikiri/__init__.py"
              "${engine}/bindings/python/mikiri/runtime.py"
              "${engine}/mikiri.json" DESTINATION mikiri)

file(GENERATE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/native_files.py"
     CONTENT "MIKIRI = \"$<TARGET_FILE_NAME:mikiri_c>\"\nDISTANCE = \"$<TARGET_FILE_NAME:distance_host>\"\n")
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/native_files.py" DESTINATION riichi_runtime)
