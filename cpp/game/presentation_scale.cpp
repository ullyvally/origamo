#include "presentation_scale.h"
#include <algorithm>
#include <stdexcept>

PresentationScale presentation_scale(int id){if(id==kFractionalScreenScaleId)return {3,2};if(id>=1&&id<=kMaximumScreenScale)return {id,1};throw std::out_of_range("presentation scale");}
int presentation_client_width(int id){PresentationScale s=presentation_scale(id);return kLogicalWidth*s.numerator/s.denominator;}
int presentation_client_height(int id){PresentationScale s=presentation_scale(id);return kLogicalHeight*s.numerator/s.denominator;}
std::vector<int> available_presentation_scales(int ww,int wh,int fw,int fh){auto fits=[&](int id){return presentation_client_width(id)+fw<=ww&&presentation_client_height(id)+fh<=wh;};std::vector<int> out(1,1);if(fits(2)){for(int id=2;id<=kMaximumScreenScale&&fits(id);++id)out.push_back(id);}else if(fits(kFractionalScreenScaleId))out.push_back(kFractionalScreenScaleId);return out;}
int validate_saved_scale(int saved,const std::vector<int>&available){return std::find(available.begin(),available.end(),saved)!=available.end()?saved:1;}
bool physical_to_logical(int px,int py,int id,int&x,int&y){PresentationScale s;try{s=presentation_scale(id);}catch(const std::out_of_range&){return false;}if(px<0||py<0||px>=presentation_client_width(id)||py>=presentation_client_height(id))return false;x=px*s.denominator/s.numerator;y=py*s.denominator/s.numerator;return x<kLogicalWidth&&y<kLogicalHeight;}
