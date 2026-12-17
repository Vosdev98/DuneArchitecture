#pragma once

#include <optional>
#include <string>

namespace core {

/// The only writer of saved data. Add a named function per value as the app grows.
std::optional<std::string> load(const std::string& name);
void save(const std::string& name, const std::string& value);

}
