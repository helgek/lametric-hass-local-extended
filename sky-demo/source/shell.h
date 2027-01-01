// What the display pages expect from their surroundings, for the browser.
#pragma once
#include "lvgl.h"
#include "src/widgets/label/lv_label.h"
#include "font.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <vector>
#include <emscripten.h>
#define id(x) x
#define ESP_LOGI(...)
#define ESP_LOGW(...)
#define ESP_LOGD(...)
using std::isnan;
using std::to_string;
typedef unsigned int uint;
extern uint32_t now_ms;
inline uint32_t millis() { return now_ms; }
inline std::string str_sprintf(const char *f, ...) {
  char b[600]; va_list a; va_start(a, f); vsnprintf(b, sizeof b, f, a); va_end(a); return b;
}
struct TextSensor {
  const char *src; std::string state; std::function<void(const std::string &)> on; TextSensor *next;
  static inline TextSensor *all = nullptr;
  TextSensor(const char *s = "") : src(s), next(all) { all = this; }
  void publish_state(const std::string &v) { state = v; if (on) on(state); }
};
struct Sensor { float state = NAN; };
struct Page { lv_obj_t *obj; };
struct Job { uint32_t every, last; std::function<void()> f; };
extern std::vector<Job> jobs;
inline void every(uint32_t ms, std::function<void()> f) { jobs.push_back({ms, 0, std::move(f)}); }
void sim_call(const std::string &s, const std::string &d);
