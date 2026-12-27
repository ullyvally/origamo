#pragma once
#include <vector>

constexpr int kLogicalWidth=640;
constexpr int kLogicalHeight=400;
constexpr int kMaximumScreenScale=5;
constexpr int kFractionalScreenScaleId=15;

struct PresentationScale { int numerator; int denominator; };
PresentationScale presentation_scale(int scale_id);
int presentation_client_width(int scale_id);
int presentation_client_height(int scale_id);
std::vector<int> available_presentation_scales(int work_width,int work_height,int frame_width,int frame_height);
int validate_saved_scale(int saved,const std::vector<int>& available);
bool physical_to_logical(int physical_x,int physical_y,int scale_id,int& logical_x,int& logical_y);
