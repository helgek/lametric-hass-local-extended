// Browser shell: screen, touch, clock, values from the simulated Home Assistant.
#include "shell.h"
void pages_setup(); void shell_setup(); void shell_ready(); void shell_tick(); void theme(bool dark);
void picture_done(const uint8_t *p, int w, int h);
static uint16_t fb[1024 * 600]; static uint8_t dbuf[1024 * 600 * 2] __attribute__((aligned(64)));
static int PX, PY; static bool PD, dirty; static int Y0 = 600, Y1 = -1;
EM_JS(void, js_blit, (int p, int Y0, int Y1), { Module.onFrame(p, Y0, Y1); });
extern "C" {
EMSCRIPTEN_KEEPALIVE void w_touch(int x, int y, int d) { PX = x; PY = y; PD = d; }
EMSCRIPTEN_KEEPALIVE void w_set(const char *k, const char *v) {
  for (auto *t = TextSensor::all; t; t = t->next) if (*t->src && !strcmp(t->src, k)) if (t->state != v) t->publish_state(v);
}
EMSCRIPTEN_KEEPALIVE void w_picture(uint8_t *p, int w, int h) { picture_done(p, w, h); }
EMSCRIPTEN_KEEPALIVE void w_theme(int dark) { theme(dark); }
EMSCRIPTEN_KEEPALIVE void w_step(int ms) {
  for (int i = 0; i < ms; i += 10) {
    now_ms += 10; lv_tick_inc(10);
    for (size_t k = 0; k < jobs.size(); k++) if (now_ms - jobs[k].last >= jobs[k].every) { jobs[k].last = now_ms; jobs[k].f(); }
    lv_timer_handler();
  }
  if (dirty) { dirty = false; js_blit((int) (intptr_t) fb, Y0, Y1); Y0 = 600; Y1 = -1; }
}
}
int main() {
  now_ms = 10;
  lv_init();
  auto *d = lv_display_create(1024, 600);
  lv_display_set_color_format(d, LV_COLOR_FORMAT_RGB565);
  lv_display_set_buffers(d, dbuf, 0, sizeof dbuf, LV_DISPLAY_RENDER_MODE_PARTIAL);
  lv_display_set_flush_cb(d, [](lv_display_t *d, const lv_area_t *a, uint8_t *p) {
    const int w = lv_area_get_width(a);
    for (int y = a->y1; y <= a->y2; y++, p += w * 2) memcpy(&fb[y * 1024 + a->x1], p, w * 2);
    dirty = true; Y0 = std::min<int>(Y0, a->y1); Y1 = std::max<int>(Y1, a->y2); lv_display_flush_ready(d);
  });
  auto *in = lv_indev_create();
  lv_indev_set_type(in, LV_INDEV_TYPE_POINTER);
  lv_indev_set_read_cb(in, [](lv_indev_t *, lv_indev_data_t *q) { q->point.x = PX; q->point.y = PY; q->state = PD ? LV_INDEV_STATE_PRESSED : LV_INDEV_STATE_RELEASED; });
  shell_setup(); pages_setup(); shell_ready();
  every(50, shell_tick);
  EM_ASM({ Module.onReady(); });
}
