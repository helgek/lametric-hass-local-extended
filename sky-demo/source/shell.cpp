// Parts of the display that are not made for the browser: page change, windows, picture loading.
uint32_t now_ms = 0;
std::vector<Job> jobs;
Page main_page_, *page_main = &main_page_;
Sensor bat_v, bat_pct, gauge_v, gauge_pct, gauge_rate;
lv_obj_t *lv_pick, *lv_sum, *lv_apps;
bool l_rest_on = false, xl_ready = true, xl_idle = false;
std::string xl_tag; uint32_t xl_tag_ms = 0;
TextSensor xl_use;
std::map<std::string, std::array<lv_obj_t *, 3>> li_line;
std::map<std::string, int> li_secs;
std::function<void()> l_refresh;
std::function<void(lv_obj_t *, const std::string &)> l_txt;
std::function<void(lv_obj_t *, int, uint32_t)> l_col;
struct LoadApps { void execute() {} } l_load_apps;
struct LoadPicture { bool want = false; void execute() { want = true; } } x_load;

EM_JS(void, js_call, (const char *s, const char *d), { Module.onCall(UTF8ToString(s), UTF8ToString(d)); });
EM_JS(void, js_picture, (int kind, const char *url), { Module.onPicture(kind, UTF8ToString(url)); });
void sim_call(const std::string &s, const std::string &d) { js_call(s.c_str(), d.c_str()); }

// ---- pictures: one after the other, 32 SKY pages, 8 app icons, 2 list
struct Pictures {
  int busy = 0; std::string have[2], ask, failed[2]; uint32_t fail_ms[2] = {0, 0}; std::vector<uint8_t> px[2]; lv_image_dsc_t d[2]{};
  static lv_image_dsc_t dsc(const uint8_t *p, int w, int h) {
    lv_image_dsc_t d{};
    d.header.magic = LV_IMAGE_HEADER_MAGIC; d.header.cf = LV_COLOR_FORMAT_RGB565; d.header.w = w; d.header.h = h; d.header.stride = w * 2;
    d.data_size = w * h * 2; d.data = p; return d;
  }
  void start(int k, const std::string &u) { busy = k; ask = u; l_img_busy |= k; js_picture(k, u.c_str()); }
  void tick() {
    if (busy) return;
    if (l_ov == "sky_pick" && l_pick_pending && l_img_busy == 0) {
      if (have[0] == l_pick_url) { l_pick_pending = false; if (l_pick_done) l_pick_done(); }
      else if (failed[0] != l_pick_url || now_ms - fail_ms[0] > 5000) { start(2, l_pick_url); return; }
    }
    if (x_load.want) { x_load.want = false; start(32, x_url); return; }
    if (l_img_busy == 0 && !l_apps_url.empty() && have[1] != l_apps_url && (failed[1] != l_apps_url || now_ms - fail_ms[1] > 5000)) start(8, l_apps_url);
  }
  void done(const uint8_t *p, int w, int h) {
    const int k = busy; busy = 0;
    if (k == 32) { auto q = dsc(p, w, h); if (x_done) x_done(p != nullptr, p ? &q : nullptr); }
    else {
      const int i = k == 8;
      if (!p) { failed[i] = ask; fail_ms[i] = now_ms; }
      else {
        lv_obj_t *o = i ? lv_apps : lv_pick;
        lv_image_set_src(o, (const void *) nullptr);
        px[i].assign(p, p + w * h * 2); d[i] = dsc(px[i].data(), w, h); have[i] = ask;
        lv_image_set_src(o, &d[i]); lv_obj_invalidate(o);
        if (i) { if (l_apps_done) l_apps_done(); if (x_event) x_event(6); }
        else if (l_ov == "sky_pick") { l_pick_pending = false; if (l_pick_done) l_pick_done(); }
      }
    }
    l_img_busy &= ~k;
  }
} pictures;

void shell_setup() {
  auto *scr = lv_screen_active();
  main_page_.obj = scr;
  lv_obj_set_style_pad_all(scr, 0, LV_PART_MAIN);
  lv_obj_remove_flag(scr, LV_OBJ_FLAG_SCROLLABLE);
  lv_pick = lv_image_create(scr); lv_sum = lv_image_create(scr); lv_apps = lv_image_create(scr);
  for (auto *o : {lv_pick, lv_sum, lv_apps}) lv_obj_add_flag(o, LV_OBJ_FLAG_HIDDEN);
  l_txt = [](lv_obj_t *o, const std::string &t) { if (o != nullptr && t != lv_label_get_text(o)) lv_label_set_text(o, t.c_str()); };
  l_col = [](lv_obj_t *o, int prop, uint32_t rgb) {
    if (o == nullptr) return;
    auto &R = l_reg;
    R.erase(std::remove_if(R.begin(), R.end(), [&](const std::array<intptr_t, 3> &e) { return e[0] == (intptr_t) o && e[1] == prop; }), R.end());
    const lv_color_t c = lv_color_hex(rgb);
    switch (prop) {
      case 0: lv_obj_set_style_bg_color(o, c, LV_PART_MAIN); break;
      case 1: lv_obj_set_style_text_color(o, c, LV_PART_MAIN); break;
      case 2: lv_obj_set_style_border_color(o, c, LV_PART_MAIN); break;
      case 3: lv_obj_set_style_image_recolor(o, c, LV_PART_MAIN); lv_obj_set_style_image_recolor_opa(o, LV_OPA_COVER, LV_PART_MAIN); break;
      case 5: lv_obj_set_style_bg_color(o, c, LV_PART_INDICATOR); break;
      case 9: lv_obj_set_style_shadow_color(o, c, LV_PART_MAIN); break;
    }
  };
}
// after the boot steps of the pages
void shell_ready() {
  l_o["home"] = l_box(main_page_.obj, 0, 0, 1024, 600, 0, "", "");
  lv_obj_add_flag(l_o["home"], LV_OBJ_FLAG_HIDDEN);
  l_go = [](int s) {               // there is only the SKY here: "back" stays on its first page
    if (s == 0) { EM_ASM({ if (Module.onHome) Module.onHome(); }); return; }
    l_screen = 1; l_sh(l_o["sky"], true);
  };
  l_home = []() { l_close(); };
  auto close0 = l_close; auto open0 = l_open;
  l_close = [close0]() { close0(); l_ov_to = 30000; };
  l_open = [open0](const std::string &n) { open0(n); auto it = li_secs.find(n); if (it != li_secs.end()) l_ov_to = it->second * 1000; };
  bat_v.state = 3.98f; gauge_v.state = 3.98f; gauge_pct.state = 82; gauge_rate.state = -3.5f; bat_pct.state = 82;
  bat_state.state = "On battery"; l_bl_target = 90;
  l_built = true;
}
// windows: frame around the X, line for the time left, arrow on the back buttons (once, when all is built)
void windows_look() {
  auto look = [](lv_obj_t *t, int opa) { l_set(t, 0, "tx"); lv_obj_set_style_bg_opa(t, opa, LV_PART_MAIN); };
  for (auto &w : l_ovs) {
    lv_obj_t *card = w.second[1], *old = w.second[3];
    for (uint32_t i = 0; i < lv_obj_get_child_count(card); i++) {
      lv_obj_t *b = lv_obj_get_child(card, i);
      if (lv_obj_check_type(b, &lv_label_class) || lv_obj_get_style_y(b, LV_PART_MAIN) > 20) continue;
      for (uint32_t k = 0; k < lv_obj_get_child_count(b); k++) {
        lv_obj_t *l = lv_obj_get_child(b, k);
        if (!lv_obj_check_type(l, &lv_label_class) || strcmp(lv_label_get_text(l), "\U000F0156") != 0 || lv_obj_get_style_border_width(b, LV_PART_MAIN) != 0) continue;
        lv_obj_set_style_border_width(b, 2, LV_PART_MAIN); l_set(b, 2, "tx");
        lv_obj_set_pos(l, lv_obj_get_style_x(l, LV_PART_MAIN) - 2, lv_obj_get_style_y(l, LV_PART_MAIN) - 2);
      }
    }
    lv_obj_add_flag(old, LV_OBJ_FLAG_HIDDEN);
    const int cw = lv_obj_get_style_width(card, LV_PART_MAIN), ch = lv_obj_get_style_height(card, LV_PART_MAIN);
    if (cw < 200 || ch < 100) continue;
    lv_obj_t *t = l_box(card, 24, ch - 14, cw - 52, 4, 2, "tx", ""), *f = l_box(t, 0, 0, cw - 52, 4, 2, "tx", "");
    look(t, 26); look(f, 77);
    li_line[w.first] = {f, t, nullptr};
  }
  std::function<void(lv_obj_t *)> arrows = [&](lv_obj_t *p) {
    for (uint32_t i = 0; i < lv_obj_get_child_count(p); i++) {
      lv_obj_t *c = lv_obj_get_child(p, i);
      if (!lv_obj_check_type(c, &lv_label_class)) { arrows(c); continue; }
      if (strcmp(lv_label_get_text(c), "\U000F0141") != 0) continue;
      const int x = lv_obj_get_style_x(p, LV_PART_MAIN), y = lv_obj_get_style_y(p, LV_PART_MAIN), w = lv_obj_get_style_width(p, LV_PART_MAIN);
      if (x >= 0 && x <= 26 && y >= 0 && y <= 20 && w >= 64 && w <= 80) lv_label_set_text(c, "\U000F004D");
    }
  };
  arrows(lv_screen_active()); arrows(lv_layer_top());
}
void shell_tick() {                // every 50 ms
  static bool looked = false;
  if (!looked && x_ready && l_bat_built) { looked = true; windows_look(); l_go(1); }
  pictures.tick();
  if (l_ov.empty()) return;
  const uint32_t ina = lv_display_get_inactive_time(NULL), to = l_ov_to;
  if (ina >= to) { l_close(); return; }
  auto li = li_line.find(l_ov);
  if (li != li_line.end()) lv_obj_set_width(li->second[0], (int) ((uint64_t) lv_obj_get_style_width(li->second[1], LV_PART_MAIN) * (to - ina) / to));
}
void picture_done(const uint8_t *p, int w, int h) { pictures.done(p, w, h); }
void theme(bool dark) { l_theme(dark); }
