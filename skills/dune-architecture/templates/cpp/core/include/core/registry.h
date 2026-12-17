#pragma once

#include <vector>

#include "core/feature.h"

namespace core {

/// CMake generates this from every features/<name>/entrypoint.cpp. There is no list to maintain.
std::vector<Feature> all_features();

}
