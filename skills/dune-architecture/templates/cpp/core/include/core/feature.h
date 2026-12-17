#pragma once

#include <functional>
#include <string>
#include <vector>

namespace core {

/// Each features/<name>/entrypoint.cpp returns one of these from <name>::entrypoint().
struct Feature {
    std::string name;
    std::string summary;
    std::function<int(const std::vector<std::string>&)> run;
};

}
