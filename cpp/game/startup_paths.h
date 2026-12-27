#pragma once
#include <string>

std::string select_data_root(const std::string& executable_path,const std::string& explicit_root);
void validate_data_root(const std::string& root);
