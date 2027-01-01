// generated from the display pages (see README)
#include "shell.h"
extern Font*r14;
extern Font*r16;
extern Font*r20;
extern Font*r24;
extern Font*r32;
extern Font*m20;
extern Font*m28;
extern Font*m36;
extern Font*m48;
extern Font*m60;
extern Font*xs20;
extern Font*xs36;
extern Font*sb_r14;
bool l_dark = true;
std::vector<std::array<intptr_t, 3>> l_reg{};
std::map<std::string, lv_obj_t *> l_o{};
std::vector<std::pair<std::string, std::array<uint32_t, 2>>> l_pal = {
  {"bg",    {0xF3EFE9, 0x1B1815}}, {"card",  {0xFFFFFF, 0x28231F}}, {"card2", {0xF7F3EE, 0x221E1A}},
  {"bd",    {0xE4DDD3, 0x3A332D}}, {"tx",    {0x1F2328, 0xF3EDE4}}, {"t2",    {0x6B6560, 0xA89C8E}},
  {"t3",    {0x9A928A, 0x6F655A}}, {"btn",   {0xEFEAE3, 0x342E29}}, {"btn2",  {0xE2DBD1, 0x433B34}},
  {"acc",   {0x5E8C6A, 0x8DB596}}, {"acc2",  {0xDCEBDF, 0x2C3B30}}, {"yel",   {0xE0A100, 0xF2C14E}},
  {"yel2",  {0xFFF4D6, 0x3D331C}}, {"cop",   {0xD9622B, 0xE8894F}}, {"cop2",  {0xFBE6DA, 0x45301F}},
  {"red",   {0xB91C1C, 0xEF4444}}, {"red2",  {0xFDE2E2, 0x3F1D1D}}, {"blue",  {0x2563EB, 0x7DB3FF}},
  {"blue2", {0xDBEAFE, 0x1D2B44}}, {"vio",   {0x7C3AED, 0xC4A5FF}}, {"vio2",  {0xEDE5FF, 0x2F2547}},
  {"spot",  {0x1DB954, 0x1ED760}}, {"spottx",{0x15803D, 0x4ADE80}}, {"white", {0xFFFFFF, 0xFFFFFF}},
  {"black", {0x000000, 0x000000}}, {"temp",  {0xC2410C, 0xFDBA74}}, {"hum",   {0x0369A1, 0x7DD3FC}},
  {"knob",  {0xFFFFFF, 0xF3EDE4}}, {"dim",   {0x000000, 0x000000}}, {"qr",    {0x5B2E8C, 0x3B1F5C}},
  {"qrtx",  {0xF3E8FF, 0xE9D5FF}}, {"night", {0x000000, 0x000000}}, {"nighttx",{0x8A7A66, 0x8A7A66}},
  {"pac",   {0x1DB954, 0x1ED760}}, {"pactx", {0x15803D, 0x4ADE80}}, {"pac2",  {0xDCEBDF, 0x2C3B30}},
  {"pfg",   {0xFFFFFF, 0xFFFFFF}}, {"ply",   {0xE0A100, 0xF2C14E}}, {"pcard", {0xFFFFFF, 0x28231F}}
};
std::function<lv_color_t(const char *)> l_c{};
std::function<void(lv_obj_t *, int, const char *)> l_set{};
std::function<void(bool)> l_theme{};
std::function<lv_obj_t *(lv_obj_t *, int, int, int, int, int, const char *, const char *)> l_box{};
std::function<lv_obj_t *(lv_obj_t *, int, int, int, const lv_font_t *, const char *, const char *, int)> l_lbl{};
std::function<void(lv_obj_t *, std::function<void()>)> l_tap{};
std::function<void(lv_obj_t *, lv_event_code_t, std::function<void(lv_event_t *)>)> l_ev{};
std::function<void(lv_obj_t *, bool)> l_sh{};
std::function<lv_obj_t *(lv_obj_t *, int, int, int, int, int, int, const char *, std::function<void(int)>)> l_slider{};
std::function<std::vector<std::string>(const std::string &, char)> l_split{};
std::function<void(const std::string &, std::vector<std::pair<std::string, std::string>>)> l_do{};
std::map<std::string, std::array<lv_obj_t *, 4>> l_ovs{};
std::string l_ov{};
uint32_t l_ov_to = 30000;
std::function<lv_obj_t *(const std::string &, const char *, const char *, int, int)> l_panel{};
std::function<void(const std::string &)> l_open{};
std::function<void()> l_close{};
std::map<std::string, std::function<void()>> l_on_open{};
int l_screen = 0;
std::function<void(int)> l_go{};
std::function<void()> l_home{};
bool l_built = false;
uint32_t l_touch_ms = 0;
float l_bl_target = 60;
bool l_night_on = false;
bool l_screen_off = false;
bool l_cover_ok = false;
std::function<void()> l_cover_done{};
std::function<void()> l_pick_done{};
std::function<void()> l_sum_done{};
std::function<void()> l_apps_done{};
std::array<std::vector<uint8_t>, 2> l_shape_px{};
std::array<lv_image_dsc_t, 2> l_shape_dsc{};
std::vector<std::pair<lv_obj_t *, int>> l_shape_objs{};
std::function<lv_obj_t *(lv_obj_t *, int, int, int, const char *)> l_shape{};
std::function<void(const std::string &, int)> l_shape_load{};
std::string l_pick_url{};
std::string l_apps_url{};
uint8_t l_img_busy = 0;
bool l_pick_pending = false;
uint32_t l_pick_changed_ms = 0;
bool l_sky_built = false;
std::string l_sky_names{};
std::string l_sky_ui_last{};
std::vector<uint8_t> l_atlas_px{};
lv_image_dsc_t l_atlas{};
bool l_atlas_ok = false;
std::vector<std::pair<lv_obj_t *, int>> l_atlas_objs{};
std::function<lv_obj_t *(lv_obj_t *, int, int, const std::string &)> l_app_icon{};
std::function<void()> l_build_strip{};
std::function<void()> l_build_ui{};
bool l_pick_wait = false;
std::vector<std::string> l_pick_meta{};
std::function<void(const std::string &, const std::string &, const std::string &, int)> l_pick_req{};
std::string l_col_target{};
lv_obj_t * l_col_obj = nullptr;
std::string l_lib_q{};
int l_lib_mode = 0;
std::vector<lv_obj_t *> l_lib_keys{};
std::function<void()> l_lib_refresh{};
std::function<void(const std::string &)> l_lib_search{};
std::string l_lib_rec_last = "\\x01";
int sk_prep = 1;
bool x_ready = false;
std::string x_url{};
std::function<void(int)> x_event{};
std::function<void()> x_tick{};
std::function<void(bool, const lv_image_dsc_t *)> x_done{};
bool l_bat_built = false;
bool l_bl_auto = true;
float l_bl_manual = 60;
std::function<void()> l_bl_upd{};
bool l_ext = false;
int sb_look = 10;
TextSensor ts_sky_run("sensor.demo_display_sky");
TextSensor ts_sky_main("sensor.demo_display_sky:main");
TextSensor ts_sky_apps("sensor.demo_display_sky:apps");
TextSensor ts_sky_view("input_text.demo_display_sky_app");
TextSensor ts_sky_pkg("sensor.demo_display_sky_ui:package");
TextSensor ts_sky_ui("sensor.demo_display_sky_ui:ui");
TextSensor ts_pick_img("sensor.demo_display_sky_picker");
TextSensor ts_pick_meta("sensor.demo_display_sky_picker:meta");
TextSensor ts_sum_cells("sensor.demo_display_sky_summary:cells");
TextSensor ts_apps_img("sensor.demo_display_sky_apps");
TextSensor ts_apps_names("sensor.demo_display_sky_apps:names");
TextSensor ts_apps_meta("sensor.demo_display_sky_apps:meta");
TextSensor ts_shape48("sensor.demo_display_sky_shape:s48");
TextSensor ts_shape96("sensor.demo_display_sky_shape:s96");
TextSensor ts_sky_lib("sensor.demo_display_sky_lib:d");
TextSensor ts_x_recent("sensor.demo_display_sky_fx:recent");
TextSensor ts_x_calm("sensor.demo_display_sky_fx:calm");
TextSensor ts_x_nature("sensor.demo_display_sky_fx:nature");
TextSensor ts_x_fire("sensor.demo_display_sky_fx:fire");
TextSensor ts_x_party("sensor.demo_display_sky_fx:party");
TextSensor ts_x_seasons("sensor.demo_display_sky_fx:seasons");
TextSensor ts_x_text("sensor.demo_display_sky_fx:text");
TextSensor ts_x_last("sensor.demo_display_sky_fx:now");
TextSensor ts_x_panels("sensor.demo_display_sky_fx:panels");
TextSensor ts_x_ui_app("sensor.demo_display_sky_ui");
TextSensor ts_x_grid("sensor.demo_display_sky_grid");
TextSensor ts_x_grid_meta("sensor.demo_display_sky_grid:meta");
TextSensor ts_x_grid_names("sensor.demo_display_sky_grid:names");
TextSensor ts_x_av("sensor.demo_display_sky_appview");
TextSensor ts_x_av_d("sensor.demo_display_sky_appview:d");
TextSensor ts_x_now("sensor.demo_display_sky_now:d");
TextSensor ts_sum_img("");
TextSensor bat_state("");
#include "shell.cpp"
struct S_lr_call { void execute(std::string s, std::string d); } lr_call;
struct S_l_load_pick { void execute(); } l_load_pick;
struct S_l_upd_sky { void execute(); } l_upd_sky;
struct S_l_upd_sky_ui { void execute(); } l_upd_sky_ui;
struct S_l_upd_pick { void execute(); } l_upd_pick;
struct S_l_upd_bat { void execute(); } l_upd_bat;
void S_lr_call::execute(std::string s, std::string d) {
sim_call(s, d);
}
void S_l_load_pick::execute() {
{
if (id(l_ov) == "sky_pick") {
  id(l_pick_pending) = true;
  id(l_pick_changed_ms) = millis();
}
}
}
void S_l_upd_sky::execute() {
{
if (!id(l_sky_built)) return;
auto &O = id(l_o);
auto m = id(l_split)(id(ts_sky_main).state, '|');
while (m.size() < 3) m.push_back("");
bool on = m[0] == "on";
id(l_set)(O["k_pw"], 0, on ? "yel" : "btn");
id(l_set)(lv_obj_get_child(O["k_pw"], 0), 1, on ? "black" : "t2");
lv_obj_t *sh = O["k_shape"];
id(l_set)(lv_obj_get_child(sh, 0), 3, on ? "vio" : "t3");
id(l_set)(lv_obj_get_child(sh, 1), 1, on ? "vio" : "t3");
if (!lv_obj_has_state(O["k_bri"], LV_STATE_PRESSED)) lv_slider_set_value(O["k_bri"], on ? std::max(1, atoi(m[1].c_str())) : 1, LV_ANIM_OFF);
static const char *MD[4] = {"auto", "manual", "schedule", "kiosk"};
for (int i = 0; i < 4; i++) {
  bool a = m[2] == MD[i];
  id(l_set)(O[std::string("k_md") + to_string(i)], 0, a ? "vio2" : "btn");
  id(l_set)(O[std::string("k_md") + to_string(i)], 2, a ? "vio" : "btn");
}
std::string names;
for (auto &a : id(l_split)(id(ts_sky_apps).state, '^')) names += id(l_split)(a, '~')[0] + "|";
if (names != id(l_sky_names)) { id(l_sky_names) = names; id(l_build_strip)(); }
std::string run = id(ts_sky_run).state, view = id(ts_sky_view).state;
lv_obj_t *st = O["k_strip"];
for (uint32_t i = 1; i < lv_obj_get_child_count(st); i++) {
  lv_obj_t *c = lv_obj_get_child(st, i);
  auto *nm = (std::string *) lv_obj_get_user_data(c);
  if (nm == nullptr) continue;
  bool r = *nm == run, v = *nm == view;
  id(l_set)(c, 0, v ? "vio2" : "card");
  id(l_set)(c, 2, r ? "yel" : (v ? "vio" : "bd"));
}
bool running = !view.empty() && view == run;
id(l_txt)(O["k_app"], view.empty() || view == "unknown" ? std::string("Choose an app") : view);
std::string an, pkg;
for (auto &a : id(l_split)(id(ts_sky_apps).state, '^')) {
  auto f = id(l_split)(a, '~');
  if (f[0] == view) { pkg = f.size() > 1 ? f[1] : ""; an = f.size() > 3 ? f[3] : ""; }
}
std::string sub = (an.empty() || an == view) ? pkg : (an + " · " + pkg);
bool fx = view == "Effects";
if (fx) sub = "Templates, picture library";
id(l_txt)(O["k_sub"], sub);
id(l_set)(O["k_play"], 0, running ? "yel2" : "vio");
id(l_txt)(O["k_play_t"], fx ? std::string(running ? "Stop effect" : "Start effect") : std::string(running ? "Running" : "Play on SKY"));
id(l_txt)(O["k_play_i"], std::string(fx && running ? "\U000F04DB" : "\U000F040A"));
id(l_set)(O["k_play_t"], 1, running ? "yel" : "white");
id(l_set)(O["k_play_i"], 1, running ? "yel" : "white");
}
}
void S_l_upd_sky_ui::execute() {
{
if (!id(l_sky_built)) return;
id(l_build_ui)();
}
}
void S_l_upd_pick::execute() {
{
auto m = id(l_split)(id(ts_pick_meta).state, '|');
while (m.size() < 10) m.push_back("");
id(l_pick_meta) = m;
if (!id(l_sky_built)) return;
auto &O = id(l_o);
id(l_txt)(O["p_title"], m[9]);
id(l_txt)(O["p_page"], str_sprintf("%d / %d", atoi(m[0].c_str()) + 1, std::max(1, atoi(m[1].c_str()))));
std::string kind = m[6], flt = m[7];
id(l_sh)(O["p_az"], kind == "flag" || kind == "country");
id(l_sh)(O["p_anim"], kind == "flag");
id(l_sh)(O["p_fam"], kind == "gradient");
id(l_sh)(O["p_pw"], kind == "patchwork");
id(l_sh)(O["p_lib"], kind == "library");
bool anim = flt.find("anim:1") != std::string::npos;
id(l_set)(O["p_anim0"], 0, anim ? "btn" : "vio2");
id(l_set)(O["p_anim1"], 0, anim ? "vio2" : "btn");
if (id(l_pick_wait) && id(l_ov) != "sky_pick") id(l_open)("sky_pick");
id(l_pick_wait) = false;
if (id(l_ov) == "sky_pick") id(l_load_pick).execute();
}
}
void S_l_upd_bat::execute() {
{
if (!id(l_bat_built)) return;
auto &O = id(l_o);
float v = id(bat_v).state, p = id(bat_pct).state;
float gv = id(gauge_v).state, gp = id(gauge_pct).state, gr = id(gauge_rate).state;
int st = 0;
if (id(l_ext)) {
  const std::string &s = id(bat_state).state;
  if (s.rfind("Full", 0) == 0) st = 2;
  else if (s.rfind("External power", 0) == 0) st = 3;
  else st = 1;
}
auto pct = [](float x) { return isnan(x) ? std::string("--") : str_sprintf("%d %%", (int) lroundf(x)); };
auto volt = [](float x) { return isnan(x) ? std::string("--") : str_sprintf("%.2f V", x); };
if (O.count("bc_gl")) {
  id(l_txt)(O["bc_gl"], pct(gp));
  id(l_txt)(O["bc_gv"], volt(gv));
  id(l_txt)(O["bc_gr"], isnan(gr) ? std::string("--") : str_sprintf("%+.1f %%/h", gr));
  float ap = NAN;
  if (!isnan(v) && v >= 2.5f) {
    static const float V[11] = {3.30f, 3.50f, 3.61f, 3.69f, 3.75f, 3.79f, 3.84f, 3.90f, 3.97f, 4.06f, 4.15f};
    if (v <= V[0]) ap = 0; else if (v >= V[10]) ap = 100;
    else for (int i = 0; i < 10; i++) if (v < V[i + 1]) { ap = (i + (v - V[i]) / (V[i + 1] - V[i])) * 10.0f; break; }
  }
  id(l_txt)(O["bc_al"], pct(ap));
  id(l_txt)(O["bc_av"], volt(v));
  static const char *SB[4] = {"card2", "acc2", "blue2", "yel2"};
  static const char *SF[4] = {"tx", "acc", "blue", "yel"};
  static const char *ST[4] = {"On battery", "Charging  \u00b7  external power",
                              "Full  \u00b7  running on external power", "External power, battery still draining"};
  int li = std::max(0, std::min(10, (int) lroundf((isnan(p) ? 0 : p) / 10.0f)));
  static const char *LI[11] = {"\U000F008E", "\U000F007A", "\U000F007B", "\U000F007C", "\U000F007D", "\U000F007E",
                               "\U000F007F", "\U000F0080", "\U000F0081", "\U000F0082", "\U000F0079"};
  const char *SI[4] = {LI[li], "\U000F0084", "\U000F06A5", "\U000F06A5"};
  id(l_set)(O["bc_st"], 0, SB[st]);
  id(l_set)(O["bc_si"], 1, SF[st]);
  id(l_set)(O["bc_stt"], 1, SF[st]);
  id(l_txt)(O["bc_si"], std::string(SI[st]));
  id(l_txt)(O["bc_stt"], std::string(ST[st]));
}
if (isnan(p)) {
  id(l_txt)(O["bat_ic"], std::string(st ? "\U000F06A5" : "\U000F0091"));
  id(l_txt)(O["bat_t"], std::string("--"));
  id(l_set)(O["bat_ic"], 1, st ? "blue" : "t3");
  id(l_set)(O["bat_t"], 1, "t3");
  return;
}
static const char *IC[11] = {"\U000F008E", "\U000F007A", "\U000F007B", "\U000F007C", "\U000F007D", "\U000F007E",
                             "\U000F007F", "\U000F0080", "\U000F0081", "\U000F0082", "\U000F0079"};
int i = std::max(0, std::min(10, (int) lroundf(p / 10.0f)));
const char *ic = st == 1 ? "\U000F0084" : (st >= 2 ? "\U000F06A5" : IC[i]);
const char *icol = st == 1 ? "acc" : (st == 2 ? "blue" : (st == 3 ? "yel" : (p < 15 ? "red" : "t2")));
const char *tcol = st == 1 ? "acc" : (st == 2 ? "blue" : (p < 15 ? "red" : "t2"));
id(l_txt)(O["bat_ic"], std::string(ic));
id(l_txt)(O["bat_t"], str_sprintf("%d%%", (int) lroundf(p)));
id(l_set)(O["bat_ic"], 1, icol);
id(l_set)(O["bat_t"], 1, tcol);
}
}
void pages_setup() {
ts_sky_run.on = [](const std::string &x) {
l_upd_sky.execute();
{
if (id(x_event)) id(x_event)(5);
}
};
ts_sky_main.on = [](const std::string &x) {
l_upd_sky.execute();
{
if (id(x_event)) id(x_event)(5);
}
};
ts_sky_apps.on = [](const std::string &x) {
l_upd_sky.execute();
{
if (id(x_event)) id(x_event)(5);
}
};
ts_sky_view.on = [](const std::string &x) {
l_upd_sky.execute();
{
if (id(x_event)) id(x_event)(5);
}
};
ts_sky_ui.on = [](const std::string &x) {
l_upd_sky_ui.execute();
{
if (id(x_event)) id(x_event)(2);
}
};
ts_pick_img.on = [](const std::string &x) {
{
id(l_pick_url) = x;
}
l_load_pick.execute();
};
ts_pick_meta.on = [](const std::string &x) {
l_upd_pick.execute();
};
ts_apps_img.on = [](const std::string &x) {
{
id(l_apps_url) = x;
}
l_load_apps.execute();
};
ts_shape48.on = [](const std::string &x) {
{
id(l_shape_load)(x, 0);
}
};
ts_shape96.on = [](const std::string &x) {
{
id(l_shape_load)(x, 1);
}
};
ts_sky_lib.on = [](const std::string &x) {
{
if (id(l_lib_refresh)) id(l_lib_refresh)();
}
{
if (id(x_event)) id(x_event)(5);
}
};
ts_x_recent.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(1);
}
};
ts_x_calm.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(1);
}
};
ts_x_nature.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(1);
}
};
ts_x_fire.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(1);
}
};
ts_x_party.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(1);
}
};
ts_x_seasons.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(1);
}
};
ts_x_text.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(1);
}
};
ts_x_last.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(1);
}
};
ts_x_panels.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(1);
}
};
ts_x_ui_app.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(2);
}
};
ts_x_grid.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(3);
}
};
ts_x_grid_meta.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(3);
}
};
ts_x_grid_names.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(3);
}
};
ts_x_av.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(4);
}
};
ts_x_av_d.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(4);
}
};
ts_x_now.on = [](const std::string &x) {
{
if (id(x_event)) id(x_event)(5);
}
};
{
id(l_c) = [](const char *r) -> lv_color_t {
  for (auto &p : id(l_pal)) if (p.first == r) return lv_color_hex(p.second[id(l_dark) ? 1 : 0]);
  return lv_color_hex(0xFF00FF);
};
id(l_set) = [](lv_obj_t *o, int prop, const char *role) {
  if (o == nullptr) return;
  int ri = -1;
  for (size_t i = 0; i < id(l_pal).size(); i++) if (id(l_pal)[i].first == role) { ri = (int) i; break; }
  if (ri < 0) return;
  bool found = false, known = false;
  for (auto &e : id(l_reg)) {
    if (e[0] != (intptr_t) o) continue;
    known = true;
    if (e[1] == prop) { e[2] = ri; found = true; break; }
  }
  if (!found) {
    id(l_reg).push_back({(intptr_t) o, prop, ri});
    if (!known) lv_obj_add_event_cb(o, [](lv_event_t *ev) {
      intptr_t t = (intptr_t) lv_event_get_target(ev);
      auto &R = id(l_reg);
      R.erase(std::remove_if(R.begin(), R.end(), [t](const std::array<intptr_t, 3> &e) { return e[0] == t; }), R.end());
    }, LV_EVENT_DELETE, nullptr);
  }
  lv_color_t c = lv_color_hex(id(l_pal)[ri].second[id(l_dark) ? 1 : 0]);
  switch (prop) {
    case 0: lv_obj_set_style_bg_color(o, c, LV_PART_MAIN); break;
    case 1: lv_obj_set_style_text_color(o, c, LV_PART_MAIN); break;
    case 2: lv_obj_set_style_border_color(o, c, LV_PART_MAIN); break;
    case 3: lv_obj_set_style_image_recolor(o, c, LV_PART_MAIN); lv_obj_set_style_image_recolor_opa(o, LV_OPA_COVER, LV_PART_MAIN); break;
    case 4: lv_obj_set_style_line_color(o, c, LV_PART_MAIN); break;
    case 5: lv_obj_set_style_bg_color(o, c, LV_PART_INDICATOR); break;
    case 6: lv_obj_set_style_bg_color(o, c, LV_PART_KNOB); break;
    case 7: lv_obj_set_style_arc_color(o, c, LV_PART_INDICATOR); break;
    case 8: lv_obj_set_style_arc_color(o, c, LV_PART_MAIN); break;
    case 9: lv_obj_set_style_shadow_color(o, c, LV_PART_MAIN); break;
  }
};
id(l_theme) = [](bool dark) {
  id(l_dark) = dark;
  auto reg = id(l_reg);
  for (auto &e : reg) id(l_set)((lv_obj_t *) e[0], (int) e[1], id(l_pal)[e[2]].first.c_str());
  lv_obj_set_style_bg_color(lv_screen_active(), id(l_c)("bg"), LV_PART_MAIN);
};
id(l_box) = [](lv_obj_t *p, int x, int y, int w, int h, int r, const char *bg, const char *bd) -> lv_obj_t * {
  lv_obj_t *o = lv_obj_create(p);
  lv_obj_remove_style_all(o);
  lv_obj_set_pos(o, x, y);
  lv_obj_set_size(o, w, h);
  lv_obj_set_style_radius(o, r, LV_PART_MAIN);
  lv_obj_remove_flag(o, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_remove_flag(o, LV_OBJ_FLAG_CLICKABLE);
  if (bg[0]) { lv_obj_set_style_bg_opa(o, LV_OPA_COVER, LV_PART_MAIN); id(l_set)(o, 0, bg); }
  if (bd[0]) { lv_obj_set_style_border_width(o, 2, LV_PART_MAIN); id(l_set)(o, 2, bd); }
  return o;
};
id(l_lbl) = [](lv_obj_t *p, int x, int y, int w, const lv_font_t *f, const char *role, const char *txt, int al) -> lv_obj_t * {
  lv_obj_t *l = lv_label_create(p);
  lv_obj_set_pos(l, x, y);
  if (w > 0) { lv_obj_set_width(l, w); lv_label_set_long_mode(l, LV_LABEL_LONG_DOT); }
  lv_obj_set_style_text_font(l, f, LV_PART_MAIN);
  lv_obj_set_style_text_align(l, al == 1 ? LV_TEXT_ALIGN_CENTER : (al == 2 ? LV_TEXT_ALIGN_RIGHT : LV_TEXT_ALIGN_LEFT), LV_PART_MAIN);
  id(l_set)(l, 1, role);
  lv_label_set_text(l, txt);
  lv_obj_remove_flag(l, LV_OBJ_FLAG_CLICKABLE);
  return l;
};
id(l_ev) = [](lv_obj_t *o, lv_event_code_t code, std::function<void(lv_event_t *)> f) {
  auto *p = new std::function<void(lv_event_t *)>(std::move(f));
  lv_obj_add_event_cb(o, [](lv_event_t *e) {
    auto *fn = (std::function<void(lv_event_t *)> *) lv_event_get_user_data(e);
    (*fn)(e);
  }, code, p);
  lv_obj_add_event_cb(o, [](lv_event_t *e) {
    delete (std::function<void(lv_event_t *)> *) lv_event_get_user_data(e);
  }, LV_EVENT_DELETE, p);
};
id(l_tap) = [](lv_obj_t *o, std::function<void()> f) {
  lv_obj_add_flag(o, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_set_style_bg_opa(o, LV_OPA_20, LV_PART_MAIN | LV_STATE_PRESSED);
  auto *p = new std::function<void()>(std::move(f));
  lv_obj_add_event_cb(o, [](lv_event_t *e) {
    auto *fn = (std::function<void()> *) lv_event_get_user_data(e);
    (*fn)();
  }, LV_EVENT_CLICKED, p);
  lv_obj_add_event_cb(o, [](lv_event_t *e) {
    delete (std::function<void()> *) lv_event_get_user_data(e);
  }, LV_EVENT_DELETE, p);
};
id(l_sh) = [](lv_obj_t *o, bool v) {
  if (o == nullptr) return;
  if (v) lv_obj_remove_flag(o, LV_OBJ_FLAG_HIDDEN); else lv_obj_add_flag(o, LV_OBJ_FLAG_HIDDEN);
};
id(l_split) = [](const std::string &s, char c) -> std::vector<std::string> {
  std::vector<std::string> v;
  size_t a = 0;
  while (true) {
    size_t p = s.find(c, a);
    v.push_back(s.substr(a, p == std::string::npos ? std::string::npos : p - a));
    if (p == std::string::npos) break;
    a = p + 1;
  }
  return v;
};
id(l_slider) = [](lv_obj_t *p, int x, int y, int w, int h, int mn, int mx, const char *fill, std::function<void(int)> on_rel) -> lv_obj_t * {
  lv_obj_t *s = lv_slider_create(p);
  lv_obj_set_pos(s, x, y);
  lv_obj_set_size(s, w, h);
  lv_slider_set_range(s, mn, mx);
  lv_obj_set_ext_click_area(s, 18);
  lv_obj_set_style_bg_opa(s, LV_OPA_COVER, LV_PART_MAIN);
  id(l_set)(s, 0, "btn2");
  lv_obj_set_style_radius(s, h / 2, LV_PART_MAIN);
  lv_obj_set_style_radius(s, h / 2, LV_PART_INDICATOR);
  id(l_set)(s, 5, fill);
  lv_obj_set_style_pad_all(s, 6, LV_PART_KNOB);
  lv_obj_set_style_bg_opa(s, LV_OPA_COVER, LV_PART_KNOB);
  id(l_set)(s, 6, "knob");
  lv_obj_set_style_shadow_width(s, 8, LV_PART_KNOB);
  lv_obj_set_style_shadow_opa(s, LV_OPA_40, LV_PART_KNOB);
  lv_obj_remove_flag(s, LV_OBJ_FLAG_GESTURE_BUBBLE);
  auto *fn = new std::function<void(int)>(std::move(on_rel));
  lv_obj_add_event_cb(s, [](lv_event_t *e) {
    auto *f = (std::function<void(int)> *) lv_event_get_user_data(e);
    (*f)((int) lv_slider_get_value((lv_obj_t *) lv_event_get_target(e)));
  }, LV_EVENT_RELEASED, fn);
  lv_obj_add_event_cb(s, [](lv_event_t *e) {
    delete (std::function<void(int)> *) lv_event_get_user_data(e);
  }, LV_EVENT_DELETE, fn);
  return s;
};
id(l_do) = [](const std::string &svc, std::vector<std::pair<std::string, std::string>> kv) {
  auto esc = [](const std::string &s) {
    std::string o;
    for (char c : s) {
      if (c == '"' || c == '\\') { o += '\\'; o += c; }
      else if (c == '\n') o += "\\n";
      else if ((unsigned char) c < 0x20) o += ' ';
      else o += c;
    }
    return o;
  };
  std::string j = "{";
  for (size_t i = 0; i < kv.size(); i++) {
    if (i) j += ",";
    j += "\"" + esc(kv[i].first) + "\":\"" + esc(kv[i].second) + "\"";
  }
  j += "}";
  id(lr_call).execute(svc, j);
};
id(l_shape_load) = [](const std::string &b64, int k) {
  if (b64.size() < 16 || k < 0 || k > 1) return;
  int n = k == 0 ? 48 : 96;
  static const std::string T = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  std::vector<uint8_t> raw;
  raw.reserve(b64.size() * 3 / 4);
  uint32_t acc = 0; int bits = 0;
  for (char c : b64) {
    size_t v = T.find(c);
    if (v == std::string::npos) continue;
    acc = (acc << 6) | (uint32_t) v; bits += 6;
    if (bits >= 8) { bits -= 8; raw.push_back((uint8_t) ((acc >> bits) & 0xFF)); }
  }
  if ((int) raw.size() < n * n / 2) return;
  auto &px = id(l_shape_px)[k];
  px.assign(n * n, 0);
  for (int i = 0; i < n * n; i++) {
    uint8_t b = raw[i / 2];
    uint8_t v = (i % 2 == 0) ? (b >> 4) : (b & 0x0F);
    px[i] = v * 17;
  }
  lv_image_dsc_t &d = id(l_shape_dsc)[k];
  d = lv_image_dsc_t{};
  d.header.magic = LV_IMAGE_HEADER_MAGIC;
  d.header.cf = LV_COLOR_FORMAT_A8;
  d.header.w = n;
  d.header.h = n;
  d.header.stride = n;
  d.data_size = n * n;
  d.data = px.data();
  for (auto &e : id(l_shape_objs)) {
    if (e.second != k) continue;
    lv_obj_t *im = lv_obj_get_child(e.first, 0), *fb = lv_obj_get_child(e.first, 1);
    lv_image_set_src(im, (const void *) nullptr);
    lv_image_set_src(im, &d);
    lv_obj_invalidate(im);
    id(l_sh)(im, true);
    id(l_sh)(fb, false);
  }
};
id(l_shape) = [](lv_obj_t *p, int k, int x, int y, const char *role) -> lv_obj_t * {
  int n = k == 0 ? 48 : 96;
  lv_obj_t *w = id(l_box)(p, x, y, n, n, 0, "", "");
  lv_obj_t *im = lv_image_create(w);
  lv_obj_set_pos(im, 0, 0);
  id(l_set)(im, 3, role);
  lv_obj_remove_flag(im, LV_OBJ_FLAG_CLICKABLE);
  const lv_font_t *f = k == 0 ? id(m48)->get_lv_font() : id(m60)->get_lv_font();
  lv_obj_t *fb = id(l_lbl)(w, 0, k == 0 ? 0 : 18, n, f, role, "\U000F06E1", 1);
  bool have = !id(l_shape_px)[k].empty();
  if (have) lv_image_set_src(im, &id(l_shape_dsc)[k]);
  id(l_sh)(im, have);
  id(l_sh)(fb, !have);
  id(l_shape_objs).push_back({w, k});
  return w;
};
id(l_panel) = [](const std::string &name, const char *title, const char *icon, int w, int h) -> lv_obj_t * {
  const lv_font_t *R24 = id(r24)->get_lv_font(), *M28 = id(m28)->get_lv_font();
  lv_obj_t *bd = id(l_box)(lv_layer_top(), 0, 0, 1024, 600, 0, "dim", "");
  lv_obj_set_style_bg_opa(bd, LV_OPA_60, LV_PART_MAIN);
  lv_obj_add_flag(bd, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_add_flag(bd, LV_OBJ_FLAG_HIDDEN);
  id(l_ev)(bd, LV_EVENT_CLICKED, [](lv_event_t *e) {
    if (lv_event_get_target(e) == lv_event_get_current_target(e)) id(l_close)();
  });
  id(l_ev)(bd, LV_EVENT_GESTURE, [](lv_event_t *e) {
    lv_indev_t *in = lv_indev_active();
    if (in && lv_indev_get_gesture_dir(in) == LV_DIR_BOTTOM) id(l_close)();
  });
  int x = (1024 - w) / 2, y = (600 - h) / 2;
  lv_obj_t *c = id(l_box)(bd, x, y, w, h, 24, "card", "bd");
  lv_obj_add_flag(c, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_add_flag(c, LV_OBJ_FLAG_GESTURE_BUBBLE);
  id(l_lbl)(c, 24, 20, 40, M28, "t2", icon, 1);
  id(l_lbl)(c, 72, 22, w - 180, R24, "tx", title, 0);
  lv_obj_t *x_b = id(l_box)(c, w - 92, 12, 76, 56, 16, "btn", "");
  lv_obj_t *fill = id(l_box)(x_b, 0, 0, 76, 56, 16, "btn2", "");
  id(l_lbl)(x_b, 0, 13, 76, M28, "tx", "\U000F0156", 1);
  id(l_tap)(x_b, []() { id(l_close)(); });
  lv_obj_t *content = id(l_box)(c, 0, 76, w, h - 76, 0, "", "");
  lv_obj_add_flag(content, LV_OBJ_FLAG_GESTURE_BUBBLE);
  id(l_ovs)[name] = {bd, c, content, fill};
  return content;
};
id(l_close) = []() {
  if (id(l_ov).empty()) return;
  auto it = id(l_ovs).find(id(l_ov));
  if (it != id(l_ovs).end()) lv_obj_add_flag(it->second[0], LV_OBJ_FLAG_HIDDEN);
  id(l_ov) = "";
};
id(l_open) = [](const std::string &name) {
  id(l_close)();
  auto it = id(l_ovs).find(name);
  if (it == id(l_ovs).end()) return;
  id(l_ov) = name;
  auto f = id(l_on_open).find(name);
  if (f != id(l_on_open).end() && f->second) f->second();
  lv_obj_remove_flag(it->second[0], LV_OBJ_FLAG_HIDDEN);
  lv_obj_move_foreground(it->second[0]);
};
}
{
for (auto &p : id(l_pal)) {
  if (p.first == "t2") p.second = {0x3F3A36, 0xDCD3C7};
  if (p.first == "t3") p.second = {0x57504A, 0xC2B7A9};
}
id(l_pal).push_back({"mint", {0x0F766E, 0x5EEAD4}});
id(l_pal).push_back({"mint2", {0xB5EFE3, 0x123B3A}});
}
{
for (auto *f : {id(r14), id(r16), id(r20), id(r24), id(r32)})
  const_cast<lv_font_t *>(f->get_lv_font())->fallback = id(m20)->get_lv_font();
}
every(1000, []() {
{
if (!id(l_built) || id(l_sky_built)) return;
id(l_sky_built) = true;
auto &O = id(l_o);
auto BOX = id(l_box); auto LBL = id(l_lbl); auto SET = id(l_set); auto TAP = id(l_tap);
const lv_font_t *R14 = id(r14)->get_lv_font(), *R16 = id(r16)->get_lv_font(), *R20 = id(r20)->get_lv_font(),
                *R24 = id(r24)->get_lv_font(), *M28 = id(m28)->get_lv_font(), *M36 = id(m36)->get_lv_font();
lv_obj_t *pg = id(page_main)->obj;
lv_obj_t *sk = BOX(pg, 0, 0, 1024, 600, 0, "bg", "");
lv_obj_add_flag(sk, LV_OBJ_FLAG_CLICKABLE);
lv_obj_add_flag(sk, LV_OBJ_FLAG_HIDDEN);
O["sky"] = sk;
id(l_ev)(sk, LV_EVENT_GESTURE, [](lv_event_t *e) {
  lv_indev_t *in = lv_indev_active();
  if (in && lv_indev_get_gesture_dir(in) == LV_DIR_RIGHT) id(l_go)(0);
});
lv_obj_t *bk = BOX(sk, 16, 12, 72, 64, 18, "btn", "");
LBL(bk, 0, 16, 72, M28, "tx", "\U000F0141", 1);
TAP(bk, []() { id(l_go)(0); });
O["k_shape"] = id(l_shape)(sk, 0, 104, 20, "t3");
LBL(sk, 162, 30, 80, R24, "tx", "SKY", 0);
lv_obj_t *pw = BOX(sk, 236, 12, 64, 64, 32, "btn", "");
LBL(pw, 0, 18, 64, M28, "t2", "\U000F0425", 1);
O["k_pw"] = pw;
TAP(pw, []() {
  bool on = id(l_split)(id(ts_sky_main).state, '|')[0] == "on";
  id(l_do)("script.demo_display_sky", {{"what", "power"}, {"value", on ? "0" : "1"}});
});
LBL(sk, 318, 28, 36, M28, "t3", "\U000F00DE", 1);
O["k_bri"] = id(l_slider)(sk, 362, 34, 250, 20, 1, 100, "vio", [](int v) {
  id(l_do)("script.demo_display_sky", {{"what", "bri"}, {"value", to_string(v)}});
});
static const char *MD[4] = {"auto", "manual", "schedule", "kiosk"};
static const char *MN[4] = {"Auto", "Manual", "Schedule", "Kiosk"};
for (int i = 0; i < 4; i++) {
  lv_obj_t *c = BOX(sk, 640 + i * 94, 16, 88, 56, 14, "btn", "");
  lv_obj_set_style_border_width(c, 2, LV_PART_MAIN);
  SET(c, 2, "btn");
  LBL(c, 0, 18, 88, R16, "tx", MN[i], 1);
  O[std::string("k_md") + to_string(i)] = c;
  std::string v = MD[i];
  TAP(c, [v]() { id(l_do)("script.demo_display_sky", {{"what", "mode"}, {"value", v}}); });
}
lv_obj_t *st = BOX(sk, 16, 88, 992, 104, 0, "", "");
lv_obj_add_flag(st, LV_OBJ_FLAG_SCROLLABLE);
lv_obj_set_scroll_dir(st, LV_DIR_HOR);
lv_obj_set_scrollbar_mode(st, LV_SCROLLBAR_MODE_OFF);
lv_obj_set_flex_flow(st, LV_FLEX_FLOW_ROW);
lv_obj_set_style_pad_column(st, 8, LV_PART_MAIN);
lv_obj_remove_flag(st, LV_OBJ_FLAG_GESTURE_BUBBLE);
O["k_strip"] = st;
id(l_app_icon) = [](lv_obj_t *p, int x, int y, const std::string &name) -> lv_obj_t * {
  if (name == "Effects") {
    lv_obj_t *b = id(l_box)(p, x, y, 56, 56, 12, "vio2", "");
    id(l_lbl)(b, 0, 10, 56, id(m36)->get_lv_font(), "vio", "\U000F0068", 1);
    return b;
  }
  lv_obj_t *b = id(l_box)(p, x, y, 56, 56, 12, "btn", "");
  lv_obj_set_style_clip_corner(b, true, LV_PART_MAIN);
  int idx = -1, k = 0;
  for (auto &n : id(l_split)(id(ts_apps_names).state, '|')) { if (n == name) { idx = k; break; } k++; }
  lv_obj_t *im = lv_image_create(b);
  lv_obj_remove_flag(im, LV_OBJ_FLAG_CLICKABLE);
  std::string ini = name.empty() ? "?" : name.substr(0, 1);
  lv_obj_t *l = id(l_lbl)(b, 0, 14, 56, id(r24)->get_lv_font(), "t2", ini.c_str(), 1);
  id(l_atlas_objs).push_back({im, idx});
  if (id(l_atlas_ok) && idx >= 0) {
    int cols = std::max(1, atoi(id(l_split)(id(ts_apps_meta).state, '|')[0].c_str()));
    lv_image_set_src(im, &id(l_atlas));
    lv_obj_set_pos(im, -((idx % cols) * 64 + 4), -((idx / cols) * 64 + 4));
    id(l_sh)(l, false);
  } else id(l_sh)(im, false);
  return b;
};
id(l_apps_done) = []() {
  const lv_image_dsc_t *d = (const lv_image_dsc_t *) lv_image_get_src(id(lv_apps));
  if (d == nullptr || d->data == nullptr || d->header.w == 0) return;
  uint32_t sz = d->data_size ? d->data_size : (uint32_t) d->header.h * (d->header.stride ? d->header.stride : d->header.w * 2);
  id(l_atlas_px).assign(d->data, d->data + sz);
  id(l_atlas) = *d;
  id(l_atlas).data = id(l_atlas_px).data();
  id(l_atlas).data_size = sz;
  id(l_atlas_ok) = true;
  id(l_sky_names) = "";      
  id(l_upd_sky).execute();
};
id(l_build_strip) = []() {
  auto &O = id(l_o);
  lv_obj_t *st = O["k_strip"];
  for (uint32_t i = 0; i < lv_obj_get_child_count(st); i++) {
    auto *nm = (std::string *) lv_obj_get_user_data(lv_obj_get_child(st, i));
    delete nm;
  }
  lv_obj_clean(st);
  id(l_atlas_objs).clear();
  const lv_font_t *R14 = id(r14)->get_lv_font();
  lv_obj_t *all = id(l_box)(st, 0, 0, 92, 100, 16, "card", "bd");
  id(l_lbl)(all, 0, 18, 92, id(m36)->get_lv_font(), "vio", "\U000F003B", 1);
  id(l_lbl)(all, 0, 70, 92, R14, "t2", "All apps", 1);
  id(l_tap)(all, []() { id(l_open)("sky_apps"); });
  auto apps = id(l_split)(id(ts_sky_apps).state, '^');
  for (auto &a : apps) {
    auto f = id(l_split)(a, '~');
    if (f[0].empty()) continue;
    std::string name = f[0], an = f.size() > 3 ? f[3] : "";
    lv_obj_t *c = id(l_box)(st, 0, 0, 104, 100, 16, "card", "bd");
    id(l_app_icon)(c, 24, 8, name);
    lv_obj_t *l = id(l_lbl)(c, 4, 68, 96, R14, "tx", name.c_str(), 1);
    (void) l;
    if (!an.empty() && an != name) {
      lv_obj_t *mk = id(l_box)(c, 70, 4, 30, 24, 8, "vio2", "");
      id(l_lbl)(mk, 0, 2, 30, id(m20)->get_lv_font(), "vio", "\U000F0B38", 1);
    }
    lv_obj_set_user_data(c, (void *) new std::string(name));
    id(l_tap)(c, [name]() { id(l_do)("script.demo_display_sky", {{"what", "view"}, {"value", name}}); });
  }
  lv_obj_t *g = O["k_grid"];
  for (uint32_t i = 0; i < lv_obj_get_child_count(g); i++) delete (std::string *) lv_obj_get_user_data(lv_obj_get_child(g, i));
  lv_obj_clean(g);
  for (auto &a : apps) {
    auto f = id(l_split)(a, '~');
    if (f[0].empty()) continue;
    std::string name = f[0], an = f.size() > 3 ? f[3] : "";
    lv_obj_t *c = id(l_box)(g, 0, 0, 112, 120, 16, "card2", "bd");
    id(l_app_icon)(c, 28, 10, name);
    id(l_lbl)(c, 4, 72, 104, R14, "tx", name.c_str(), 1);
    if (!an.empty() && an != name) id(l_lbl)(c, 4, 94, 104, id(r14)->get_lv_font(), "t3", an.c_str(), 1);
    lv_obj_set_user_data(c, (void *) new std::string(name));
    id(l_tap)(c, [name]() {
      id(l_do)("script.demo_display_sky", {{"what", "view"}, {"value", name}});
      id(l_close)();
    });
  }
};
O["k_app"] = LBL(sk, 24, 204, 300, R24, "tx", "", 0);
O["k_sub"] = LBL(sk, 24, 236, 300, R14, "t3", "", 0);
lv_obj_t *play = BOX(sk, 300, 200, 124, 56, 16, "vio", "");
O["k_play_i"] = LBL(play, 6, 12, 30, M28, "white", "\U000F040A", 1);
O["k_play_t"] = LBL(play, 36, 18, 86, R14, "white", "Play on SKY", 0);
O["k_play"] = play;
TAP(play, []() {
  std::string v = id(ts_sky_view).state;
  if (!v.empty() && v != "unknown") id(l_do)("script.demo_display_sky", {{"what", "activate"}, {"value", v}});
});
lv_obj_t *sum = BOX(sk, 24, 264, 404, 324, 14, "card2", "");
lv_obj_add_flag(sum, LV_OBJ_FLAG_SCROLLABLE);
lv_obj_set_scroll_dir(sum, LV_DIR_VER);
lv_obj_remove_flag(sum, LV_OBJ_FLAG_GESTURE_BUBBLE);
lv_obj_set_parent(id(lv_sum), sum);
lv_obj_set_pos(id(lv_sum), 2, 2);
lv_obj_remove_flag(id(lv_sum), LV_OBJ_FLAG_CLICKABLE);
lv_obj_t *taps = BOX(sum, 2, 2, 400, 480, 0, "", "");
O["k_sum"] = sum; O["k_taps"] = taps;
id(l_sum_done) = []() {
  auto &O = id(l_o);
  lv_obj_t *t = O["k_taps"];
  lv_obj_clean(t);
  int idx = 0;
  for (auto &c : id(l_split)(id(ts_sum_cells).state, ';')) {
    auto f = id(l_split)(c, ',');
    if (f.size() < 5) { idx++; continue; }
    lv_obj_t *b = id(l_box)(t, atoi(f[0].c_str()), atoi(f[1].c_str()), atoi(f[2].c_str()), atoi(f[3].c_str()), 6, "", "");
    lv_obj_set_style_bg_color(b, lv_color_hex(0xFFFFFF), LV_PART_MAIN);
    int i = idx;
    bool all = f[4] == "all";
    id(l_tap)(b, [i, all]() {
      if (all) id(l_pick_wait) = true;
      id(l_do)("script.demo_display_sky_cell", {{"index", to_string(i)}});
    });
    idx++;
  }
  lv_obj_set_height(t, lv_obj_get_height(id(lv_sum)));
};
lv_obj_t *ui = BOX(sk, 444, 200, 564, 388, 14, "card2", "");
lv_obj_add_flag(ui, LV_OBJ_FLAG_SCROLLABLE);
lv_obj_set_scroll_dir(ui, LV_DIR_VER);
lv_obj_set_flex_flow(ui, LV_FLEX_FLOW_COLUMN);
lv_obj_set_style_pad_all(ui, 12, LV_PART_MAIN);
lv_obj_set_style_pad_row(ui, 12, LV_PART_MAIN);
lv_obj_remove_flag(ui, LV_OBJ_FLAG_GESTURE_BUBBLE);
O["k_ui"] = ui;
id(l_build_ui) = []() {
  auto &O = id(l_o);
  lv_obj_t *ui = O["k_ui"];
  const std::string &d = id(ts_sky_ui).state;
  for (uint32_t i = 0; i < lv_obj_get_child_count(ui); i++) {
    lv_obj_t *row = lv_obj_get_child(ui, i);
    for (uint32_t j = 0; j < lv_obj_get_child_count(row); j++)
      if (lv_obj_has_state(lv_obj_get_child(row, j), LV_STATE_PRESSED)) return;
  }
  if (d == id(l_sky_ui_last)) return;
  id(l_sky_ui_last) = d;
  int32_t sy = lv_obj_get_scroll_y(ui);
  id(l_col_obj) = nullptr;
  lv_obj_clean(ui);
  const lv_font_t *R14 = id(r14)->get_lv_font(), *R16 = id(r16)->get_lv_font(), *R20 = id(r20)->get_lv_font();
  const lv_font_t *M20 = id(m20)->get_lv_font(), *M28 = id(m28)->get_lv_font();
  auto pretty = [](std::string l) {
    size_t p = l.find(" (more info");
    if (p != std::string::npos) l = l.substr(0, p);
    p = l.find(" (extra)");
    if (p != std::string::npos) l.erase(p, 8);
    p = l.find(" preset:");
    if (p != std::string::npos) l.replace(p, 8, ":");
    return l;
  };
  auto row = [&](int h) {
    lv_obj_t *r = id(l_box)(ui, 0, 0, 540, h, 12, "", "");
    return r;
  };
  int shown = 0;
  for (auto &c : id(l_split)(d, '^')) {
    auto f = id(l_split)(c, '~');
    if (f.size() < 6 || f[5] != "1") continue;
    std::string type = f[0], label = pretty(f[1]), ent = f[2], val = f[3], extra = f[4];
    shown++;
    if (type == "seg") {
      auto opts = id(l_split)(extra, '`');
      int n = opts.size();
      int per = n <= 4 ? n : (n <= 6 ? 3 : 4);
      int rows = (n + per - 1) / std::max(1, per);
      lv_obj_t *r = row(28 + rows * 56);
      id(l_lbl)(r, 0, 0, 540, R16, "t2", label.c_str(), 0);
      int w = (540 - (per - 1) * 8) / std::max(1, per);
      for (int i = 0; i < n; i++) {
        lv_obj_t *b = id(l_box)(r, (i % per) * (w + 8), 26 + (i / per) * 56, w, 48, 12, opts[i] == val ? "vio2" : "btn", "");
        lv_obj_set_style_border_width(b, 2, LV_PART_MAIN);
        id(l_set)(b, 2, opts[i] == val ? "vio" : "btn");
        id(l_lbl)(b, 4, 14, w - 8, R16, "tx", opts[i].c_str(), 1);
        std::string o = opts[i];
        id(l_tap)(b, [ent, o]() { id(l_do)("script.demo_display_sky", {{"what", "set"}, {"entity", ent}, {"value", o}}); });
      }
    } else if (type == "sw") {
      lv_obj_t *r = row(52);
      id(l_lbl)(r, 0, 14, 420, R20, "tx", label.c_str(), 0);
      bool on = val == "on";
      lv_obj_t *t = id(l_box)(r, 452, 4, 84, 44, 22, on ? "vio" : "btn2", "");
      id(l_box)(t, on ? 44 : 4, 4, 36, 36, 18, "knob", "");
      id(l_tap)(t, [ent, on]() { id(l_do)("script.demo_display_sky", {{"what", "set"}, {"entity", ent}, {"value", on ? "0" : "1"}}); });
    } else if (type == "num") {
      auto mm = id(l_split)(extra, '`');
      float mn = mm.size() > 0 ? atof(mm[0].c_str()) : 0, mx = mm.size() > 1 ? atof(mm[1].c_str()) : 100,
            stp = mm.size() > 2 ? atof(mm[2].c_str()) : 1;
      if (stp <= 0) stp = 1;
      lv_obj_t *r = row(76);
      id(l_lbl)(r, 0, 0, 400, R16, "t2", label.c_str(), 0);
      lv_obj_t *v = id(l_lbl)(r, 420, 0, 116, R16, "tx", "", 2);
      int steps = (int) lroundf((mx - mn) / stp);
      float cur = atof(val.c_str());
      lv_obj_t *s = id(l_slider)(r, 8, 38, 524, 22, 0, std::max(1, steps), "vio", [ent, mn, stp](int x) {
        id(l_do)("script.demo_display_sky", {{"what", "set"}, {"entity", ent}, {"value", str_sprintf("%g", mn + x * stp)}});
      });
      lv_slider_set_value(s, (int) lroundf((cur - mn) / stp), LV_ANIM_OFF);
      lv_label_set_text(v, str_sprintf("%g", cur).c_str());
      id(l_ev)(s, LV_EVENT_VALUE_CHANGED, [v, mn, stp](lv_event_t *e) {
        lv_label_set_text(v, str_sprintf("%g", mn + lv_slider_get_value((lv_obj_t *) lv_event_get_target(e)) * stp).c_str());
      });
    } else if (type == "cols") {
      auto vals = id(l_split)(val, '`');
      auto ents = id(l_split)(extra, '`');
      int n = std::min(vals.size(), ents.size());
      int rows = (n + 9) / 10;
      lv_obj_t *r = row(28 + rows * 54);
      id(l_lbl)(r, 0, 0, 540, R16, "t2", label.c_str(), 0);
      for (int i = 0; i < n; i++) {
        auto vv = id(l_split)(vals[i], ',');
        bool on = vv.size() > 1 && vv[0] == "1";
        uint32_t rgb = vv.size() > 1 ? (uint32_t) strtoul(vv[1].c_str(), nullptr, 16) : 0;
        lv_obj_t *b = id(l_box)(r, (i % 10) * 54, 28 + (i / 10) * 54, 46, 46, 23, "", "");
        lv_obj_set_style_border_width(b, 3, LV_PART_MAIN);
        if (on) {
          lv_obj_set_style_bg_opa(b, LV_OPA_COVER, LV_PART_MAIN);
          lv_obj_set_style_bg_color(b, lv_color_hex(rgb), LV_PART_MAIN);
          id(l_set)(b, 2, "card");
        } else {
          id(l_set)(b, 2, "btn2");
          id(l_lbl)(b, 0, 10, 40, id(m20)->get_lv_font(), "t3", "\U000F0415", 1);
        }
        std::string e = ents[i];
        id(l_tap)(b, [e, b]() { id(l_col_target) = e; id(l_col_obj) = b; id(l_open)("sky_col"); });
      }
    } else if (type == "pick") {
      lv_obj_t *r = row(60);
      lv_obj_set_style_bg_opa(r, LV_OPA_COVER, LV_PART_MAIN);
      id(l_set)(r, 0, "btn");
      id(l_lbl)(r, 14, 6, 400, R14, "t2", label.c_str(), 0);
      std::string vv = val;
      size_t sp = vv.find(' ');
      if (sp != std::string::npos && sp < 4 && isdigit(vv[0])) vv = vv.substr(sp + 1);
      id(l_lbl)(r, 14, 28, 440, R20, "tx", vv.c_str(), 0);
      id(l_lbl)(r, 480, 14, 40, M28, "t2", "\U000F0570", 1);
      std::string kind = extra;
      id(l_tap)(r, [ent, kind]() { id(l_pick_req)(ent, kind, "", -1); });
    } else if (type == "lib") {
      auto ex = id(l_split)(extra, '`');
      while (ex.size() < 2) ex.push_back("");
      lv_obj_t *r = row(84);
      lv_obj_set_style_bg_opa(r, LV_OPA_COVER, LV_PART_MAIN);
      id(l_set)(r, 0, "vio2");
      id(l_lbl)(r, 14, 6, 400, R14, "vio", label.c_str(), 0);
      bool none = val.empty() || val == "unknown";
      std::string l1 = none ? std::string("Search pictures") : ("\u201C" + val + "\u201D \u00B7 " + ex[0] + " pictures");
      id(l_lbl)(r, 14, 28, 440, R20, "tx", l1.c_str(), 0);
      std::string l2 = (ex[1].empty() || ex[1] == "No pictures") ? std::string("Divoom gallery, LaMetric icons, folder") : ("Chosen: " + ex[1]);
      id(l_lbl)(r, 14, 56, 440, R14, "t2", l2.c_str(), 0);
      id(l_lbl)(r, 470, 24, 60, M28, "vio", "\U000F0974", 1);
      id(l_tap)(r, []() { id(l_open)("sky_lib"); });
    }
  }
  if (shown == 0) id(l_lbl)(ui, 0, 0, 540, R16, "t3", "No further settings for this app.", 0);
  lv_obj_update_layout(ui);
  lv_obj_scroll_to_y(ui, sy, LV_ANIM_OFF);
};
{
  lv_obj_t *c = id(l_panel)("sky_apps", "All apps on the SKY", "\U000F003B", 1000, 580);
  lv_obj_t *g = BOX(c, 16, 0, 968, 496, 0, "", "");
  lv_obj_add_flag(g, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_set_scroll_dir(g, LV_DIR_VER);
  lv_obj_set_flex_flow(g, LV_FLEX_FLOW_ROW_WRAP);
  lv_obj_set_style_pad_column(g, 8, LV_PART_MAIN);
  lv_obj_set_style_pad_row(g, 8, LV_PART_MAIN);
  lv_obj_remove_flag(g, LV_OBJ_FLAG_GESTURE_BUBBLE);
  O["k_grid"] = g;
  id(l_on_open)["sky_apps"] = []() { id(l_refresh) = nullptr; };
}
{
  lv_obj_t *c = id(l_panel)("sky_col", "Colour", "\U000F03D8", 760, 300);
  static const uint32_t SC[14] = {0xFF0000, 0xFF6A00, 0xFFC400, 0xFFFF00, 0x7CFF00, 0x00C42E, 0x00FFC8,
                                  0x00C8FF, 0x0050FF, 0x6A00FF, 0xC400FF, 0xFF00A0, 0xFFFFFF, 0xFFB46B};
  for (int i = 0; i < 14; i++) {
    lv_obj_t *b = BOX(c, 32 + (i % 7) * 100, 8 + (i / 7) * 92, 80, 80, 40, "", "");
    lv_obj_set_style_bg_opa(b, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_bg_color(b, lv_color_hex(SC[i]), LV_PART_MAIN);
    std::string hx = str_sprintf("on,%06x", (unsigned) SC[i]);
    uint32_t col = SC[i];
    TAP(b, [hx, col]() {
      id(l_do)("script.demo_display_sky", {{"what", "set"}, {"entity", id(l_col_target)}, {"value", hx}});
      lv_obj_t *o = id(l_col_obj);
      if (o != nullptr) {
        lv_obj_clean(o);
        lv_obj_set_style_bg_opa(o, LV_OPA_COVER, LV_PART_MAIN);
        lv_obj_set_style_bg_color(o, lv_color_hex(col), LV_PART_MAIN);
        id(l_set)(o, 2, "card");
      }
      id(l_close)();
    });
  }
  lv_obj_t *off = BOX(c, 32, 8 + 2 * 92, 680, 0, 0, "", "");
  (void) off;
  id(l_on_open)["sky_col"] = []() { id(l_refresh) = nullptr; };
  lv_obj_t *card = id(l_ovs)["sky_col"][1];
  lv_obj_t *ob = BOX(card, 760 - 200, 12, 96, 56, 16, "btn", "");
  LBL(ob, 0, 16, 96, R16, "tx", "Off", 1);
  TAP(ob, []() {
    id(l_do)("script.demo_display_sky", {{"what", "set"}, {"entity", id(l_col_target)}, {"value", "off"}});
    id(l_close)();
  });
}
{
  lv_obj_t *c = id(l_panel)("sky_pick", "", "\U000F0570", 1024, 600);
  lv_obj_t *card = id(l_ovs)["sky_pick"][1];
  O["p_title"] = lv_obj_get_child(card, 1);
  lv_obj_set_width(O["p_title"], 470);
  lv_obj_t *pv = BOX(card, 560, 12, 72, 56, 16, "btn", "");
  LBL(pv, 0, 13, 72, M28, "tx", "\U000F0141", 1);
  O["p_page"] = LBL(card, 636, 28, 120, R20, "tx", "", 1);
  lv_obj_t *nx = BOX(card, 760, 12, 72, 56, 16, "btn", "");
  LBL(nx, 0, 13, 72, M28, "tx", "\U000F0142", 1);
  auto nav = [](int d) {
    auto &m = id(l_pick_meta);
    if (m.size() < 10) return;
    int p = atoi(m[0].c_str()) + d, n = std::max(1, atoi(m[1].c_str()));
    if (p < 0) p = n - 1;
    if (p >= n) p = 0;
    id(l_pick_req)(m[8], m[6], m[7], p);
  };
  TAP(pv, [nav]() { nav(-1); });
  TAP(nx, [nav]() { nav(1); });
  lv_obj_set_parent(id(lv_pick), c);
  lv_obj_set_pos(id(lv_pick), 12, 0);
  lv_obj_remove_flag(id(lv_pick), LV_OBJ_FLAG_CLICKABLE);
  lv_obj_t *sel = BOX(c, 0, 0, 10, 10, 10, "", "yel");
  lv_obj_set_style_border_width(sel, 4, LV_PART_MAIN);
  lv_obj_add_flag(sel, LV_OBJ_FLAG_HIDDEN);
  O["p_sel"] = sel;
  lv_obj_t *load = LBL(c, 12, 220, 1000, R24, "t2", "Loading...", 1);
  O["p_load"] = load;
  lv_obj_t *grid = BOX(c, 12, 0, 1000, 480, 0, "", "");
  lv_obj_add_flag(grid, LV_OBJ_FLAG_CLICKABLE);
  id(l_ev)(grid, LV_EVENT_CLICKED, [](lv_event_t *e) {
    if (lv_obj_has_flag(id(lv_pick), LV_OBJ_FLAG_HIDDEN)) return;
    auto &m = id(l_pick_meta);
    if (m.size() < 10) return;
    lv_indev_t *in = lv_indev_active();
    if (!in) return;
    lv_point_t p;
    lv_indev_get_point(in, &p);
    lv_area_t a;
    lv_obj_get_coords((lv_obj_t *) lv_event_get_current_target(e), &a);
    int cols = std::max(1, atoi(m[2].c_str())), rows = std::max(1, atoi(m[3].c_str())), n = atoi(m[5].c_str());
    int cx = (p.x - a.x1) * cols / 1000, cy = (p.y - a.y1) * rows / 480;
    int i = cy * cols + cx;
    if (i < 0 || i >= n) return;
    lv_obj_t *s = id(l_o)["p_sel"];
    lv_obj_set_pos(s, 12 + cx * 1000 / cols, cy * 480 / rows);
    lv_obj_set_size(s, 1000 / cols, 480 / rows);
    id(l_sh)(s, true);
    id(l_do)("script.demo_display_sky_pick", {{"index", to_string(i)}});
  });
  auto strip = [&](const char *key) {
    lv_obj_t *s = BOX(c, 12, 484, 1000, 40, 0, "", "");
    O[key] = s;
    return s;
  };
  lv_obj_t *az = strip("p_az");
  for (int i = 0; i < 26; i++) {
    char ch[2] = {(char) ('A' + i), 0};
    lv_obj_t *b = BOX(az, i * 27, 2, 25, 36, 8, "btn", "");
    LBL(b, 0, 9, 25, R14, "tx", ch, 1);
    std::string f = std::string("az:") + ch;
    TAP(b, [f]() {
      auto &m = id(l_pick_meta);
      if (m.size() < 10) return;
      std::string flt = f;
      if (m[7].find("anim:1") != std::string::npos) flt += ",anim:1";
      id(l_pick_req)(m[8], m[6], flt, 0);
    });
  }
  lv_obj_t *an = BOX(c, 730, 484, 282, 40, 0, "", "");
  O["p_anim"] = an;
  for (int i = 0; i < 2; i++) {
    lv_obj_t *b = BOX(an, 8 + i * 138, 2, 130, 36, 10, "btn", "");
    LBL(b, 0, 9, 130, R14, "tx", i == 0 ? "Static" : "Animated", 1);
    O[i == 0 ? "p_anim0" : "p_anim1"] = b;
    std::string f = i == 0 ? "" : "anim:1";
    TAP(b, [f]() {
      auto &m = id(l_pick_meta);
      if (m.size() >= 10) id(l_pick_req)(m[8], m[6], f, 0);
    });
  }
  lv_obj_t *fm = strip("p_fam");
  static const char *FN[6] = {"all", "warm", "cool", "pastel", "rainbow", "dark"};
  static const char *FL[6] = {"All", "Warm", "Cool", "Pastel", "Rainbow", "Dark"};
  for (int i = 0; i < 6; i++) {
    lv_obj_t *b = BOX(fm, i * 120, 2, 112, 36, 10, "btn", "");
    LBL(b, 0, 9, 112, R14, "tx", FL[i], 1);
    std::string f = std::string("fam:") + FN[i];
    TAP(b, [f]() { auto &m = id(l_pick_meta); if (m.size() >= 10) id(l_pick_req)(m[8], m[6], f, 0); });
  }
  lv_obj_t *pwk = strip("p_pw");
  for (int i = 0; i < 5; i++) {
    lv_obj_t *b = BOX(pwk, i * 120, 2, 112, 36, 10, "btn", "");
    std::string t = i == 0 ? "All" : str_sprintf("%d colours", i + 1);
    LBL(b, 0, 9, 112, R14, "tx", t.c_str(), 1);
    std::string f = i == 0 ? "" : str_sprintf("c%d", i + 1);
    TAP(b, [f]() { auto &m = id(l_pick_meta); if (m.size() >= 10) id(l_pick_req)(m[8], m[6], f, 0); });
  }
  lv_obj_t *lbs = strip("p_lib");
  {
    struct { const char *ic, *t, *bg, *fg; int act; } la[3] = {
      {"\U000F0349", "New search", "btn", "tx", 0}, {"\U000F040A", "Show on SKY", "vio", "white", 1},
      {"\U000F024D", "Save to folder", "btn", "tx", 2}};
    for (int i = 0; i < 3; i++) {
      lv_obj_t *b = BOX(lbs, i * 252, 0, 240, 40, 12, la[i].bg, "");
      LBL(b, 10, 6, 30, M28, la[i].fg, la[i].ic, 1);
      LBL(b, 48, 11, 186, R16, la[i].fg, la[i].t, 0);
      int a = la[i].act;
      TAP(b, [a]() {
        if (a == 0) id(l_open)("sky_lib");
        else id(l_do)("script.demo_display_sky", {{"what", a == 1 ? "lib_show" : "lib_save"}});
      });
    }
  }
  for (const char *k : {"p_az", "p_anim", "p_fam", "p_pw", "p_lib"}) id(l_sh)(O[k], false);
  id(l_pick_req) = [](const std::string &ent, const std::string &kind, const std::string &flt, int page) {
    id(l_pick_wait) = true;
    id(l_pick_pending) = false;
    id(l_txt)(id(l_o)["p_load"], "Loading...");
    id(l_sh)(id(l_o)["p_load"], true);
    id(l_sh)(id(l_o)["p_sel"], false);
    id(l_sh)(id(lv_pick), false);
    if (id(l_ov) != "sky_pick") id(l_open)("sky_pick");
    id(l_do)("script.demo_display_sky_picker", {{"entity", ent}, {"kind", kind}, {"filter", flt}, {"page", to_string(page)}});
  };
  id(l_pick_done) = []() {
    auto &O = id(l_o);
    id(l_sh)(O["p_load"], false);
    id(l_sh)(id(lv_pick), true);
    auto &m = id(l_pick_meta);
    if (m.size() >= 10) {
      int sel = atoi(m[4].c_str()), cols = std::max(1, atoi(m[2].c_str())), rows = std::max(1, atoi(m[3].c_str()));
      if (sel >= 0) {
        lv_obj_t *s = O["p_sel"];
        lv_obj_set_pos(s, 12 + (sel % cols) * 1000 / cols, (sel / cols) * 480 / rows);
        lv_obj_set_size(s, 1000 / cols, 480 / rows);
        id(l_sh)(s, true);
        lv_obj_move_foreground(s);
      } else id(l_sh)(O["p_sel"], false);
    }
  };
  id(l_on_open)["sky_pick"] = []() { id(l_refresh) = nullptr; };
}
{
  lv_obj_t *c = id(l_panel)("sky_lib", "Picture library", "\U000F0974", 1024, 600);
  lv_obj_t *fld = BOX(c, 12, 0, 600, 60, 14, "card", "vio");
  lv_obj_set_style_border_width(fld, 2, LV_PART_MAIN);
  LBL(fld, 10, 14, 32, M28, "t3", "\U000F0349", 1);
  O["lb_txt"] = LBL(fld, 50, 16, 530, R24, "tx", "", 0);
  O["lb_cur"] = BOX(fld, 50, 14, 3, 30, 0, "vio", "");
  lv_obj_t *sb = BOX(c, 624, 0, 180, 60, 14, "vio", "");
  LBL(sb, 14, 14, 32, M28, "white", "\U000F0349", 1);
  LBL(sb, 54, 19, 120, R20, "white", "Search", 0);
  TAP(sb, []() { id(l_lib_search)(id(l_lib_q)); });
  O["lb_n"] = LBL(c, 818, 6, 190, R20, "tx", "", 0);
  O["lb_st"] = LBL(c, 818, 34, 190, R14, "t3", "", 0);
  LBL(c, 12, 84, 32, M28, "t3", "\U000F02DA", 1);
  lv_obj_t *rc = BOX(c, 52, 72, 948, 52, 0, "", "");
  lv_obj_set_flex_flow(rc, LV_FLEX_FLOW_ROW);
  lv_obj_set_style_pad_column(rc, 8, LV_PART_MAIN);
  lv_obj_remove_flag(rc, LV_OBJ_FLAG_SCROLLABLE);
  O["lb_rec"] = rc;
  const int X0 = 12, KW = 62, KH = 60, G = 4, Y0 = 136;
  id(l_lib_keys).clear();
  auto key = [](int k) {
    std::string &q = id(l_lib_q);
    if (k < 26) {
      std::string ch = lv_label_get_text(lv_obj_get_child(id(l_lib_keys)[k], 0));
      if (ch.size() == 1 && ch[0] >= 'A' && ch[0] <= 'Z') ch[0] = ch[0] - 'A' + 'a';
      else if (ch.size() == 2) {
        uint32_t v = ((ch[0] & 0x1F) << 6) | (ch[1] & 0x3F);
        if (v >= 0xC0 && v <= 0xDE && v != 0xD7) v += 0x20;
        else if (v >= 0x100 && v < 0x180) {
          bool odd_upper = (v >= 0x139 && v <= 0x148) || (v >= 0x179 && v <= 0x17E);
          if ((v % 2 == 1) == odd_upper) v += 1;
        }
        ch = std::string() + (char) (0xC0 | (v >> 6)) + (char) (0x80 | (v & 0x3F));
      }
      if (q.size() < 48) q += ch;
    } else if (k == 26) {
      if (!q.empty() && q.back() != ' ' && q.size() < 48) q += ' ';
    } else if (k == 27) {
      while (!q.empty()) {
        unsigned char b = q.back();
        q.pop_back();
        if ((b & 0xC0) != 0x80) break;
      }
    } else if (k == 28) {
      id(l_lib_mode) = id(l_lib_mode) == 1 ? 0 : 1;
    } else if (k == 29) {
      id(l_lib_mode) = id(l_lib_mode) == 2 ? 0 : 2;
    } else if (k == 30) {
      id(l_lib_search)(q);
      return;
    }
    id(l_lib_refresh)();
  };
  for (int k = 0; k < 28; k++) {
    lv_obj_t *b = BOX(c, X0 + (k % 7) * (KW + G), Y0 + (k / 7) * (KH + G), KW, KH, 10, k == 27 ? "btn2" : "btn", "");
    LBL(b, 0, k < 26 ? 16 : 16, KW, k < 26 ? R24 : M28, "tx", k == 26 ? "\U000F1050" : (k == 27 ? "\U000F0B5C" : ""), 1);
    id(l_lib_keys).push_back(b);
    TAP(b, [key, k]() { key(k); });
  }
  {
    struct { int code, col, span; const char *bg; } bot[3] = {{28, 0, 2, "btn2"}, {29, 2, 3, "btn2"}, {30, 5, 2, "vio"}};
    for (auto &d : bot) {
      int w = d.span * KW + (d.span - 1) * G;
      lv_obj_t *b = BOX(c, X0 + d.col * (KW + G), Y0 + 4 * (KH + G), w, KH, 10, d.bg, "");
      lv_obj_t *l = LBL(b, 0, d.code == 30 ? 16 : 18, w, d.code == 30 ? M28 : R20, d.code == 30 ? "white" : "tx",
                        d.code == 30 ? "\U000F0349" : (d.code == 28 ? "123" : "ÄÖÜ ß"), 1);
      if (d.code == 28) O["lb_k123"] = l;
      if (d.code == 29) O["lb_kuml"] = l;
      int code = d.code;
      TAP(b, [key, code]() { key(code); });
    }
  }
  static const char *LSRC[3] = {"Divoom gallery", "LaMetric icons", "Folder"};
  static const char *LSRN[3] = {"Divoom", "LaMetric", "Folder"};
  static const char *LSZ[4] = {"Any size", "16×16", "32×32", "64×64"};
  static const char *LSZN[4] = {"Any", "16×16", "32×32", "64×64"};
  LBL(c, 500, 136, 300, R14, "t2", "Source", 0);
  for (int i = 0; i < 3; i++) {
    lv_obj_t *b = BOX(c, 500 + i * 168, 158, 160, 56, 12, "btn", "");
    lv_obj_set_style_border_width(b, 2, LV_PART_MAIN);
    SET(b, 2, "btn");
    LBL(b, 0, 17, 160, R16, "tx", LSRN[i], 1);
    O[std::string("lb_src") + to_string(i)] = b;
    std::string v = LSRC[i];
    TAP(b, [v]() { id(l_do)("script.demo_display_sky", {{"what", "lib_src"}, {"value", v}}); });
  }
  LBL(c, 500, 226, 300, R14, "t2", "Size", 0);
  for (int i = 0; i < 4; i++) {
    lv_obj_t *b = BOX(c, 500 + i * 126, 248, 118, 56, 12, "btn", "");
    lv_obj_set_style_border_width(b, 2, LV_PART_MAIN);
    SET(b, 2, "btn");
    LBL(b, 0, 17, 118, R16, "tx", LSZN[i], 1);
    O[std::string("lb_sz") + to_string(i)] = b;
    std::string v = LSZ[i];
    TAP(b, [v]() { id(l_do)("script.demo_display_sky", {{"what", "lib_size"}, {"value", v}}); });
  }
  O["lb_ch"] = LBL(c, 500, 320, 500, R16, "t2", "", 0);
  {
    struct { const char *ic, *t, *bg, *fg; int act; } la[3] = {
      {"\U000F0570", "Results", "btn", "tx", 0}, {"\U000F040A", "Show on SKY", "vio", "white", 1},
      {"\U000F024D", "Save", "btn", "tx", 2}};
    for (int i = 0; i < 3; i++) {
      lv_obj_t *b = BOX(c, 500 + i * 170, 352, 160, 64, 14, la[i].bg, "");
      LBL(b, 8, 18, 32, M28, la[i].fg, la[i].ic, 1);
      LBL(b, 44, 22, 112, R16, la[i].fg, la[i].t, 0);
      int a = la[i].act;
      TAP(b, [a]() {
        if (a == 0) id(l_pick_req)("select.demo_sky_effects_picture_library_choice", "library", "", -1);
        else id(l_do)("script.demo_display_sky", {{"what", a == 1 ? "lib_show" : "lib_save"}});
      });
    }
  }
  id(l_lib_refresh) = []() {
    auto &O = id(l_o);
    if (O.find("lb_txt") == O.end() || id(l_lib_keys).size() < 26) return;
    static const char *SETS[3][26] = {
      {"A","B","C","D","E","F","G","H","I","J","K","L","M","N","O","P","Q","R","S","T","U","V","W","X","Y","Z"},
      {"1","2","3","4","5","6","7","8","9","0","-","'","&",".",",","!","?","(",")",":","/","+","#","@","$","%"},
      {"Ä","Ö","Ü","ß","É","È","Ê","À","Á","Â","Ç","Ñ","Í","Ó","Ú","Ò","Ô","Å","Ø","Æ","Ł","Ž","Č","Ş","Ğ","Ś"}};
    static const char *SRC[3] = {"Divoom gallery", "LaMetric icons", "Folder"};
    static const char *SZ[4] = {"Any size", "16×16", "32×32", "64×64"};
    int m = id(l_lib_mode);
    for (int k = 0; k < 26; k++) lv_label_set_text(lv_obj_get_child(id(l_lib_keys)[k], 0), SETS[m][k]);
    lv_label_set_text(O["lb_k123"], m == 1 ? "ABC" : "123");
    lv_label_set_text(O["lb_kuml"], m == 2 ? "ABC" : "ÄÖÜ ß");
    const std::string &q = id(l_lib_q);
    if (q.empty()) {
      lv_label_set_text(O["lb_txt"], "Words, e.g. heart, cat, rain");
      id(l_set)(O["lb_txt"], 1, "t3");
      lv_obj_set_x(O["lb_cur"], 50);
    } else {
      std::string shown = q;
      lv_point_t sz;
      while (true) {
        lv_text_get_size(&sz, shown.c_str(), id(r24)->get_lv_font(), 0, 0, LV_COORD_MAX, LV_TEXT_FLAG_NONE);
        if (sz.x <= 520 || shown.size() < 2) break;
        size_t cut = 1;
        while (cut < shown.size() && ((unsigned char) shown[cut] & 0xC0) == 0x80) cut++;
        shown = shown.substr(cut);
      }
      lv_label_set_text(O["lb_txt"], shown.c_str());
      id(l_set)(O["lb_txt"], 1, "tx");
      lv_obj_set_x(O["lb_cur"], 52 + sz.x);
    }
    auto d = id(l_split)(id(ts_sky_lib).state, '~');
    while (d.size() < 7) d.push_back("");
    for (int i = 0; i < 3; i++) {
      bool a = d[1] == SRC[i];
      lv_obj_t *b = O[std::string("lb_src") + to_string(i)];
      id(l_set)(b, 0, a ? "vio2" : "btn");
      id(l_set)(b, 2, a ? "vio" : "btn");
    }
    for (int i = 0; i < 4; i++) {
      bool a = d[2] == SZ[i];
      lv_obj_t *b = O[std::string("lb_sz") + to_string(i)];
      id(l_set)(b, 0, a ? "vio2" : "btn");
      id(l_set)(b, 2, a ? "vio" : "btn");
    }
    bool has = !d[3].empty() && d[3] != "unknown" && d[3] != "unavailable" && !d[0].empty() && d[0] != "unknown";
    id(l_txt)(O["lb_n"], has ? d[3] + " pictures" : std::string(""));
    id(l_txt)(O["lb_st"], has ? d[4] : std::string(""));
    id(l_txt)(O["lb_ch"], (d[5].empty() || d[5] == "No pictures" || d[5] == "unknown") ? std::string("No picture chosen yet")
                                                                                          : "Chosen: " + d[5]);
    if (d[6] != id(l_lib_rec_last)) {
      id(l_lib_rec_last) = d[6];
      lv_obj_t *rc = O["lb_rec"];
      lv_obj_clean(rc);
      int n = 0;
      for (auto &t : id(l_split)(d[6], '`')) {
        if (t.empty() || n >= 5) continue;
        n++;
        lv_point_t s;
        lv_text_get_size(&s, t.c_str(), id(r16)->get_lv_font(), 0, 0, LV_COORD_MAX, LV_TEXT_FLAG_NONE);
        int w = std::min(240, std::max(80, (int) s.x + 40));
        lv_obj_t *b = id(l_box)(rc, 0, 0, w, 52, 26, "btn", "bd");
        id(l_lbl)(b, 8, 15, w - 16, id(r16)->get_lv_font(), "tx", t.c_str(), 1);
        std::string term = t;
        id(l_tap)(b, [term]() { id(l_lib_search)(term); });
      }
      if (n == 0) id(l_lbl)(rc, 0, 0, 400, id(r16)->get_lv_font(), "t3", "Your last searches appear here", 0);
    }
  };
  id(l_lib_search) = [](const std::string &q) {
    std::string t = q;
    while (!t.empty() && t.back() == ' ') t.pop_back();
    while (!t.empty() && t.front() == ' ') t.erase(0, 1);
    if (t.empty()) return;
    id(l_lib_q) = t;
    auto &O = id(l_o);
    id(l_pick_wait) = true;
    id(l_sh)(O["p_load"], true);
    id(l_sh)(O["p_sel"], false);
    id(l_sh)(id(lv_pick), false);
    id(l_txt)(O["p_title"], "Picture library: " + t);
    if (id(l_ov) != "sky_pick") id(l_open)("sky_pick");
    id(l_do)("script.demo_display_sky", {{"what", "lib_search"}, {"value", t}});
  };
  id(l_on_open)["sky_lib"] = []() {
    id(l_refresh) = nullptr;
    auto d = id(l_split)(id(ts_sky_lib).state, '~');
    if (!d.empty() && d[0] != "unknown" && d[0] != "unavailable") id(l_lib_q) = d[0];
    id(l_lib_refresh)();
  };
}
id(l_upd_sky).execute();
id(l_build_ui)();
{
  const lv_image_dsc_t *a = (const lv_image_dsc_t *) lv_image_get_src(id(lv_apps));
  if (a != nullptr && a->data != nullptr && a->header.w > 0) id(l_apps_done)();
  const lv_image_dsc_t *m = (const lv_image_dsc_t *) lv_image_get_src(id(lv_sum));
  if (m != nullptr && m->data != nullptr && m->header.w > 0) id(l_sum_done)();
}
}
});
every(100, []() {
{
if (id(x_tick)) id(x_tick)();
}
});
every(1000, []() {
{
if (!id(l_sky_built) || id(x_ready)) return;
id(l_pal).push_back({"sx2", {0x5A544E, 0xD6CBBD}});   
const_cast<lv_font_t *>(id(m20)->get_lv_font())->fallback = id(xs20)->get_lv_font();
const_cast<lv_font_t *>(id(m36)->get_lv_font())->fallback = id(xs36)->get_lv_font();
id(x_ready) = true;
static struct Sky {
  typedef std::string S;
  typedef lv_obj_t O;
  struct Pix { S url; std::vector<uint8_t> px; lv_image_dsc_t d{}; };
  struct It { int no; S name; };
  struct Ctl { S t, label, ent, val, ex; bool vis; std::vector<S> cv, ce; };
  struct Live {
    int w = 0, h = 0; S lay;
    std::vector<uint8_t> buf; lv_image_dsc_t d{};
    std::vector<uint32_t> pos; std::vector<uint16_t> ix; std::vector<uint8_t> al;
    O *img = nullptr; int no = 0, last = -1;
  };
  struct Film { int w = 0, h = 0, n = 0, ms = 100, k = 1, last = -1; std::vector<uint8_t> buf; lv_image_dsc_t d{}; O *img = nullptr; };
  struct Pic { S kind; float v; };
  struct Hold { S val; uint32_t ms; };
  struct Grid {
    O *box = nullptr, *sel_o = nullptr, *press = nullptr, *load = nullptr;
    S ent, kind; int ring_h = 0, page = -1, pages = 1, rq = 0, sel = -1, parts = 0, rows = 1, cols = 1, cw = 1, ch = 1, wait = -1;
    std::vector<S> names; std::vector<O *> im, rg, ce; S url; bool ready = false; uint32_t ms = 0;
  };
  std::map<S, Pix> pix;
  std::vector<std::pair<S, S>> jobs;           
  S job_key, job_url; bool job = false; uint32_t job_ms = 0;
  struct Bad { S url; uint32_t ms = 0; int n = 0; };
  std::map<S, Bad> failed;                     
  std::map<S, uint32_t> asked;                 
  uint32_t need_ms = 0, tiles_ms = 0;
  int cw = 0, ch = 0; S panels;                
  std::map<S, S> tiles; std::map<S, std::vector<It>> items; std::map<int, S> ver, names;
  O *scr = nullptr, *pg[3] = {nullptr, nullptr, nullptr}, *hdr = nullptr, *sub = nullptr, *left[3] = {nullptr, nullptr, nullptr};
  O *seg[3] = {nullptr, nullptr, nullptr}, *power = nullptr, *toast_o = nullptr, *cont = nullptr, *tabs_o = nullptr, *note_o = nullptr, *under_o = nullptr;
  O *chips[7] = {}, *gal = nullptr, *appg = nullptr, *drop = nullptr, *title_o = nullptr, *undo_t = nullptr;
  int page = 0;                                
  int from = 0;                                
  S grp; std::vector<std::pair<O *, int>> tl; std::vector<std::pair<O *, S>> at;
  int sel = 0, pend = 0; bool fail = false; uint32_t pend_ms = 0;
  S asel, apend; uint32_t apend_ms = 0; bool afail = false;
  S sig_left, sig_apps, sig_tiles, sig_adj, sig_cog, sig_src;
  Live big, wide, mini; Film film;
  O *bri_s = nullptr, *bri_t = nullptr, *pic_o = nullptr, *act_o = nullptr, *ring_o = nullptr; int tpl = 0; uint32_t av_ms = 0; S sig_act;
  std::vector<O *> anims;
  bool fx = true; S app, tab; std::vector<Ctl> ctl; std::map<S, Hold> hold;
  std::map<S, std::function<void(const Ctl &)>> upd;
  uint32_t dirty = 0, busy = 0, toast_ms = 0, undo_ms = 0, ev_ui = 0, ev_grid = 0, ev_all = 0, adj_ms = 0;
  Grid g; S pal;
  int save = 0; uint32_t save_ms = 0; S save_was; std::vector<uint8_t> bigpx; lv_image_dsc_t bigd{}; S bigsig;
  bool vis = false, was_here = false;
  const lv_font_t *R14, *R16, *R20, *R24, *M20, *M28, *M36, *M48;
  static bool ok(const S &s) { return !s.empty() && s != "unknown" && s != "unavailable" && s != "None"; }
  O *box(O *p, int x, int y, int w, int h, int r, const char *bg, const char *bd = "") { return id(l_box)(p, x, y, w, h, r, bg, bd); }
  O *lbl(O *p, int x, int y, int w, const lv_font_t *f, const char *c, const S &t, int al = 0) {
    O *l = id(l_lbl)(p, x, y, w, f, c, t.c_str(), al);
    if (w > 0) lv_obj_set_height(l, lv_font_get_line_height(f));
    return l;
  }
  O *run_lbl(O *p, int x, int y, int w, const lv_font_t *f, const char *c, const S &t, int al = 0) {
    O *l = lbl(p, x, y, w, f, c, t, al);
    lv_label_set_long_mode(l, LV_LABEL_LONG_SCROLL_CIRCULAR);
    return l;
  }
  O *btn(O *p, int x, int y, int w, int h, const S &t, const char *ic, const char *bg, const char *fg, std::function<void()> f,
         const char *bd = "", const lv_font_t *tf = nullptr, const lv_font_t *mf = nullptr, int r = 16) {
    O *b = box(p, x, y, w, h, r, bg, bd);
    lv_obj_set_flex_flow(b, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(b, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(b, 10, LV_PART_MAIN);
    if (ic[0]) lbl(b, 0, 0, 0, mf ? mf : M28, fg, ic);
    if (!t.empty()) lbl(b, 0, 0, 0, tf ? tf : R16, fg, t);
    if (f) id(l_tap)(b, f);
    return b;
  }
  O *chip(O *p, int x, int y, int w, int h, const S &t, const char *ic, bool a, std::function<void()> f, int r = 16) {
    O *b = btn(p, x, y, w, h, t, ic, a ? "vio2" : "btn", a ? "vio" : "tx", f, a ? "vio" : "btn", R16, M20, r);
    return b;
  }
  void longp(O *o, std::function<void()> f) {
    id(l_ev)(o, LV_EVENT_LONG_PRESSED, [f](lv_event_t *) {
      if (lv_indev_active() != nullptr) lv_indev_wait_release(lv_indev_active());
      f();
    });
  }
  void mark(O *b, bool a) {
    id(l_set)(b, 0, a ? "vio2" : "btn"); id(l_set)(b, 2, a ? "vio" : "btn");
    for (uint32_t i = 0; i < lv_obj_get_child_count(b); i++) id(l_set)(lv_obj_get_child(b, i), 1, a ? "vio" : "tx");
  }
  void sky(const char *what, const S &v = "") { id(l_do)("script.demo_display_sky", {{"what", what}, {"value", v}}); }
  void fxs(const char *what, const S &v = "") { id(l_do)("script.demo_display_sky_fx", {{"what", what}, {"value", v}}); }
  std::vector<S> cut(const S &s, char c) { return id(l_split)(s, c); }
  std::vector<S> main_() { auto m = cut(id(ts_sky_main).state, '|'); while (m.size() < 3) m.push_back(""); return m; }
  bool on() { return main_()[0] == "on"; }
  std::vector<S> now() { auto m = cut(id(ts_x_now).state, '|'); while (m.size() < 9) m.push_back(""); return m; }
  int run() { return on() ? atoi(now()[0].c_str()) : 0; }
  S run_app() { S r = id(ts_sky_run).state; return (!on() || !ok(r) || r == "Effects") ? S() : r; }
  static S pretty(S n) {
    size_t p;
    while ((p = n.find(" (")) != S::npos) n.replace(p, 2, ", ");
    while ((p = n.find(')')) != S::npos) n.erase(p, 1);
    return n;
  }
  static S nice(S v) {
    if (v == "Custom") return "Own colors";
    size_t p = 0;
    while (p < v.size() && isdigit((unsigned char) v[p])) p++;
    if (p > 0 && p < v.size() && (v[p] == ' ' || v[p] == '.')) { v = v.substr(p + 1); while (!v.empty() && v[0] == ' ') v.erase(0, 1); }
    p = v.find(" (");
    if (p != S::npos && p > 0) v = v.substr(0, p);
    if (v == "none" || v == "None" || !ok(v)) return "None";
    return v;
  }
  static S opt_name(const S &o) {
    static const char *N[][2] = {{"pillar", "Pillars"}, {"taper", "Tapers"}, {"tealight", "Tealights"}, {"flame", "Flames"},
      {"panels", "One per panel"}, {"canvas", "Whole canvas"}, {"diagonal_up", "Diagonal up"}, {"diagonal_down", "Diagonal down"},
      {"bounce", "Back and forth"}, {"letters", "Letters in turn"}, {"gradient", "Gradient"}, {"cycle", "Changing"}};
    for (auto &n : N) if (o == n[0]) return n[1];
    S s = o;
    if (!s.empty()) s[0] = toupper((unsigned char) s[0]);
    for (auto &c : s) if (c == '_') c = ' ';
    return s;
  }
  static bool has(const S &s, const char *t) {
    S a = s; for (auto &c : a) c = tolower((unsigned char) c);
    return a.find(t) != S::npos;
  }
  uint32_t pause_(const S &key, int n) {
    if (!vis || (key[0] == 't' && key != "t" + grp)) return 30000;
    return n <= 1 ? 2000 : n == 2 ? 5000 : n == 3 ? 15000 : 30000;
  }
  bool has_pic(const S &key) { auto it = pix.find(key); return it != pix.end() && !it->second.px.empty(); }
  void need() {
    if (age(need_ms) < 500) return;
    need_ms = millis() | 1;
    if (page == 0) {
      if (sel || run()) strip(sel ? sel : run());
      auto t = tiles.find(grp);
      if (t != tiles.end() && !t->second.empty()) fetch("t" + grp, t->second, true);
    }
    if (g.box && g.ready) for (int i = 0; i < (int) g.im.size(); i++) if (lv_image_get_src(g.im[i]) == nullptr) {
      S w = part_url(i);
      if (!w.empty() && fetch("g" + to_string(i), w)) grid_pic(i);
    }
    if (page == 0 && !has_pic("t" + grp) && age(tiles_ms) > 300)
      for (auto &t : tl) { O *c = lv_obj_get_child(t.first, 0); if (lv_obj_get_child_count(c) < 2) pic(c, 79, 39, 28, 28, "spin", 0, ""); }
    if (g.box && g.ready && age(g.ms) > 300)
      for (O *o : g.rg) if (o) for (uint32_t i = 0; i < lv_obj_get_child_count(o); i++) {
        O *c = lv_obj_get_child(o, i);
        if (lv_obj_get_child_count(c) == 0) pic(c, (g.cw - 28) / 2, (g.ring_h - 28) / 2, 28, 28, "spin", 0, "");
      }
  }
  S part_url(int i) { S w = g.url; size_t a = w.find('@'); if (a == S::npos) return {}; w.replace(a, 1, to_string(i)); return w; }
  bool fetch(const S &key, const S &url, bool front = false) {
    if (url.rfind("/local/", 0) != 0) return false;
    auto it = pix.find(key);
    if (it != pix.end() && it->second.url == url && !it->second.px.empty()) return true;
    if (job && job_key == key && job_url == url) return false;
    auto f = failed.find(key);
    if (f != failed.end() && f->second.url == url && millis() - f->second.ms < pause_(key, f->second.n)) return false;
    asked.emplace(key, millis());
    for (size_t i = 0; i < jobs.size(); i++) if (jobs[i].first == key) { jobs.erase(jobs.begin() + i); break; }
    auto at_ = jobs.begin();
    if (key[0] == 's') while (at_ != jobs.end() && at_->first[0] == 't') ++at_;
    if (front) jobs.insert(at_, {key, url}); else jobs.push_back({key, url});
    return false;
  }
  void pump() {
    if (!id(xl_ready) || job || jobs.empty() || id(l_img_busy) != 0) return;
    job_key = jobs[0].first; job_url = jobs[0].second;
    jobs.erase(jobs.begin());
    job = true; job_ms = millis();
    id(l_img_busy) |= 32;
    id(x_url) = job_url;
    id(xl_tag) = job_key; id(xl_tag_ms) = asked.count(job_key) ? asked[job_key] : job_ms;
    asked.erase(job_key);
    id(x_load).execute();
  }
  void loaded(bool good, const lv_image_dsc_t *d) {
    if (!job) return;
    job = false;
    id(l_img_busy) &= ~32;
    if (!good || d == nullptr || d->data == nullptr || d->header.w < 2 || d->header.h < 2) {
      auto &b = failed[job_key];
      b.n = b.url == job_url ? b.n + 1 : 1; b.url = job_url; b.ms = millis();
      return;
    }
    failed.erase(job_key);
    Pix &p = pix[job_key];
    int w = d->header.w, h = d->header.h, st = d->header.stride ? d->header.stride : w * 2;
    std::vector<uint8_t> n(w * h * 2);
    for (int y = 0; y < h; y++) memcpy(&n[y * w * 2], (const uint8_t *) d->data + y * st, w * 2);
    p.px.swap(n);
    p.url = job_url;
    raw(p.d, p.px, w, h);
    S k = job_key;
    if (k[0] == 't') { if (k == "t" + grp) for (auto &t : tl) lv_obj_invalidate(t.first); place(); show_tiles(); sig_left = ""; }
    else if (k[0] == 's') { big.last = wide.last = mini.last = -1; if (page == 0) sig_left = ""; if (page == 3 && fx) sig_adj_pic(); ev_all = millis() | 1; }
    else if (k[0] == 'g') grid_pic(atoi(k.c_str() + 1));
    else if (k == "av") { sig_left = ""; film.last = -1; sig_adj_pic(); ev_all = millis() | 1; }
  }
  static void raw(lv_image_dsc_t &d, std::vector<uint8_t> &px, int w, int h) {
    d = lv_image_dsc_t{};
    d.header.magic = LV_IMAGE_HEADER_MAGIC;
    d.header.cf = LV_COLOR_FORMAT_RGB565;
    d.header.w = w; d.header.h = h; d.header.stride = w * 2;
    d.data_size = w * h * 2;
    d.data = px.data();
  }
  O *image(O *p, int x, int y, const void *src) {
    O *i = lv_image_create(p);
    lv_obj_remove_flag(i, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_pos(i, x, y);
    if (src) lv_image_set_src(i, src);
    return i;
  }
  static uint16_t rgb(int r, int g, int b) { return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3); }
  void lay_out(Live &l, int w, int h) {
    if (l.w == w && l.h == h && l.lay == panels) return;
    l.w = w; l.h = h; l.lay = panels; l.last = -1;
    std::vector<uint8_t> n(w * h * 2);
    uint16_t bgc = rgb(40, 35, 31);
    for (int i = 0; i < w * h; i++) memcpy(&n[i * 2], &bgc, 2);
    l.buf.swap(n);
    raw(l.d, l.buf, w, h);
    l.pos.clear(); l.ix.clear(); l.al.clear();
    auto P = cut(panels, ';');
    if (P.size() < 2) return;
    auto c = cut(P[0], ',');
    if (c.size() < 2) return;
    cw = atoi(c[0].c_str()); ch = atoi(c[1].c_str());
    std::vector<std::array<float, 12>> T;
    float mx = 1, my = 1;
    for (size_t i = 1; i < P.size(); i++) {
      auto f = cut(P[i], ',');
      if (f.size() < 12) continue;
      std::array<float, 12> a;
      for (int k = 0; k < 12; k++) a[k] = atof(f[k].c_str());
      for (int k = 0; k < 6; k += 2) { mx = std::max(mx, a[k]); my = std::max(my, a[k + 1]); }
      T.push_back(a);
    }
    float s = std::min((w - 2) / mx, (h - 2) / my), ox = (w - mx * s) / 2, oy = (h - my * s) / 2;
    for (auto &a : T) {
      float x0 = a[0] * s + ox, y0 = a[1] * s + oy, x1 = a[2] * s + ox, y1 = a[3] * s + oy, x2 = a[4] * s + ox, y2 = a[5] * s + oy;
      float det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2);
      if (fabsf(det) < 1) continue;
      float h0 = fabsf(det) / hypotf(x1 - x2, y1 - y2), h1 = fabsf(det) / hypotf(x0 - x2, y0 - y2), h2 = fabsf(det) / hypotf(x0 - x1, y0 - y1);
      int l0 = std::max(0, (int) std::min(x0, std::min(x1, x2)) - 1), r0 = std::min(w - 1, (int) std::max(x0, std::max(x1, x2)) + 1);
      int t0 = std::max(0, (int) std::min(y0, std::min(y1, y2)) - 1), b0 = std::min(h - 1, (int) std::max(y0, std::max(y1, y2)) + 1);
      for (int y = t0; y <= b0; y++) for (int x = l0; x <= r0; x++) {
        float px = x + .5f, py = y + .5f;
        float u = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) / det, v = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) / det, q = 1 - u - v;
        float e = std::min(u * h0, std::min(v * h1, q * h2)) + (w > 100 ? -.1f : .4f);
        if (e <= 0) continue;
        int X = (int) floorf(u * a[6] + v * a[8] + q * a[10]), Y = (int) floorf(u * a[7] + v * a[9] + q * a[11]);
        X = std::max(0, std::min(cw - 1, X)); Y = std::max(0, std::min(ch - 1, Y));
        l.pos.push_back(y * w + x); l.ix.push_back(Y * cw + X); l.al.push_back(e >= 1 ? 255 : (int) (e * 255));
      }
    }
  }
  void show_live(Live &l, O *p, int x, int y, int w, int h, int no) {
    lay_out(l, w, h);
    l.img = image(p, x, y, &l.d);
    lv_obj_set_style_radius(l.img, 10, LV_PART_MAIN);
    l.no = no; l.last = -1;
    lv_obj_add_event_cb(l.img, [](lv_event_t *e) {
      Live *q = (Live *) lv_event_get_user_data(e);
      if (q->img == lv_event_get_target(e)) q->img = nullptr;
    }, LV_EVENT_DELETE, &l);
    play(l);
  }
  Pix *strip(int no) {
    if (no <= 0) return nullptr;
    char k[12]; snprintf(k, sizeof(k), "s%02d", no);
    auto v = ver.find(no);
    if (v != ver.end()) { char u[80]; snprintf(u, sizeof(u), "/local/demo/fx_%02d.jpg?v=%s", no, v->second.c_str()); fetch(k, u, true); }
    auto it = pix.find(k);
    return it == pix.end() || it->second.px.empty() ? nullptr : &it->second;
  }
  void play(Live &l) {
    if (l.img == nullptr || l.no == 0 || cw <= 0) return;
    Pix *p = nullptr;
    if (l.no == -2) { auto it = pix.find("av"); if (it != pix.end() && !it->second.px.empty()) p = &it->second; }
    else if (l.no > 0) p = strip(l.no);
    if (p == nullptr && l.no != -2) { wave(l); return; }
    if (p == nullptr || (int) p->d.header.w != cw) return;
    int n = p->d.header.h / ch;
    if (n < 1) return;
    int f = (millis() / 100) % n;
    if (f == l.last) return;
    l.last = f;
    const uint16_t *s = (const uint16_t *) p->px.data() + f * cw * ch;
    uint16_t *o = (uint16_t *) l.buf.data();
    size_t m = l.pos.size();
    for (size_t i = 0; i < m; i++) {
      uint16_t c = s[l.ix[i]];
      int a = l.al[i];
      if (a < 255) {
        int r = (c >> 11) * a + 5 * (255 - a), g_ = ((c >> 5) & 63) * a + 8 * (255 - a), b = (c & 31) * a + 3 * (255 - a);
        c = ((r / 255) << 11) | ((g_ / 255) << 5) | (b / 255);
      }
      o[l.pos[i]] = c;
    }
    lv_obj_invalidate(l.img);
  }
  void wave(Live &l) {
    if (id(sk_prep) == 0) return;
    l.last = -1;
    const float t = (millis() % 1800) / 1800.0f * (cw + ch + 26) - 13;
    uint16_t *o = (uint16_t *) l.buf.data();
    for (size_t i = 0; i < l.pos.size(); i++) {
      const int X = l.ix[i] % cw, Y = l.ix[i] / cw, a = l.al[i];
      const float q = std::max(0.0f, 1 - fabsf(X + Y - t) / 12.0f), f = q * q * (3 - 2 * q);
      const int R = 74 + (int) (106 * f), G = 67 + (int) (78 * f), B = 62 + (int) (193 * f);
      o[l.pos[i]] = rgb((R * a + 40 * (255 - a)) / 255, (G * a + 35 * (255 - a)) / 255, (B * a + 31 * (255 - a)) / 255);
    }
    lv_obj_invalidate(l.img);
  }
  O *prep(O *b, int w, int h, const char *t) {
    O *q = box(b, (w - 212) / 2, h - 44, 212, 34, 17, "");
    lv_obj_set_style_bg_opa(q, LV_OPA_80, LV_PART_MAIN); id(l_col)(q, 0, 0x14110F);
    if (id(sk_prep) == 0) { pic(q, 12, 7, 20, 20, "spin", 0, ""); }
    O *x = lbl(q, id(sk_prep) == 0 ? 42 : 6, 9, id(sk_prep) == 0 ? 164 : 200, R14, "tx", t, id(sk_prep) == 0 ? 0 : 1);
    id(l_col)(x, 1, 0xFFFFFF);
    return q;
  }
  void show_film(O *p, int x, int y, int w, int h, int n, int ms, int k) {
    if (film.w != w || film.h != h || film.k != k || film.buf.empty()) { std::vector<uint8_t> v(w * k * h * k * 2); film.buf.swap(v); }
    film.w = w; film.h = h; film.n = n; film.ms = std::max(40, ms); film.k = k; film.last = -1;
    raw(film.d, film.buf, w * k, h * k);
    film.img = image(p, x, y, &film.d);
    lv_obj_set_style_radius(film.img, 10, LV_PART_MAIN);
    lv_obj_add_event_cb(film.img, [](lv_event_t *e) { Film *q = (Film *) lv_event_get_user_data(e); if (q->img == lv_event_get_target(e)) q->img = nullptr; }, LV_EVENT_DELETE, &film);
    play_film();
  }
  void play_film() {
    if (film.img == nullptr) return;
    auto it = pix.find("av");
    if (it == pix.end() || (int) it->second.d.header.w != film.w || (int) it->second.d.header.h < film.h * film.n) return;
    const int f = (millis() / film.ms) % std::max(1, film.n), W = film.w * film.k;
    if (f == film.last) return;
    film.last = f;
    const uint16_t *s = (const uint16_t *) it->second.px.data() + f * film.w * film.h;
    uint16_t *o = (uint16_t *) film.buf.data();
    for (int y = 0; y < film.h; y++, s += film.w) {
      uint16_t *a = o + y * film.k * W;
      for (int x = 0; x < film.w; x++) for (int q = 0; q < film.k; q++) a[x * film.k + q] = s[x];
      for (int q = 1; q < film.k; q++) memcpy(a + q * W, a, W * 2);
    }
    lv_obj_invalidate(film.img);
  }
  std::vector<S> av() { auto d = cut(id(ts_x_av_d).state, '~'); while (d.size() < 3) d.push_back(""); return d; }
  void show_av(O *b, int w, int h, Live &l) {
    S k = av()[2];
    if (k == "p") { show_live(l, b, 0, 0, w, h, -2); return; }
    if (k.rfind("f:", 0) == 0) {
      auto f = cut(k, ':');
      if (f.size() >= 5) {
        int W = std::max(1, atoi(f[1].c_str())), H = std::max(1, atoi(f[2].c_str())), z = std::max(1, std::min(w / W, h / H));
        show_film(b, (w - W * z) / 2, (h - H * z) / 2, W, H, atoi(f[3].c_str()), atoi(f[4].c_str()), z);
        return;
      }
    }
    auto &p = pix["av"];
    image(b, (w - (int) p.d.header.w) / 2, (h - (int) p.d.header.h) / 2, &p.d);
  }
  O *pic(O *p, int x, int y, int w, int h, const S &kind, float v, const char *bg = "bg") {
    O *o = box(p, x, y, w, h, 12, bg);
    Pic *d = new Pic{kind, v};
    lv_obj_set_user_data(o, d);
    lv_obj_add_event_cb(o, [](lv_event_t *e) { paint(e); }, LV_EVENT_DRAW_MAIN_END, nullptr);
    lv_obj_add_event_cb(o, [](lv_event_t *e) {
      Sky *k = (Sky *) lv_event_get_user_data(e);
      O *t = (O *) lv_event_get_target(e);
      k->anims.erase(std::remove(k->anims.begin(), k->anims.end(), t), k->anims.end());
      delete (Pic *) lv_obj_get_user_data(t);
    }, LV_EVENT_DELETE, this);
    if (kind != "none") anims.push_back(o);
    return o;
  }
  static void pval(O *o, float v) { if (o) { ((Pic *) lv_obj_get_user_data(o))->v = v; lv_obj_invalidate(o); } }
  struct Pen {
    lv_layer_t *l; float ox, oy;
    void rect(float x, float y, float w, float h, float r, lv_color_t c, int op = 255) {
      if (w < 1 || h < 1) return;
      lv_draw_rect_dsc_t d; lv_draw_rect_dsc_init(&d);
      d.bg_color = c; d.bg_opa = op; d.radius = (int) r;
      lv_area_t a = {(int32_t) lroundf(ox + x), (int32_t) lroundf(oy + y), (int32_t) lroundf(ox + x + w) - 1, (int32_t) lroundf(oy + y + h) - 1};
      lv_draw_rect(l, &d, &a);
    }
    void dot(float x, float y, float r, lv_color_t c, int op = 255) { rect(x - r, y - r, 2 * r, 2 * r, 100, c, op); }
    void line(float x0, float y0, float x1, float y1, float w, lv_color_t c, int op = 255) {
      lv_draw_line_dsc_t d; lv_draw_line_dsc_init(&d);
      d.color = c; d.width = (int) w; d.opa = op; d.round_start = d.round_end = 1;
      d.p1.x = ox + x0; d.p1.y = oy + y0; d.p2.x = ox + x1; d.p2.y = oy + y1;
      lv_draw_line(l, &d);
    }
    void tri(float x0, float y0, float x1, float y1, float x2, float y2, lv_color_t c) {
      lv_draw_triangle_dsc_t d; lv_draw_triangle_dsc_init(&d);
      d.color = c; d.opa = 255;
      d.p[0].x = ox + x0; d.p[0].y = oy + y0; d.p[1].x = ox + x1; d.p[1].y = oy + y1; d.p[2].x = ox + x2; d.p[2].y = oy + y2;
      lv_draw_triangle(l, &d);
    }
    void flame(float cx, float by, float h, float lean) {
      for (int k = 0; k < 2; k++) {
        float H = k ? h * .55f : h, r = H * .3f;
        lv_color_t c = lv_color_hex(k ? 0xFFE282 : 0xFF9628);
        float d = lean * H;
        tri(cx - r * .96f + d * .25f, by - r * 1.25f, cx + r * .96f + d * .25f, by - r * 1.25f, cx + d, by - H, c);
        dot(cx + d * .2f, by - r, r, c);
      }
    }
  };
  static void paint(lv_event_t *e) {
    O *o = (O *) lv_event_get_target(e);
    Pic *p = (Pic *) lv_obj_get_user_data(o);
    lv_area_t a; lv_obj_get_coords(o, &a);
    Pen q{lv_event_get_layer(e), (float) a.x1, (float) a.y1};
    float w = lv_area_get_width(&a), h = lv_area_get_height(&a), v = p->v, t = millis() / 1000.0f;
    const S &k = p->kind;
    lv_color_t V = id(l_c)("vio"), T3 = id(l_c)("t3"), TX = id(l_c)("tx");
    const float PI2 = 6.2832f;
    if (k == "spin") {
      lv_draw_arc_dsc_t d; lv_draw_arc_dsc_init(&d);
      d.color = V; d.width = 4; d.rounded = 1; d.center.x = a.x1 + (int) w / 2; d.center.y = a.y1 + (int) h / 2; d.radius = (int) w / 2 - 1;
      int s = (int) (t * 360) % 360; d.start_angle = s; d.end_angle = s + 260;
      lv_draw_arc(q.l, &d);
    } else if (k == "speed") {
      float x = fmodf(t * (12 + v * 95), w + 8);
      q.line(10, h / 2 + 16, w - 10, h / 2 + 16, 2, T3);
      for (int j = 5; j >= 0; j--) { float X = x - j * (2 + v * 6); if (X > 4 && X < w - 4) q.dot(X, h / 2, 7 - j * .9f, V, 255 - j * 42); }
    } else if (k == "flicker" || k == "height") {
      float f = k == "height" ? .15f : v;
      q.flame(w / 2, h - 8, (k == "height" ? 14 + 42 * v : 42) * (1 + .3f * f * (.5f * sinf(t * 19) + .5f * sinf(t * 31))), .25f * f * sinf(t * 23));
    } else if (k == "wind") {
      for (int j = 0; j < 3; j++) { float x = fmodf(t * (15 + v * 75) + j * 31, w + 20) - 20, y = 14 + j * 13; q.line(std::max(2.0f, x), y, std::min(w - 2, std::max(2.0f, x + 14 * (.4f + v))), y, 2, T3); }
      q.flame(w / 2 - 12, h - 8, 40, v * (.7f + .25f * sinf(t * 9)));
    } else if (k == "count") {
      int n = std::max(1, std::min(12, (int) lroundf(v)));
      if (v < 1) n = 5;
      for (int j = 0; j < n; j++) { float x = w * (j + .5f) / n; q.rect(x - 3, h - 20, 6, 12, 2, lv_color_hex(0xF5E1BE)); q.flame(x, h - 21, std::min(30.0f, 60.0f / n + 9), 0); }
    } else if (k.rfind("c:", 0) == 0) {          
      S s = k.substr(2);
      float f = .06f * sinf(t * 11);
      auto can = [&](float x, const S &z) {
        if (z == "pillar") { q.rect(x - 9, h - 32, 18, 26, 3, lv_color_hex(0xF5E1BE)); q.flame(x, h - 33, 24, f); }
        else if (z == "taper") { q.rect(x - 3, h - 40, 6, 34, 2, lv_color_hex(0xF5E1BE)); q.flame(x, h - 41, 22, f); }
        else if (z == "tealight") { q.rect(x - 11, h - 15, 22, 9, 3, lv_color_hex(0xD8D8DE)); q.flame(x, h - 16, 22, f); }
        else q.flame(x, h - 8, 40, f);
      };
      if (s == "mixed") { can(w * .22f, "taper"); can(w * .5f, "pillar"); can(w * .8f, "tealight"); } else can(w / 2, s);
    } else if (k == "size") {
      float R = std::min(w, h) / 2 - 6, r = 5 + (R - 5) * v;
      q.dot(w / 2, h / 2, R, T3, 90); q.dot(w / 2, h / 2, r, V);
    } else if (k == "density" || k == "sparks") {
      uint32_t s = 7; int n = 4 + (int) (v * 32);
      for (int j = 0; j < n; j++) {
        s = s * 1103515245 + 12345; float x = 6 + (s >> 16) % 1000 / 1000.0f * (w - 12); s = s * 1103515245 + 12345; float y = 6 + (s >> 16) % 1000 / 1000.0f * (h - 12);
        if (k == "sparks") { y = h - 6 - fmodf(y + t * 26 + j * 7, h - 12); q.dot(x, y, 2, lv_color_hex(0xFFB03A)); } else q.dot(x, y, 3, V);
      }
    } else if (k == "angle") {
      float r = v * PI2 / 360, X = cosf(r) * 24, Y = sinf(r) * 24, cx = w / 2, cy = h / 2;
      for (int j = -3; j <= 3; j++) {
        float u = j * 13 + fmodf(t * 10, 13), px = cx + cosf(r) * u, py = cy + sinf(r) * u, len = 26;
        q.line(px - sinf(r) * len, py + cosf(r) * len, px + sinf(r) * len, py - cosf(r) * len, 5, V, 60 + 20 * (j + 3));
      }
      q.line(cx - X, cy - Y, cx + X, cy + Y, 4, TX);
      for (int s = -1; s <= 1; s += 2) { float b = r + 3.1416f + s * .6f; q.line(cx + X, cy + Y, cx + X + 13 * cosf(b), cy + Y + 13 * sinf(b), 4, TX); }
    } else if (k == "hray" || k == "vray" || k == "glow") {
      float o_ = sinf(t * 2) * .5f + .5f; lv_color_t c = lv_color_hex(0xEB464B);
      float T = k == "glow" ? 6 : 2 + v * 16;
      if (k == "vray") q.rect(12 + o_ * (w - 24) - T / 2, 0, T, h, 0, c);
      else {
        float y = k == "glow" ? h / 2 : 12 + o_ * (h - 24);
        if (k == "glow") for (int j = 4; j > 0; j--) q.rect(0, y - 3 - j * v * 7, w, 6 + 2 * j * v * 7, 0, c, 45);
        q.rect(0, y - T / 2, w, T, 0, c);
      }
    } else if (k == "wave") {
      for (int j = 0; j < 3; j++) for (int x = 6; x < w - 8; x += 6) {
        float u0 = x / w * 12.5f - t * (6 - 5 * v), u1 = (x + 6) / w * 12.5f - t * (6 - 5 * v), y = h / 2 - 16 + j * 16;
        q.line(x, y + 5 * sinf(u0), x + 6, y + 5 * sinf(u1), 3, V, 255 - j * 60);
      }
    } else if (k == "beat") {
      float f = fmodf(t * (30 + v * 170) / 60, 1); q.dot(w / 2, h / 2, 10 + 18 * f, V, (int) (120 * (1 - f))); q.dot(w / 2, h / 2, 10 + 5 * (1 - f), V);
    } else if (k == "fade") {
      float f = .5f + .5f * sinf(t * (4.5f - 4 * v)); q.dot(w / 2 - 12, h / 2, 18, V, (int) (255 * f)); q.dot(w / 2 + 12, h / 2, 18, lv_color_hex(0x22D3EE), (int) (255 * (1 - f)));
    } else if (k == "bars" || k == "level") {
      int n = k == "level" ? 5 : std::max(2, std::min(12, (int) v)); float b = (w - 16) / n;
      for (int j = 0; j < n; j++) { float H = (h - 16) * (k == "level" ? (j < v * n ? 1.0f : .12f) * (.4f + .12f * j) : .35f + .6f * fabsf(sinf(t * 2 + j * 1.3f))); q.rect(8 + j * b + 1, h - 8 - H, b - 3, H, 2, k == "level" && j >= v * n ? T3 : V); }
    } else if (k == "bright") {
      q.dot(w / 2, h / 2, 9 + 5 * v, lv_color_hex(0xFFC94A), 90 + (int) (165 * v));
      for (int j = 0; j < 8; j++) { float r = j * PI2 / 8, i0 = 18 + 3 * v, i1 = i0 + 4 + 6 * v; q.line(w / 2 + cosf(r) * i0, h / 2 + sinf(r) * i0, w / 2 + cosf(r) * i1, h / 2 + sinf(r) * i1, 3, lv_color_hex(0xFFC94A), 90 + (int) (165 * v)); }
    } else if (k == "amount") {                
      float W = w - 24; q.rect(12, h / 2 - 5, W, 10, 5, T3, 120); q.rect(12, h / 2 - 5, std::max(10.0f, W * v), 10, 5, V);
    }
  }
  static S pic_kind(const S &l, bool candles) {
    static const char *K[][2] = {{"flame height", "height"}, {"wind", "wind"}, {"sparks", "sparks"}, {"candle count", "count"}, {"wave duration", "wave"},
      {"transition", "fade"}, {"beat", "beat"}, {"bars", "bars"}, {"level", "level"}, {"density", "density"}, {"angle", "angle"}, {"horis", "hray"}, {"horiz", "hray"},
      {"vertical ray", "vray"}, {"glow", "glow"}, {"speed", "speed"}, {"cycling", "fade"}, {"size", "size"}, {"radius", "size"}, {"scale", "size"}, {"width", "size"}, {"bright", "bright"}, {"count", "density"}, {"amount", "density"}};
    if (candles && has(l, "intensity")) return "flicker";
    for (auto &k : K) if (has(l, k[0])) return k[1];
    return has(l, "intensity") ? "bright" : "amount";
  }
  void head() {
    hdr = box(scr, 0, 0, 1024, 80, 0, "");
    btn(hdr, 16, 12, 72, 56, "", "\U000F0141", "btn", "tx", []() { id(l_go)(0); }, "", nullptr, M36);
    O *s = box(hdr, 104, 12, 440, 56, 18, "card");
    static const char *N[3] = {"Effects", "Apps", "Pictures"}, *I[3] = {"\U000F0068", "\U000F003B", "\U000F02E9"};
    for (int i = 0; i < 3; i++) {
      seg[i] = btn(s, 4 + i * 144, 4, 144, 48, N[i], I[i], "card", "sx2", [this, i]() { go(i); }, "card", R16, M20, 14);
    }
    btn(hdr, 716, 12, 64, 56, "", "\U000F0493", "btn", "sx2", [this]() { from = page; go(4); });
    power = btn(hdr, 796, 12, 64, 56, "", "\U000F0425", "yel", "black", [this]() { sky("power", on() ? "0" : "1"); }, "", nullptr, nullptr, 28);
  }
  void upd_head() {
    for (int i = 0; i < 3; i++) {
      bool a = i == page;
      id(l_set)(seg[i], 0, a ? "vio2" : "card"); id(l_set)(seg[i], 2, a ? "vio" : "card");
      for (int k = 0; k < 2; k++) id(l_set)(lv_obj_get_child(seg[i], k), 1, a ? "vio" : "sx2");
    }
    id(l_set)(power, 0, on() ? "yel" : "btn");
    id(l_set)(lv_obj_get_child(power, 0), 1, on() ? "black" : "tx");
  }
  void toast(const S &t, bool good = true) {
    if (toast_o) lv_obj_delete(toast_o);
    toast_o = btn(scr, 550, 528, 280, 56, "", good ? "\U000F012C" : "\U000F0026", good ? "acc2" : "red2", good ? "acc" : "red", nullptr, good ? "acc" : "red", nullptr, M20, 28);
    O *tl_ = lbl(toast_o, 0, 0, 0, R16, "tx", t);
    lv_obj_update_layout(toast_o);
    if (lv_obj_get_width(tl_) > 212) { lv_obj_set_size(tl_, 212, lv_font_get_line_height(R16)); lv_label_set_long_mode(tl_, LV_LABEL_LONG_SCROLL_CIRCULAR); }
    toast_ms = millis() | 1;
  }
  uint32_t uses = 0;
  void go(int p) {
    if (p != page) { static const char *P[] = {"effects", "apps", "pictures", "adjust", "settings"}; id(xl_use).publish_state(str_sprintf("%u|page %s", (unsigned) ++uses, p >= 0 && p < 5 ? P[p] : "?")); }
    if (page == 2 && g.box) { lv_obj_delete(g.box); g.box = nullptr; }
    if (sub) { upd.clear(); g.box = nullptr; cont = tabs_o = note_o = under_o = title_o = undo_t = pic_o = act_o = ring_o = nullptr; lv_obj_delete(sub); sub = nullptr; }
    if (drop) { lv_obj_delete(drop); drop = nullptr; }
    page = p;
    id(l_sh)(hdr, p < 3);
    for (int i = 0; i < 3; i++) id(l_sh)(pg[i], i == p);
    sig_left = sig_adj = sig_cog = sig_src = "";
    if (p == 0 && sel == 0 && grp.empty()) pick_group();
    if (p == 1) { if (asel.empty()) { S r = run_app(); S v = id(ts_sky_view).state; view(!r.empty() ? r : (v == "Effects" || v[0] == '#' ? S() : v)); } else if (av()[0] != asel) view(asel); }
    if (p == 2) open_grid(pg[2], 372, 132, 636, 388, "select.demo_sky_effects_picture_library_choice", "library", -1);
    if (p == 3) adjust();
    if (p == 4) cog();
    refresh();
  }
  static const char *const *groups() { static const char *const G[7] = {"Recent", "Calm", "Nature", "Fire", "Party", "Seasons", "Text"}; return G; }
  void parse_fx() {
    ts_x_group(0, id(ts_x_recent).state); ts_x_group(1, id(ts_x_calm).state); ts_x_group(2, id(ts_x_nature).state);
    ts_x_group(3, id(ts_x_fire).state); ts_x_group(4, id(ts_x_party).state); ts_x_group(5, id(ts_x_seasons).state); ts_x_group(6, id(ts_x_text).state);
    auto n = cut(id(ts_x_last).state, '`');
    if (n.size() == 2 && atoi(n[0].c_str()) > 0) ver[atoi(n[0].c_str())] = n[1];
    if (id(ts_x_panels).state != panels) { panels = id(ts_x_panels).state; big.lay = wide.lay = mini.lay = "?"; auto c = cut(cut(panels, ';')[0], ','); if (c.size() == 2) { cw = atoi(c[0].c_str()); ch = atoi(c[1].c_str()); } }
  }
  void ts_x_group(int k, const S &d) {
    size_t p = d.find('~');
    if (p == S::npos) return;
    S n = groups()[k];
    tiles[n] = d.substr(0, p);
    auto &v = items[n];
    v.clear();
    for (auto &x : cut(d.substr(p + 1), '|')) {
      auto f = cut(x, '`');
      if (f.size() < 3) continue;
      int no = atoi(f[0].c_str());
      v.push_back({no, f[1]});
      names[no] = pretty(f[1]);
      if (k > 0 || !ver.count(no)) ver[no] = f[2];
    }
  }
  void pick_group() {
    int r = run();
    S w;
    for (int k = 1; k < 7 && r > 0; k++) for (auto &t : items[groups()[k]]) if (t.no == r) w = groups()[k];
    if (w.empty()) w = items["Recent"].size() > 2 ? "Recent" : "Calm";
    grp = w; sig_tiles = "";
  }
  void build_gallery() {
    left[0] = box(pg[0], 16, 8, 340, 496, 20, "card", "bd");
    for (int k = 0; k < 7; k++) {
      S n = groups()[k];
      chips[k] = chip(pg[0], 372 + k * 92, 8, 84, 52, n, "", false, [this, n]() { grp = n; id(xl_use).publish_state(str_sprintf("%u|group %s", (unsigned) ++uses, n.c_str())); refresh(); }, 26);
    }
    gal = scroll(pg[0], 372, 70, 640, 450);
  }
  O *scroll(O *p, int x, int y, int w, int h) {
    O *o = box(p, x, y, w, h, 0, "");
    lv_obj_add_flag(o, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_flag(o, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_scroll_dir(o, LV_DIR_VER);
    lv_obj_set_scrollbar_mode(o, LV_SCROLLBAR_MODE_ACTIVE);
    return o;
  }
  void show_tiles() {                             
    auto it = pix.find("t" + grp);
    if (it == pix.end() || it->second.px.empty()) return;
    int k = 0;
    for (auto &t : tl) {
      O *c = lv_obj_get_child(t.first, 0), *i = lv_obj_get_child(c, 0);
      if (lv_obj_get_child_count(c) > 1) lv_obj_delete(lv_obj_get_child(c, 1));   
      lv_image_set_src(i, &it->second.d);
      lv_obj_set_pos(i, -(k % 3) * 186, -(k / 3) * 106);
      k++;
    }
  }
  void upd_gallery() {
    if (grp.empty() || items.empty()) { if (!items.empty()) pick_group(); else return; }
    S s = grp;
    for (auto &t : items[grp]) s += "|" + to_string(t.no);
    if (s != sig_tiles) {
      sig_tiles = s;
      for (int k = 0; k < 7; k++) mark(chips[k], grp == groups()[k]);
      lv_obj_clean(gal); tl.clear(); tiles_ms = millis() | 1;
      lv_obj_scroll_to_y(gal, 0, LV_ANIM_OFF);
      int k = 0;
      for (auto &t : items[grp]) {
        O *b = box(gal, (k % 3) * 215, (k / 3) * 147, 206, 138, 16, "card", "bd");
        lv_obj_set_style_border_width(b, 3, LV_PART_MAIN);
        O *c = box(b, 7, 3, 186, 106, 10, "");
        image(c, 0, 0, nullptr);
        run_lbl(b, 7, 111, 186, R14, "tx", pretty(t.name), 1);
        int no = t.no;
        id(l_tap)(b, [this, no]() { sel = no == run() && pend == 0 ? 0 : no; fail = false; strip(no); refresh(); });
        longp(b, [this, no]() { sel = no == run() ? 0 : no; fail = false; strip(no); open_adjust(true, "", no); });
        lv_obj_set_style_bg_opa(b, LV_OPA_COVER, LV_PART_MAIN | LV_STATE_PRESSED);
        tl.push_back({b, no}); k++;
      }
      if (k % 3 || k > 6) box(gal, 0, ((k + 2) / 3) * 147, 10, 1, 0, "");
      if (k == 0) lbl(gal, 8, 20, 600, R16, "sx2", "Effects you play appear here.");
      show_tiles();
      lv_obj_invalidate(gal);
    }
    if (!tiles[grp].empty()) fetch("t" + grp, tiles[grp], true);
    int r = run();
    for (auto &t : tl) {
      bool R = t.second == r, A = t.second == (pend ? pend : sel);
      id(l_set)(t.first, 2, R ? "yel" : (A ? "vio" : "bd"));
      id(l_set)(lv_obj_get_child(t.first, 1), 1, R ? "yel" : (A ? "vio" : "tx"));
    }
  }
  void still(O *p, int x, int y, int no) {
    for (int k = 0; k < 7; k++) {
      auto it = pix.find(S("t") + groups()[k]);
      if (it == pix.end()) continue;
      auto &v = items[groups()[k]];
      for (size_t i = 0; i < v.size(); i++) if (v[i].no == no) {
        O *c = box(p, x, y, 186, 106, 0, "");
        image(c, -(int) (i % 3) * 186, -(int) (i / 3) * 106, &it->second.d);
        return;
      }
    }
  }
  void live_or_still(Live &l, O *p, int x, int y, int w, int h, int no) {
    O *b = box(p, x, y, w, h, 10, "");
    lv_obj_set_style_bg_opa(b, LV_OPA_COVER, LV_PART_MAIN);
    id(l_col)(b, 0, 0x28231F);
    pic_o = b;
    const bool have = strip(no) != nullptr;
    if (cw > 0 && (have || id(sk_prep) == 1)) show_live(l, b, 0, 0, w, h, no);
    else still(b, (w - 186) / 2, (h - 106) / 2 - 12, no);
    if (!have) prep(b, w, h, "Preparing preview…");
  }
  void bright_row(O *c, int y, int x = 18, int w = 300) {
    const bool o = on();
    O *b = box(c, x, y, w, 28, 0, "");
    lbl(b, 0, 0, 32, M28, "tx", "\U000F00E0", 1);
    O *s = id(l_slider)(b, 52, 4, w - 128, 20, 1, 100, "vio", [this](int v) { if (on()) sky("bri", to_string(v)); });
    const int v = std::max(1, atoi(main_()[1].c_str()));
    lv_slider_set_value(s, v, LV_ANIM_OFF);
    O *t = lbl(b, w - 60, 5, 60, R16, "tx", o ? to_string(v) + " %" : S("Off"), 2);
    lv_obj_set_ext_click_area(s, 14);
    if (!o) { lv_obj_set_style_opa(s, LV_OPA_40, LV_PART_MAIN); lv_obj_remove_flag(s, LV_OBJ_FLAG_CLICKABLE); }
    bri_s = s; bri_t = t;
    id(l_ev)(s, LV_EVENT_VALUE_CHANGED, [t](lv_event_t *e) { lv_label_set_text_fmt(t, "%d %%", (int) lv_slider_get_value((O *) lv_event_get_target(e))); });
    id(l_ev)(s, LV_EVENT_DELETE, [this, s](lv_event_t *) { if (bri_s == s) bri_s = bri_t = nullptr; });
  }
  void upd_bri() {
    if (!bri_s || !on() || lv_obj_has_state(bri_s, LV_STATE_PRESSED)) return;
    const int v = std::max(1, atoi(main_()[1].c_str()));
    if (v != bri_v) { bri_v = v; lv_slider_set_value(bri_s, v, LV_ANIM_OFF); id(l_txt)(bri_t, to_string(v) + " %"); }
  }
  int bri_v = -1;
  void tag(O *c, const char *ic, const char *role, const S &t) { lbl(c, 16, 14, 24, M20, role, ic, 1); lbl(c, 46, 16, 270, R14, role, t); }
  void off_card(O *c) {
    tag(c, "\U000F0425", "sx2", "The SKY is off");
    O *b = box(c, 18, 44, 300, 206, 10, "btn");
    id(l_shape)(b, 1, 102, 55, "t3");
    lbl(c, 18, 256, 300, R24, "tx", "SKY is off");
    lbl(c, 18, 288, 300, R14, "sx2", "Previews and settings work without it.");
    bright_row(c, 317);
    big_btn(c, 18, 360, 300, 2);
  }
  O *big_btn(O *c, int x, int y, int w, int k, std::function<void()> f = nullptr) {
    if (k == 1) {
      O *b = box(c, x, y, w, 56, 16, "vio2");
      pic(b, w / 2 - 78, 14, 28, 28, "spin", 0, ""); lbl(b, w / 2 - 36, 16, 170, R20, "vio", "Starting…");
      return b;
    }
    if (k == 2) return btn(c, x, y, w, 56, "Switch on the SKY", "\U000F0425", "yel", "black", [this]() { sky("power", "1"); }, "", R20);
    if (k == 4) return btn(c, x, y, w, 56, "Stop", "\U000F04DB", "btn", "tx", f, "", R20);
    return btn(c, x, y, w, 56, k == 3 ? "Try again" : "Play on SKY", k == 3 ? "\U000F0450" : "\U000F040A", "vio", "black", f, "", R20);
  }
  void start_fx(int no) { pend = no; pend_ms = millis(); fail = false; fxs("play", to_string(no)); refresh(); }
  void start_app(const S &n) { apend = n; apend_ms = millis(); afail = false; sky("activate", n); refresh(); }
  void low_row(O *c, std::function<void()> adj, bool now_) {
    const int r = run(); const S ra = run_app();
    btn(c, 18, 425, now_ ? 144 : 300, 56, "Adjust", "\U000F1542", "btn", "tx", adj, "", R16, M20);
    if (!now_) return;
    O *b = box(c, 174, 425, 144, 56, 16, "btn");
    if (r && strip(r)) show_live(mini, box(b, 8, 5, 68, 46, 0, ""), 0, 0, 68, 46, r); else if (!ra.empty()) icon(b, 16, 4, ra, 48); else lbl(b, 8, 10, 68, M36, "yel", "\U000F040A", 1);
    lbl(b, 82, 10, 58, R14, "yel", "On SKY"); lbl(b, 82, 29, 58, R14, "yel", "now");
    id(l_tap)(b, [this, r, ra]() { if (r) { sel = 0; fail = false; if (page != 0) go(0); else refresh(); } else if (page != 1) { view(ra); go(1); } else { view(ra); refresh(); } });
  }
  void left_effects() {
    int r = run(); S ra = run_app(); bool o = on();
    S s = str_sprintf("%d|%d|%d|%d|%d|%d|%s|%s|%s", r, sel, pend, fail, o, (int) (strip(sel ? sel : r) != nullptr), ra.c_str(), panels.c_str(), sel ? names[sel].c_str() : names[r].c_str());
    O *c = left[0];
    if (s == sig_left) return;
    sig_left = s;
    lv_obj_clean(c);
    if (sel) {
      id(l_set)(c, 2, "vio");
      tag(c, "\U000F0208", "vio", "Preview");
      live_or_still(big, c, 18, 44, 300, 206, sel);
      run_lbl(c, 18, 256, 300, R24, "tx", names[sel]);
      bool P = pend == sel;
      lbl(c, 18, 288, 300, R14, fail ? "red" : "sx2", fail ? "The SKY did not start it" : (P ? "Sent to the SKY" : (o ? "Not on the SKY yet" : "The SKY is off")));
      bright_row(c, 317);
      big_btn(c, 18, 360, 300, !o ? 2 : (P ? 1 : (fail ? 3 : 0)), [this]() { start_fx(sel); });
      low_row(c, [this]() { open_adjust(true, "", sel); }, o && (r || !ra.empty()));
      return;
    }
    id(l_set)(c, 2, "bd");
    if (!o) { off_card(c); return; }
    tag(c, "\U000F040A", "yel", "On the SKY now");
    if (r) live_or_still(big, c, 18, 44, 300, 206, r);
    else {
      O *b = box(c, 18, 44, 300, 206, 10, "btn");
      if (!ra.empty()) icon(b, 102, 55, ra, 96);
    }
    run_lbl(c, 18, 256, 300, R24, "tx", r ? (names[r].empty() ? pretty(now()[1]) : names[r]) : (ra.empty() ? S("Nothing") : ra));
    lbl(c, 18, 288, 300, R14, "sx2", r ? "SKY Effects" : "LaMetric app");
    bright_row(c, 317);
    if (r || !ra.empty()) btn(c, 18, 360, 300, 56, "Adjust", "\U000F1542", "vio", "black", [this, r, ra]() { open_adjust(r > 0, ra); }, "", R20);
    if (r) btn(c, 18, 425, 300, 56, "Back to the apps", "\U000F04DB", "btn", "tx", [this]() { fxs("stop"); toast("Effect stopped"); }, "", nullptr, M20);
  }
  void icon(O *p, int x, int y, const S &name, int w) {
    O *b = box(p, x, y, w, w, 14, "btn");
    int idx = -1, k = 0;
    for (auto &n : cut(id(ts_apps_names).state, '|')) { if (n == name) { idx = k; break; } k++; }
    if (id(l_atlas_ok) && idx >= 0) {
      int cols = std::max(1, atoi(cut(id(ts_apps_meta).state, '|')[0].c_str()));
      O *c = box(b, (w - 56) / 2, (w - 56) / 2, 56, 56, 0, "");
      image(c, -((idx % cols) * 64 + 4), -((idx / cols) * 64 + 4), &id(l_atlas));
    } else lbl(b, 0, (w - 28) / 2, w, R24, "tx", name.substr(0, 1), 1);
  }
  void view(const S &n) {
    asel = n; afail = false; av_ms = millis();
    if (!n.empty()) fxs("view", n);
  }
  void build_apps() {
    left[1] = box(pg[1], 16, 8, 340, 496, 20, "card", "bd");
    appg = scroll(pg[1], 372, 8, 640, 512);
  }
  void upd_apps() {
    S s = id(l_atlas_ok) ? "1" : "0";
    std::vector<S> L;
    for (auto &a : cut(id(ts_sky_apps).state, '^')) { S n = cut(a, '~')[0]; if (!n.empty() && n != "Effects") { L.push_back(n); s += "|" + n; } }
    if (s != sig_apps) {
      sig_apps = s;
      lv_obj_clean(appg); at.clear();
      int k = 0;
      for (auto &n : L) {
        O *b = box(appg, (k % 5) * 128, (k / 5) * 125, 120, 117, 16, "card", "bd");
        lv_obj_set_style_border_width(b, 3, LV_PART_MAIN);
        icon(b, 25, 5, n, 64);
        O *nl = lbl(b, 3, 0, 108, R14, "tx", n, 1);
        lv_label_set_long_mode(nl, LV_LABEL_LONG_WRAP);
        lv_obj_set_height(nl, LV_SIZE_CONTENT);
        lv_obj_update_layout(nl);
        int nh = std::min((int) lv_obj_get_height(nl), 2 * (int) lv_font_get_line_height(R14));
        lv_obj_set_height(nl, nh); lv_obj_set_y(nl, 90 - nh / 2);
        S nm = n;
        id(l_tap)(b, [this, nm]() { view(nm); refresh(); });
        longp(b, [this, nm]() { view(nm); open_adjust(false, nm); });
        lv_obj_set_style_bg_opa(b, LV_OPA_COVER, LV_PART_MAIN | LV_STATE_PRESSED);
        at.push_back({b, n}); k++;
      }
      box(appg, 0, ((k + 4) / 5) * 125, 10, 1, 0, "");
    }
    S r = run_app();
    for (auto &t : at) {
      bool R = t.second == r, A = t.second == asel;
      id(l_set)(t.first, 0, A ? "vio2" : "card");
      id(l_set)(t.first, 2, R ? "yel" : (A ? "vio" : "bd"));
      id(l_set)(lv_obj_get_child(t.first, 1), 1, R ? "yel" : (A ? "vio" : "tx"));
    }
  }
  Pix *app_pic(const S &n) {
    S d = id(ts_x_av_d).state;
    if (cut(d, '~')[0] != n) return nullptr;
    fetch("av", id(ts_x_av).state, true);
    auto it = pix.find("av");
    return it == pix.end() || it->second.px.empty() || it->second.url != id(ts_x_av).state ? nullptr : &it->second;
  }
  void app_plate(O *c, int x, int y, int w, int h, const S &n) {
    O *b = box(c, x, y, w, h, 10, "");
    lv_obj_set_style_bg_opa(b, LV_OPA_COVER, LV_PART_MAIN);
    id(l_col)(b, 0, 0x28231F);
    pic_o = b;
    const bool late = av_ms && age(av_ms) > 12000;
    if (app_pic(n)) { show_av(b, w, h, page == 3 ? wide : big); return; }
    if (!late && id(sk_prep) == 1 && cw > 0) show_live(page == 3 ? wide : big, b, 0, 0, w, h, -1);
    icon(b, (w - 72) / 2, (h - 72) / 2 - 10, n, 72);
    prep(b, w, h, late ? "No preview" : "Preparing preview…");
  }
  S app_note(const S &n) { auto d = av(); return d[1].empty() || d[0] != n ? S("LaMetric app") : d[1]; }
  void left_apps() {
    S r = run_app(); bool o = on(); int rf = run();
    bool have = !asel.empty() && app_pic(asel) != nullptr, late = av_ms && age(av_ms) > 12000;
    S sum;
    if (ui_app() == asel) { parse_ui(); int k = 0; for (auto &c : ctl) if (c.t == "pick" && c.vis && nice(c.val) != "Own colors" && k++ < 2) sum += (sum.empty() ? "" : " · ") + nice(c.val); }
    S s = asel + "|" + r + "|" + apend + (afail ? "f" : "") + (o ? "1" : "0") + (have ? id(ts_x_av).state : S(late ? "x" : "-")) + sum + to_string(rf);
    if (s == sig_left) return;
    sig_left = s;
    O *c = left[1];
    lv_obj_clean(c);
    if (asel.empty()) { if (!o) off_card(c); else { tag(c, "\U000F003B", "sx2", "Apps"); lbl(c, 18, 60, 300, R20, "tx", "Choose an app"); bright_row(c, 317); } return; }
    bool R = asel == r;
    id(l_set)(c, 2, R ? "bd" : "vio");
    if (R) tag(c, "\U000F040A", "yel", "On the SKY now"); else tag(c, "\U000F0208", "vio", "Preview");
    app_plate(c, 18, 44, 300, 206, asel);
    run_lbl(c, 18, 256, 300, R24, "tx", asel);
    run_lbl(c, 18, 288, 300, R14, afail ? "red" : "sx2", afail ? S("The SKY did not start it") : (sum.empty() ? app_note(asel) : sum));
    bright_row(c, 317);
    if (R) { btn(c, 18, 360, 300, 56, "Adjust", "\U000F1542", "vio", "black", [this]() { open_adjust(false, asel); }, "", R20); return; }
    big_btn(c, 18, 360, 300, !o ? 2 : (apend == asel ? 1 : (afail ? 3 : 0)), [this]() { start_app(asel); });
    low_row(c, [this]() { open_adjust(false, asel); }, o && (rf || !r.empty()));
  }
  S ui_app() { return id(ts_x_ui_app).state; }
  void open_adjust(bool f, const S &a, int no = 0) {
    tpl = f && no > 0 && no != run() ? no : 0;
    fx = f; app = tpl ? "#" + to_string(tpl) : (f ? S("Effects") : a); sig_act = ""; tab = ""; from = page; pal = ""; hold.clear(); adj_ms = millis();
    if (ui_app() != app || (!f && av()[0] != a)) { fxs("view", app); if (!f) av_ms = millis(); }
    go(3);
  }
  void parse_ui() {
    ctl.clear();
    std::map<int, std::array<S, 3>> col;
    for (auto &c : cut(id(ts_sky_ui).state, '^')) {
      auto f = cut(c, '~');
      if (f.size() < 6) continue;
      if (f[0] == "cols" && f[1].rfind("Color ", 0) == 0 && isdigit((unsigned char) f[1][6])) { col[atoi(f[1].c_str() + 6)] = {f[2], f[3], f[4]}; continue; }
      Ctl k{f[0], f[1], f[2], f[3], f[4], f[5] == "1", {}, {}};
      if (k.t == "pick" && k.label == "Mask") k.ex = "style";
      if (k.t == "cols") { k.cv = cut(k.val, '`'); k.ce = cut(k.ex, '`'); while (k.cv.size() < k.ce.size()) k.cv.push_back("0,000000"); }
      ctl.push_back(k);
    }
    if (!col.empty()) {
      Ctl k{"cols", "Colors", col.begin()->second[0], "", "", true, {}, {}};
      for (auto &c : col) { k.ce.push_back(c.second[0]); k.cv.push_back(c.second[1]); }
      ctl.push_back(k);
    }
    for (auto &c : ctl) {
      if (c.t == "cols") { for (size_t i = 0; i < c.ce.size(); i++) { auto h = hold.find(c.ce[i]); if (h != hold.end()) { if (h->second.val == c.cv[i] || millis() - h->second.ms > 5000) hold.erase(h); else c.cv[i] = h->second.val; } } c.val = ""; for (auto &v : c.cv) c.val += v + "`"; continue; }
      auto h = hold.find(c.ent);
      if (h == hold.end()) continue;
      if (h->second.val == c.val || (c.t == "num" && fabs(atof(h->second.val.c_str()) - atof(c.val.c_str())) < 1e-4) || millis() - h->second.ms > 5000) hold.erase(h);
      else c.val = h->second.val;
    }
    auto hid = cut(now()[8], '`');
    Ctl *cnt = find("candle count"), *arr = find("candle arrangement"), *wav = find("waves"), *clk = find("clock");
    for (auto &c : ctl) {
      if (!fx) for (auto &h : hid) if (!h.empty() && c.label == h) c.vis = false;
      if (arr && arr->val == "panels" && (&c == cnt || c.label == "Density")) c.vis = false;
      if (cnt && atof(cnt->val.c_str()) > 0 && c.label == "Density") c.vis = false;
      if (wav && wav->t == "sw" && wav->val != "on" && c.label == "Wave duration") c.vis = false;
      if (fx && clk && clk->t == "sw" && clk->val != "on" && c.label == "Clock color") c.vis = false;
    }
  }
  Ctl *find(const char *start) {
    for (auto &c : ctl) if (has(c.label, start) && tolower((unsigned char) c.label[0]) == start[0] && (c.label.size() == strlen(start) || strlen(start) > 6)) return &c;
    return nullptr;
  }
  S tab_of(const Ctl &c) {
    const S &l = c.label;
    bool color = has(l, "color") || has(l, "palette") || has(l, "background") || c.t == "cols" || c.ex == "palette" || c.ex == "gradient" || c.ex == "country" || c.ex == "flag";
    if (fx) {
      if (c.t == "lib" || l == "Template" || l == "Music player" || l == "Output" || l == "Frames per second" || has(l, "sprite") || has(l, "section") || l == "Picture fit" || l == "Icon") return "";
      if (has(l, "clock") || l == "Mask") return "Overlay";
      if (find("candle style") && (has(l, "candle") || l == "Size" || l == "Density")) return "Candles";
      if (has(l, "text")) return "Text";
      return color ? "Color" : "Motion";
    }
    if (color) return "Color";
    if (c.t == "pick") return "Style";
    return "Settings";
  }
  S sig_now() { S s = app + tab + pal; for (auto &c : ctl) if (c.vis) s += c.t + c.label + (c.t == "cols" ? to_string(shown(c)) : S()) + "|"; return s; }
  static int shown(const Ctl &c) { int n = 0; for (auto &v : c.cv) if (v[0] == '1') n++; return n; }
  void set(const S &ent, const S &v, const S &echo) {
    hold[ent] = {echo, millis()};
    id(l_do)("script.demo_display_sky", {{"what", "set"}, {"entity", ent}, {"value", v}});
    dirty = millis() | 1; busy = millis() | 1;
    ev_ui = (millis() - 60) | 1;
  }
  void adjust() {
    sub = box(scr, 0, 0, 1024, 600, 0, "bg");
    btn(sub, 16, 12, 72, 56, "", "\U000F0141", "btn", "tx", [this]() { go(from > 2 ? 0 : from); }, "", nullptr, M36);
    title_o = run_lbl(sub, 104, 14, 580, R24, "tx", "");
    lbl(sub, 104, 46, 560, R14, "sx2", fx ? "SKY Effects" : "LaMetric app");
    if (fx) {
      O *u = btn(sub, 708, 12, 152, 56, "Undo all", "\U000F0450", "btn", "sx2", [this]() {
        if (undo_ms == 0) { undo_ms = millis() | 1; id(l_txt)(undo_t, "Sure?"); return; }
        undo_ms = 0; id(l_txt)(undo_t, "Undo all"); hold.clear(); fxs("reset", tpl ? to_string(tpl) : S()); busy = millis() | 1; toast("All changes undone");
      }, "", nullptr, M20);
      undo_t = lv_obj_get_child(u, 1);
    }
    O *l = box(sub, 16, 88, 404, 496, 20, "card", "bd");
    left[2] = l;
    under_o = box(l, 18, 342, 364, 76, 0, "");
    note_o = box(l, 16, 274, 370, 30, 0, "");
    act_o = box(l, 18, 304, 364, 184, 0, "");
    lv_obj_move_to_index(act_o, 0);
    tabs_o = box(sub, 436, 88, 572, 56, 0, "");
    cont = scroll(sub, 436, 156, 576, 444);
    sig_adj_pic();
    sig_adj = "";
  }
  void sig_adj_pic() {                          
    if (page != 3 || sub == nullptr) return;
    if (lv_obj_get_child_count(left[2]) > 3) lv_obj_delete(lv_obj_get_child(left[2], 3));
    ring_o = nullptr;
    if (fx) live_or_still(wide, left[2], 20, 14, 360, 254, tpl ? tpl : run()); else app_plate(left[2], 20, 14, 360, 254, app);
  }
  void upd_act() {
    if (!act_o) return;
    const bool o = on(), R = fx ? !tpl && run() > 0 : run_app() == app, P = fx ? pend != 0 && pend == tpl : apend == app, F = fx ? fail : afail;
    S s = str_sprintf("%d%d%d%d", o, R, P, F) + app;
    if (s == sig_act) return;
    sig_act = s;
    lv_obj_clean(act_o);
    bright_row(act_o, 4, 0, 364);
    if (!o) big_btn(act_o, 0, 124, 364, 2);
    else if (R && fx) big_btn(act_o, 0, 124, 364, 4, [this]() { fxs("stop"); go(0); toast("Effect stopped"); });
    else if (R) { O *b = box(act_o, 0, 124, 364, 56, 16, "yel2"); lbl(b, 84, 16, 30, M20, "yel", "\U000F040A", 1); lbl(b, 122, 16, 200, R20, "yel", "On the SKY now"); }
    else big_btn(act_o, 0, 124, 364, P ? 1 : (F ? 3 : 0), [this]() { if (fx) start_fx(tpl); else start_app(app); });
  }
  void upd_note() {
    if (!note_o) return;
    int st = busy ? 1 : (fx ? (tpl ? 4 : 2) : 3);
    if (busy && pic_o && !ring_o) { ring_o = box(pic_o, lv_obj_get_width(pic_o) - 56, 12, 44, 44, 22, "card"); pic(ring_o, 8, 8, 28, 28, "spin", 0, ""); }
    else if (!busy && ring_o) { lv_obj_delete(ring_o); ring_o = nullptr; }
    if ((intptr_t) lv_obj_get_user_data(note_o) == st && fx) return;
    lv_obj_set_user_data(note_o, (void *) (intptr_t) st);
    lv_obj_clean(note_o);
    if (st == 1) { pic(note_o, 4, 1, 22, 22, "spin", 0, ""); lbl(note_o, 36, 3, 320, R14, "vio", "Updating the preview…"); }
    else if (st == 2) { lbl(note_o, 0, 1, 28, M20, "acc", "\U000F012C", 1); lbl(note_o, 36, 3, 320, R14, "acc", "Live on the SKY"); }
    else if (st == 4) { lbl(note_o, 0, 1, 28, M20, "vio", "\U000F0208", 1); lbl(note_o, 36, 3, 330, R14, "vio", "Preview · used at the next Play"); }
    else { lbl(note_o, 0, 1, 28, M20, "sx2", "\U000F02E9", 1); run_lbl(note_o, 36, 3, 330, R14, "sx2", app_note(app)); }
  }
  void upd_under() {
    if (!under_o) return;
    std::vector<std::pair<S, S>> L;
    if (fx) {
      Ctl *f = find("flame color"), *s = find("candle style"), *p = nullptr;
      for (auto &c : ctl) if (c.t == "pick" && c.label.rfind("Colors preset", 0) == 0 && c.val != "Custom") p = &c;
      if (f) L.push_back({"Color", opt_name(f->val)}); else L.push_back({"Colors", p ? nice(p->val) : S("Own colors")});
      if (s) L.push_back({"Style", opt_name(s->val)});
      if (Ctl *m = find("mask")) L.push_back({"Mask", nice(m->val)});
      if (Ctl *k = find("clock")) L.push_back({"Clock", k->val == "on" ? "On" : "Off"});
    } else for (auto &c : ctl) if (c.vis && (c.t == "pick" || c.t == "seg") && L.size() < 4 && !(c.t == "pick" && c.val == "Custom")) L.push_back({c.label.rfind("Colors", 0) == 0 || c.label.find("color preset") != S::npos ? S("Colors") : short_(c.label), nice(c.val)});
    S s; for (auto &x : L) s += x.first + x.second;
    if (s == sig_src) return;
    sig_src = s;
    lv_obj_clean(under_o);
    int k = 0;
    for (auto &x : L) { if (k > 3) break; const int X = (k % 2) * 188, Y = (k / 2) * 38; lbl(under_o, X, Y, 176, R14, "sx2", x.first); run_lbl(under_o, X, Y + 16, 176, R16, "tx", x.second); k++; }
  }
  static S short_(S l) {
    for (const char *x : {" (more info", " (extra)", " (0 = by"}) { size_t p = l.find(x); if (p != S::npos) l = l.substr(0, p); }
    size_t p = l.find("preset: ");
    if (p != S::npos) { l = l.substr(p + 8); if (!l.empty()) l[0] = toupper((unsigned char) l[0]); }
    if (l == "Horisontal Ray") l = "Horizontal ray";
    if (l == "Vertical Ray") l = "Vertical ray";
    if (l == "Candle count") l = "Number";
    if (l == "Candle style") l = "Style";
    if (l == "Candle arrangement") l = "Arrangement";
    return l;
  }
  S val_text(const Ctl &c, float v) {
    auto m = cut(c.ex, '`');
    float mx = m.size() > 1 ? atof(m[1].c_str()) : 100;
    if (has(c.label, "candle count")) return v < 1 ? S("Auto") : str_sprintf("%g", v);
    if (c.label == "Angle") return str_sprintf("%g°", v);
    if (c.label == "Speed" && mx <= 10) return str_sprintf("%.3g ×", v);
    if (c.label == "Transition" || has(c.label, "duration")) return str_sprintf("%g s", v);
    if (c.label == "Beat") return str_sprintf("%g bpm", v);
    if (mx == 100) return str_sprintf("%g %%", v);
    return str_sprintf("%g", v);
  }
  int num_row(const Ctl &c, int y) {
    auto m = cut(c.ex, '`');
    float mn = m.size() > 0 ? atof(m[0].c_str()) : 0, mx = m.size() > 1 ? atof(m[1].c_str()) : 100, st = m.size() > 2 ? atof(m[2].c_str()) : 1;
    if (st <= 0) st = 1;
    bool cand = find("candle style") != nullptr;
    S kind = pic_kind(c.label, cand);
    O *b = box(cont, 0, y, 572, 96, 16, "card");
    auto pv = [kind, mn, mx](float v) { return kind == "count" || kind == "bars" || kind == "angle" ? v : (mx > mn ? (v - mn) / (mx - mn) : 0); };
    float cur = atof(c.val.c_str());
    O *p = pic(b, 12, 12, 88, 72, kind, pv(cur));
    S n = cand && c.label == "Intensity" ? S("Flicker") : short_(c.label);
    run_lbl(b, 120, 14, 270, R20, "tx", n);
    O *vl = lbl(b, 400, 14, 152, R20, "vio", val_text(c, cur), 2);
    int steps = std::max(1, (int) lroundf((mx - mn) / st));
    S e = c.ent; Ctl cc = c;
    O *s = id(l_slider)(b, 134, 60, 412, 20, 0, steps, "vio", [this, e, mn, st](int x) { S v = str_sprintf("%g", mn + x * st); set(e, v, v); });
    lv_slider_set_value(s, (int) lroundf((cur - mn) / st), LV_ANIM_OFF);
    id(l_ev)(s, LV_EVENT_VALUE_CHANGED, [this, vl, p, pv, mn, st, cc](lv_event_t *ev) {
      float v = mn + lv_slider_get_value((O *) lv_event_get_target(ev)) * st;
      lv_label_set_text(vl, val_text(cc, v).c_str()); pval(p, pv(v));
    });
    upd[e] = [this, s, vl, p, pv, mn, st](const Ctl &k) {
      if (lv_obj_has_state(s, LV_STATE_PRESSED)) return;
      float v = atof(k.val.c_str());
      lv_slider_set_value(s, (int) lroundf((v - mn) / st), LV_ANIM_OFF);
      id(l_txt)(vl, val_text(k, v)); pval(p, pv(v));
    };
    return y + 104;
  }
  O *sw_obj(O *b, int x, int y, bool v) {
    O *t = box(b, x, y, 84, 44, 22, v ? "vio" : "btn2");
    box(t, v ? 44 : 4, 4, 36, 36, 18, "knob");
    return t;
  }
  int sw_row(const Ctl &c, int y) {
    O *b = box(cont, 0, y, 572, 72, 16, "card");
    bool v = c.val == "on";
    const char *ic = has(c.label, "clock") ? "\U000F0954" : has(c.label, "wave") ? "\U000F078D" : has(c.label, "sparkle") ? "\U000F0674" : has(c.label, "color") ? "\U000F03D8" : has(c.label, "shape") ? "\U000F06E1" : "\U000F1542";
    O *i = lbl(b, 12, 18, 56, M36, v ? "vio" : "t3", ic, 1);
    run_lbl(b, 84, 25, 370, R20, "tx", short_(c.label));
    O *t = sw_obj(b, 472, 14, v);
    S e = c.ent;
    id(l_tap)(b, [this, e, t]() { bool n = lv_obj_get_x(lv_obj_get_child(t, 0)) < 20; set(e, n ? "1" : "0", n ? "on" : "off"); });
    upd[e] = [t, i](const Ctl &k) { bool v = k.val == "on"; id(l_set)(t, 0, v ? "vio" : "btn2"); lv_obj_set_x(lv_obj_get_child(t, 0), v ? 44 : 4); id(l_set)(i, 1, v ? "vio" : "t3"); };
    return y + 80;
  }
  int seg_row(const Ctl &c, int y) {
    auto op = cut(c.ex, '`');
    int n = op.size();
    S e = c.ent;
    auto B = std::make_shared<std::vector<std::pair<O *, S>>>();
    if (c.label == "Candle style") {
      int w = (572 - (n - 1) * 8) / std::max(1, n);
      for (int i = 0; i < n; i++) {
        O *b = box(cont, i * (w + 8), y, w, 112, 14, "btn", "btn");
        pic(b, (w - 4 - 88) / 2, 6, 88, 72, "c:" + op[i], 0, "");
        lbl(b, 2, 82, w - 8, R14, "tx", opt_name(op[i]), 1);
        S o = op[i];
        id(l_tap)(b, [this, e, o]() { set(e, o, o); });
        B->push_back({b, o});
      }
      y += 120;
    } else {
      bool one = c.label == "Candle arrangement";
      int per = n <= 4 ? n : (n <= 6 ? 3 : 4), rows = (n + per - 1) / std::max(1, per), w = (572 - (one ? 0 : 32) - (per - 1) * 8) / std::max(1, per);
      O *b = one ? box(cont, 0, y, 572, 60, 0, "") : box(cont, 0, y, 572, 52 + rows * 60, 16, "card");
      if (!one) run_lbl(b, 16, 12, 540, R20, "tx", short_(c.label));
      for (int i = 0; i < n; i++) {
        S o = op[i];
        B->push_back({chip(b, (one ? 0 : 16) + (i % per) * (w + 8), (one ? 0 : 44) + (i / per) * 60, w, 52, opt_name(o), "", false, [this, e, o]() { set(e, o, o); }), o});
      }
      y += (one ? 60 : 60 + rows * 60);
    }
    auto f = [this, B](const Ctl &k) { for (auto &x : *B) { bool a = x.second == k.val; if (lv_obj_get_child_count(x.first) && lv_obj_has_flag(x.first, LV_OBJ_FLAG_CLICKABLE)) { id(l_set)(x.first, 0, a ? "vio2" : "btn"); id(l_set)(x.first, 2, a ? "vio" : "btn"); id(l_set)(lv_obj_get_child(x.first, lv_obj_get_child_count(x.first) - 1), 1, a ? "vio" : "tx"); } } };
    f(c);
    upd[e] = f;
    return y;
  }
  static uint32_t hexc(const S &v) { size_t p = v.find(','); return p == S::npos ? 0 : (uint32_t) strtoul(v.c_str() + p + 1, nullptr, 16); }
  void color_tap(const S &e, O *b) { id(l_col_target) = e; id(l_col_obj) = b; id(l_open)("sky_col"); }
  int col_row(const Ctl &c, int y) {
    int n = shown(c), all = c.ce.size(), per = 7, cells = std::min(all, n + (n < all ? 1 : 0)), rows = (cells + per - 1) / per;
    bool name = c.label != "Colors";
    bool one = name && all == 1;                
    O *b = box(cont, 0, y, 572, one ? 76 : (name ? 48 : 10) + rows * 66, 16, "card");
    if (name) run_lbl(b, 16, one ? 26 : 14, 380, R20, "tx", short_(c.label));
    int k = 0;
    auto W = std::make_shared<std::vector<O *>>();
    bool plus = false;
    for (int i = 0; i < all; i++) {
      bool o = c.cv[i][0] == '1';
      if (!o && plus) continue;
      if (!o) plus = true;
      O *s = box(b, one ? 500 : 16 + (k % per) * 58, (name ? (one ? 10 : 46) : 10) + (k / per) * 66, 56, 56, 28, "");
      lv_obj_set_style_border_width(s, 3, LV_PART_MAIN);
      id(l_set)(s, 2, o ? "knob" : "t3");
      if (o) { lv_obj_set_style_bg_opa(s, LV_OPA_COVER, LV_PART_MAIN); lv_obj_set_style_bg_color(s, lv_color_hex(hexc(c.cv[i])), LV_PART_MAIN); }
      else lbl(s, 0, 10, 50, M28, "sx2", "\U000F0415", 1);
      S e = c.ce[i];
      id(l_tap)(s, [this, e, s]() { color_tap(e, s); });
      W->push_back(s); k++;
    }
    if (n > 1) {
      O *g_ = box(b, 440, name ? 52 : 16, 116, 44, 10, "");
      auto cv = std::make_shared<std::vector<uint32_t>>();
      for (auto &v : c.cv) if (v[0] == '1') cv->push_back(hexc(v));
      id(l_ev)(g_, LV_EVENT_DRAW_MAIN_END, [cv](lv_event_t *ev) {
        lv_area_t a; lv_obj_get_coords((O *) lv_event_get_target(ev), &a);
        Pen q{lv_event_get_layer(ev), (float) a.x1, (float) a.y1};
        for (int x = 0; x < 116; x += 2) {
          float t = std::min(1.0f, x / 113.0f) * (cv->size() - 1); int j = std::min((int) t, (int) cv->size() - 2); float f = t - j;
          uint32_t A = (*cv)[j], B = (*cv)[j + 1]; int r = 0;
          for (int s = 16; s >= 0; s -= 8) { int u = (A >> s) & 255, v = (B >> s) & 255; r |= (int) (u + (v - u) * f) << s; }
          float in = x < 8 ? 8 - x : (x > 104 ? x - 104 : 0), up = in > 0 ? 10 - sqrtf(std::max(0.0f, 100 - in * in)) : 0;
          q.rect(x, up, 2, 44 - 2 * up, 0, lv_color_hex(r));
        }
      });
      upd[c.ent] = [W, cv, g_](const Ctl &k) {
        cv->clear(); size_t i = 0;
        for (auto &v : k.cv) if (v[0] == '1') { cv->push_back(hexc(v)); if (i < W->size()) lv_obj_set_style_bg_color((*W)[i], lv_color_hex(hexc(v)), LV_PART_MAIN); i++; }
        if (cv->size() > 1) lv_obj_invalidate(g_);
      };
    } else upd[c.ent] = [W](const Ctl &k) { size_t i = 0; for (auto &v : k.cv) if (v[0] == '1' && i < W->size()) { lv_obj_set_style_bg_color((*W)[i], lv_color_hex(hexc(v)), LV_PART_MAIN); i++; } };
    return y + (one ? 84 : (name ? 56 : 18) + rows * 66);
  }
  int clock_color(const Ctl &c, int y) {
    static const uint32_t K[8] = {0xFFFFFF, 0xFFBE6E, 0xFF6E00, 0xFF0000, 0x00DC50, 0x3C78FF, 0xFF2896, 0x9A3C00};
    static const char *N[8] = {"White", "Warm white", "Amber", "Red", "Green", "Blue", "Pink", "Dim amber"};
    O *b = box(cont, 0, y, 572, 112, 16, "card");
    lbl(b, 16, 12, 250, R20, "tx", "Clock color");
    O *vl = lbl(b, 300, 12, 256, R20, "vio", "", 2);
    auto B = std::make_shared<std::vector<std::pair<O *, S>>>();
    auto op = cut(c.ex, '`');
    int k = 0; S e = c.ent;
    for (auto &o : op) {
      if (k > 9) break;
      O *s = box(b, 13 + k * 55, 46, 52, 52, 26, "btn2", "btn2");
      int j = -1; for (int i = 0; i < 8; i++) if (o == N[i]) j = i;
      if (j >= 0) { lv_obj_set_style_bg_color(s, lv_color_hex(K[j]), LV_PART_MAIN); }
      else if (o == "Custom") lbl(s, 0, 13, 48, M20, "tx", "\U000F03D8", 1);
      else lbl(s, 0, 15, 48, R14, "tx", o, 1);
      lv_obj_set_style_border_width(s, 4, LV_PART_MAIN);
      S v = o;
      id(l_tap)(s, [this, e, v]() {
        set(e, v, v);
        if (v == "Custom") for (auto &x : ctl) if (x.t == "cols" && has(x.label, "clock color")) color_tap(x.ce[0], nullptr);
      });
      B->push_back({s, o}); k++;
    }
    auto f = [B, vl](const Ctl &q) { if (q.t == "cols") return; id(l_txt)(vl, q.val); for (auto &x : *B) id(l_set)(x.first, 2, x.second == q.val ? "vio" : "btn2"); };
    f(c); upd[e] = f;
    return y + 120;
  }
  void render() {                               
    std::vector<S> T;
    static const char *ORD[7] = {"Color", "Style", "Motion", "Candles", "Text", "Settings", "Overlay"};
    static const char *ICO[7] = {"\U000F03D8", "\U000F013A", "\U000F059D", "\U000F05E2", "\U000F075A", "\U000F1542", "\U000F0570"};
    for (auto o : ORD) for (auto &c : ctl) if (c.vis && tab_of(c) == o) { T.push_back(o); break; }
    if (std::find(T.begin(), T.end(), tab) == T.end()) tab = T.empty() ? S() : T[0];
    int32_t sy = lv_obj_get_scroll_y(cont);
    static S last; if (last != app + tab + pal) sy = 0; last = app + tab + pal;
    upd.clear(); g.box = nullptr; id(l_col_obj) = nullptr;
    lv_obj_clean(tabs_o); lv_obj_clean(cont);
    int n = T.size(), i = 0;
    for (auto &t : T) {
      int w = (572 - 8 * (n - 1)) / n, j = 0;
      while (S(ORD[j]) != t) j++;
      S nm = t;
      chip(tabs_o, i * (w + 8), 0, w, 56, t, t == "Text" ? "" : ICO[j], t == tab, [this, nm]() { tab = nm; ev_ui = (millis() - 60) | 1; sig_adj = ""; });
      i++;
    }
    int y = 0;
    if (T.empty()) { lbl(cont, 8, 12, 540, R16, "sx2", ui_app() == app ? "Nothing to adjust here." : "Loading the settings…"); return; }
    std::vector<const Ctl *> P;
    auto rank = [this](const Ctl &c) {
      const S &l = c.label;
      if (c.t == "pick") return 100 + (c.ex == "palette" ? 0 : c.ex == "gradient" ? 1 : c.ex == "country" || c.ex == "flag" ? 8 : c.ex == "generic" ? 9 : 2);
      if (c.t == "sw" && l == "Clock") return 0;
      if (has(l, "clock")) return 1;
      if (c.t == "cols") return l == "Colors" ? 2 : 3;
      if (c.t == "seg") return 5;
      if (c.t == "sw") return has(l, "wave") ? 20 : has(l, "sparkle") ? 23 : 10;
      return l == "Wave duration" ? 21 : 10;
    };
    std::vector<const Ctl *> Q;
    for (auto &c : ctl) if (c.vis && tab_of(c) == tab) Q.push_back(&c);
    std::stable_sort(Q.begin(), Q.end(), [&](const Ctl *x, const Ctl *z) { return rank(*x) < rank(*z); });
    for (auto q : Q) {
      const Ctl &c = *q;
      if (c.t == "pick") { P.push_back(q); continue; }
      if (c.t == "num") y = num_row(c, y);
      else if (c.t == "sw") y = sw_row(c, y);
      else if (has(c.label, "clock color")) { if (c.t == "seg") y = clock_color(c, y); }
      else if (c.t == "seg") y = seg_row(c, y);
      else if (c.t == "cols") y = col_row(c, y);
    }
    if (!P.empty()) {
      const Ctl *a = P[0];
      for (auto p : P) if (p->ent == pal) a = p;
      pal = a->ent;
      if (P.size() > 1) {
        int k = 0, per = P.size() <= 3 ? P.size() : 3, w = (572 - 8 * (per - 1)) / per;
        for (auto p : P) {
          S e = p->ent, t = short_(p->label);
          const char *ic = p->ex == "palette" ? "\U000F08B5" : p->ex == "country" || p->ex == "flag" ? "\U000F0240" : p->ex == "gradient" ? "\U000F174A" : p->ex == "icons" ? "\U000F02E9" : "\U000F013A";
          if (p->ex == "gradient") t = "Gradients";
          O *c = chip(cont, (k % per) * (w + 8), y + (k / per) * 60, w, 52, "", ic, p == a, [this, e]() { pal = e; sig_adj = ""; ev_ui = (millis() - 60) | 1; });
          run_lbl(c, 0, 0, 0, R16, p == a ? "vio" : "tx", t);
          k++;
        }
        y += ((k + per - 1) / per) * 60;
      } else { lbl(cont, 4, y + 6, 300, R16, "sx2", short_(a->label)); y += 32; }
      if (a->ex == "country" || a->ex == "flag" || a->ex == "generic") {
        O *b = box(cont, 0, y, 572, 72, 16, "card");
        lbl(b, 12, 18, 56, M36, "vio", a->ex == "generic" ? "\U000F0570" : "\U000F0240", 1);
        O *vl = run_lbl(b, 84, 12, 400, R20, "tx", a->val == "Custom" ? S("No flag chosen") : nice(a->val));
        lbl(b, 84, 42, 400, R14, "sx2", a->ex == "generic" ? "Tap to choose" : "Tap to choose from A to Z");
        lbl(b, 520, 22, 40, M28, "tx", "\U000F0142", 1);
        S e = a->ent, k = a->ex;
        id(l_tap)(b, [this, e, k]() { id(l_pick_req)(e, k, "", -1); });
        upd[e] = [vl](const Ctl &c) { id(l_txt)(vl, c.val == "Custom" ? S("No flag chosen") : nice(c.val)); };
        y += 80;
      } else {
        open_grid(cont, 0, y, 572, 0, a->ent, a->ex, -1);
        S e = a->ent;
        upd[e] = [this](const Ctl &c) { if (c.val == "Custom" && g.wait < 0) { g.sel = -1; grid_mark(); } };
      }
    }
    lv_obj_update_layout(cont);
    lv_obj_scroll_to_y(cont, sy, LV_ANIM_OFF);
  }
  bool pressed(O *o) {
    if (o == nullptr) return false;
    if (lv_obj_has_state(o, LV_STATE_PRESSED) && o != cont) return true;
    for (uint32_t i = 0; i < lv_obj_get_child_count(o); i++) if (pressed(lv_obj_get_child(o, i))) return true;
    return false;
  }
  void upd_adjust() {
    if (page != 3 || !sub) return;
    bool here = ui_app() == app;
    if (here) parse_ui(); else ctl.clear();
    S t = tpl ? names[tpl] : fx ? (names[run()].empty() ? pretty(now()[1]) : names[run()]) : app;
    if (undo_ms == 0) id(l_txt)(title_o, t);
    if (!here && millis() - adj_ms > 6000) { adj_ms = millis(); fxs("view", app); }
    S s = sig_now() + (here ? "1" : "0") + (fx ? to_string(run()) : S());
    if (s != sig_adj) {
      if (pressed(cont)) { ev_ui = millis() | 1; return; }
      sig_adj = s; render(); sig_adj = sig_now() + (here ? "1" : "0") + (fx ? to_string(run()) : S());
    } else for (auto &c : ctl) { auto it = upd.find(c.ent); if (it != upd.end() && c.vis) it->second(c); }
    upd_under(); upd_note(); upd_act();
  }
  void open_grid(O *p, int x, int y, int w, int h, const S &ent, const S &kind, int pg_) {
    if (kind == "library" && g.box) { lv_obj_delete(g.box); g.box = nullptr; }
    g.box = h ? scroll(p, x, y, w + 4, h) : box(p, x, y, w, 120, 0, "");
    g.ent = ent; g.kind = kind; g.page = pg_; g.im.clear(); g.rg.clear(); g.ce.clear(); g.sel_o = g.press = nullptr; g.ready = false; g.wait = -1; g.sel = -1; g.names.clear();
    pic(g.box, w / 2 - 80, 40, 28, 28, "spin", 0, "");
    lbl(g.box, w / 2 - 40, 44, 200, R16, "sx2", kind == "library" ? "Loading pictures…" : "Loading…");
    g.ms = millis();
    if (pg_ != -2) ask_grid();      
  }
  void ask_grid() {
    if (g.page == -2) g.page = -1;
    g.rq++; g.ms = millis();
    id(l_do)("script.demo_display_sky_grid", {{"entity", g.ent}, {"kind", g.kind}, {"page", to_string(g.page)}, {"rq", to_string(g.rq)}});
  }
  void got_grid() {
    auto m = cut(id(ts_x_grid_meta).state, '|');
    if (g.box == nullptr || m.size() < 9 || m[1] != g.ent || atoi(m[6].c_str()) != (g.page == -2 ? 0 : g.rq)) return;
    g.sel = atoi(m[2].c_str()); g.page = atoi(m[3].c_str()); g.pages = atoi(m[4].c_str()); g.parts = atoi(m[7].c_str()); g.rows = std::max(1, atoi(m[8].c_str()));
    g.names = cut(id(ts_x_grid_names).state, '|');
    bool pal_ = g.kind == "palette" || g.kind == "gradient" || g.kind == "country", lib = g.kind == "library";
    g.cols = pal_ ? 3 : 4; g.cw = lib ? 153 : (pal_ ? 186 : 137); g.ch = lib ? 118 : (pal_ ? 64 : 98);
    int cx = g.cw + 8, cy = g.ch + 8, n = g.names.size();
    lv_obj_clean(g.box); g.im.clear(); g.rg.clear(); g.ce.clear(); g.sel_o = g.press = nullptr;
    int H = ((n + g.cols - 1) / g.cols) * cy;
    if (n == 1 && g.names[0].empty()) { lbl(g.box, 8, 30, 500, R16, "sx2", lib ? "No pictures. Tap the search field for other words." : "Nothing to choose here."); return; }
    O *in = lib ? box(g.box, 0, 0, 636, H, 0, "") : g.box;
    if (!lib) lv_obj_set_height(g.box, H + (g.pages > 1 ? 68 : 0));
    g.url = id(ts_x_grid).state; g.ms = millis() | 1;
    g.ring_h = lib ? 92 : (pal_ ? 40 : 72);
    const int qx = lib ? 36 : (pal_ ? 10 : 12), qy = lib ? 8 : (pal_ ? 9 : 10), qw = lib ? 80 : (pal_ ? 166 : 113), qh = lib ? 80 : (pal_ ? 26 : 54);
    for (int i = 0; i < n; i++) {
      int x = (i % g.cols) * cx, y = (i / g.cols) * cy;
      O *c = box(in, x, y, g.cw, g.ch, 14, "card", "bd");
      lv_obj_set_style_border_width(c, 2, LV_PART_MAIN);
      g.ce.push_back(image(box(in, x + qx, y + qy, qw, qh, 0, ""), -(x + qx), -(i / g.cols % g.rows * cy + qy), nullptr));
    }
    for (int i = 0; i < g.parts; i++) {
      g.im.push_back(image(in, 0, i * g.rows * cy, nullptr)); g.rg.push_back(nullptr);
      id(l_sh)(g.im.back(), false);                 
      S u = part_url(i);
      if (u.empty()) continue;
      if (fetch("g" + to_string(i), u)) { grid_pic(i); continue; }
      int a = i * g.rows * g.cols, e = std::min(n, a + g.rows * g.cols);
      O *w = g.rg[i] = box(in, 0, i * g.rows * cy, g.cols * cx, std::max(1, (e - a + g.cols - 1) / g.cols) * cy, 0, "");
      for (int q = 0; q < e - a; q++) box(w, (q % g.cols) * cx, (q / g.cols) * cy, g.cw, g.ch, 14, "");
    }
    for (int i = 0; i < n; i++) {
      auto f = cut(g.names[i], '~');
      int x = (i % g.cols) * cx, y = (i / g.cols) * cy;
      lbl(in, x + 6, y + (lib ? 94 : (pal_ ? 40 : 72)), g.cw - 12, R14, "tx", f[0], 1);
      if (f.size() > 1) lbl(in, x + g.cw - 32, y + 8, 26, M20, "sx2", "\U000F093A", 1);
    }
    g.press = box(in, 0, 0, g.cw, g.ch, 14, "white"); lv_obj_set_style_bg_opa(g.press, LV_OPA_20, LV_PART_MAIN); id(l_sh)(g.press, false);
    g.sel_o = box(in, 0, 0, g.cw, g.ch, 14, "", "vio"); lv_obj_set_style_border_width(g.sel_o, 3, LV_PART_MAIN);
    grid_mark();
    lv_obj_add_flag(in, LV_OBJ_FLAG_CLICKABLE);
    auto cell = [this, in, cx, cy]() -> int {
      lv_indev_t *d = lv_indev_active();
      if (d == nullptr) return -1;
      lv_point_t p; lv_indev_get_point(d, &p); lv_area_t a; lv_obj_get_coords(in, &a);
      int c = (p.x - a.x1) / cx, r = (p.y - a.y1) / cy, i = r * g.cols + c;
      return c < 0 || c >= g.cols || i < 0 || i >= (int) g.names.size() ? -1 : i;
    };
    id(l_ev)(in, LV_EVENT_PRESSED, [this, cell, cx, cy](lv_event_t *) { int i = cell(); if (i >= 0) { lv_obj_set_pos(g.press, (i % g.cols) * cx, (i / g.cols) * cy); id(l_sh)(g.press, true); } });
    auto un = [this](lv_event_t *) { id(l_sh)(g.press, false); };
    id(l_ev)(in, LV_EVENT_RELEASED, un); id(l_ev)(in, LV_EVENT_PRESS_LOST, un);
    id(l_ev)(in, LV_EVENT_CLICKED, [this, cell](lv_event_t *) {
      int i = cell();
      if (i < 0) return;
      g.sel = i; g.wait = i; grid_mark();
      id(l_do)("script.demo_display_sky_grid_pick", {{"index", to_string(i)}});
      if (g.kind == "library") { save = 0; bigsig = ""; sig_left = ""; refresh(); }
      else { dirty = millis() | 1; busy = millis() | 1; }
      if (g.kind == "library" && g.names[i].find("~1") != S::npos) { av_ms = millis(); fxs("lib_view", cut(g.names[i], '~')[0]); }
    });
    if (g.pages > 1) {
      int y = H, w = lib ? 636 : 572;
      O *pr = btn(g.box, w / 2 - 150, y, 90, 56, "", "\U000F0141", "btn", "tx", [this]() { turn(-1); });
      lbl(g.box, w / 2 - 50, y + 18, 100, R16, "tx", str_sprintf("%d / %d", g.page + 1, g.pages), 1);
      O *nx = btn(g.box, w / 2 + 60, y, 90, 56, "", "\U000F0142", "btn", "tx", [this]() { turn(1); });
      if (g.page <= 0) id(l_sh)(pr, false);
      if (g.page >= g.pages - 1) id(l_sh)(nx, false);
    }
    g.ready = true;
    if (lib) { lv_obj_scroll_to_y(g.box, 0, LV_ANIM_OFF); sig_left = ""; bigsig = ""; }
    ev_all = millis() | 1;
  }
  void turn(int d) { int p = g.page + d; O *par = lv_obj_get_parent(g.box); S k = g.kind, e = g.ent; if (k == "library") open_grid(par, 372, 132, 636, 388, e, k, p); else { int y = lv_obj_get_y(g.box); lv_obj_delete(g.box); open_grid(par, 0, y, 572, 0, e, k, p); } }
  void grid_mark() {
    if (!g.sel_o) return;
    id(l_sh)(g.sel_o, g.sel >= 0);
    if (g.sel >= 0) lv_obj_set_pos(g.sel_o, (g.sel % g.cols) * (g.cw + 8), (g.sel / g.cols) * (g.ch + 8));
  }
  void grid_pic(int i) {
    if (!g.box || i >= (int) g.im.size()) return;
    if (i < (int) g.rg.size() && g.rg[i]) { lv_obj_delete(g.rg[i]); g.rg[i] = nullptr; }
    const lv_image_dsc_t *d = &pix["g" + to_string(i)].d;
    lv_image_set_src(g.im[i], d);
    for (int k = i * g.rows * g.cols; k < std::min((int) g.ce.size(), (i + 1) * g.rows * g.cols); k++) {
      lv_image_set_src(g.ce[k], d);
      lv_obj_invalidate(g.ce[k]);
    }
    if (g.kind == "library") { bigsig = ""; sig_left = ""; ev_all = millis() | 1; }
  }
  std::vector<S> lib() { auto d = cut(id(ts_sky_lib).state, '~'); while (d.size() < 7) d.push_back(""); return d; }
  O *q_t = nullptr, *q_n = nullptr, *src[3] = {}, *size_o = nullptr;
  void build_pictures() {
    pl = box(pg[2], 16, 8, 340, 496, 20, "card", "bd");
    O *f = box(pg[2], 372, 8, 636, 56, 16, "card", "bd");
    lbl(f, 12, 12, 32, M28, "sx2", "\U000F0349", 1);
    q_t = run_lbl(f, 56, 14, 390, R20, "tx", "");
    q_n = lbl(f, 460, 16, 156, R14, "sx2", "", 2);
    id(l_tap)(f, []() { id(l_open)("sky_lib"); });
    static const char *N[3] = {"My pictures", "Divoom", "LaMetric"}, *V[3] = {"Folder", "Divoom gallery", "LaMetric icons"}, *I[3] = {"\U000F02E9", "\U000F0570", "\U000F003B"};
    static const int X[3] = {372, 546, 678}, W[3] = {166, 124, 136};
    for (int i = 0; i < 3; i++) { S v = V[i]; src[i] = chip(pg[2], X[i], 72, W[i], 52, N[i], I[i], false, [this, v]() { fxs("lib_src", v); wait_lib(); src_pend = v; upd_src(); }); }
    size_o = btn(pg[2], 858, 72, 150, 52, "Any size", "\U000F0140", "btn", "tx", [this]() { sizes(); }, "", nullptr, M20);
  }
  O *pl = nullptr; S src_pend;
  void wait_lib() { save = 0; open_grid(pg[2], 372, 132, 636, 388, "select.demo_sky_effects_picture_library_choice", "library", -2); }
  void sizes() {
    if (drop) { lv_obj_delete(drop); drop = nullptr; return; }
    static const char *Z[4] = {"Any size", "16×16", "32×32", "64×64"};
    drop = box(pg[2], 828, 130, 180, 252, 16, "card", "vio");
    S cur = lib()[2];
    for (int i = 0; i < 4; i++) { S v = Z[i]; chip(drop, 8, 8 + i * 59, 160, 52, v, "", v == cur, [this, v]() { fxs("lib_size", v); wait_lib(); id(l_txt)(lv_obj_get_child(size_o, 1), v); lv_obj_delete_async(drop); drop = nullptr; }); }
  }
  void upd_src() {
    auto d = lib();
    static const char *V[3] = {"Folder", "Divoom gallery", "LaMetric icons"};
    if (src_pend == d[1]) src_pend = "";
    S s = src_pend.empty() ? d[1] : src_pend;
    for (int i = 0; i < 3; i++) mark(src[i], s == V[i]);
    id(l_sh)(size_o, s == "Divoom gallery");
    if (ok(d[2])) id(l_txt)(lv_obj_get_child(size_o, 1), d[2]);
    id(l_txt)(q_t, ok(d[0]) ? d[0] : S("Search: heart, cat, rain"));
    id(l_txt)(q_n, ok(d[3]) && ok(d[0]) ? d[3] + " pictures" : S());
  }
  bool make_big() {
    if (!g.ready || g.kind != "library" || g.sel < 0) return false;
    int row = g.sel / g.cols, part = row / g.rows;
    auto it = pix.find("g" + to_string(part));
    if (it == pix.end() || it->second.px.empty() || part >= (int) g.im.size() || lv_image_get_src(g.im[part]) == nullptr) return false;
    S s = it->second.url + "#" + to_string(g.sel);
    if (s == bigsig) return true;
    int W = it->second.d.header.w, H = it->second.d.header.h, x0 = (g.sel % g.cols) * 161 + 36, y0 = (row % g.rows) * 126 + 8;
    if (x0 + 80 > W || y0 + 80 > H) return false;
    std::vector<uint8_t> n(240 * 240 * 2);
    const uint16_t *p = (const uint16_t *) it->second.px.data(); uint16_t *o = (uint16_t *) n.data();
    for (int y = 0; y < 240; y++) for (int x = 0; x < 240; x++) o[y * 240 + x] = p[(y0 + y / 3) * W + x0 + x / 3];
    bigpx.swap(n); raw(bigd, bigpx, 240, 240); bigsig = s;
    return true;
  }
  void left_pictures() {
    auto d = lib();
    bool b = make_big();
    S nm = g.ready && g.sel >= 0 && g.sel < (int) g.names.size() ? cut(g.names[g.sel], '~')[0] : S();
    bool an = !nm.empty() && g.names[g.sel].find("~1") != S::npos, mine = d[1] == "Folder", o = on();
    S s = nm + (b ? bigsig : S("-")) + to_string(save) + (o ? "1" : "0") + d[1] + (an ? (av()[0] == "#lib:" + nm && app_pic("#lib:" + nm) ? id(ts_x_av).state : S("a")) : "") + (an && av_ms && age(av_ms) > 12000 ? "x" : "");
    if (s == sig_left) return;
    sig_left = s;
    lv_obj_clean(pl);
    if (nm.empty()) {
      O *q = box(pl, 48, 12, 240, 240, 12, "btn");
      lbl(q, 0, 96, 240, M48, "t3", "\U000F02E9", 1);
      lbl(pl, 18, 256, 300, R24, "tx", "Choose a picture");
      lbl(pl, 18, 288, 300, R14, "sx2", "It appears here first.");
      bright_row(pl, 317);
      return;
    }
    O *q0 = box(pl, 48, 12, 240, 240, 12, "");
    lv_obj_set_style_bg_opa(q0, LV_OPA_COVER, LV_PART_MAIN); id(l_col)(q0, 0, 0x28231F);
    const bool mov = an && av()[0] == "#lib:" + nm && app_pic("#lib:" + nm);
    if (mov) show_av(q0, 240, 240, big);
    else {
      if (b) image(q0, 0, 0, &bigd);
      if (!b || (an && av_ms && age(av_ms) < 12000)) prep(q0, 240, 240, "Preparing preview…");
    }
    run_lbl(pl, 18, 256, 300, R24, "tx", nm);
    bright_row(pl, 317);
    lbl(pl, 18, 288, 300, R14, "sx2", (mine ? S("My pictures") : S(d[1] == "Divoom gallery" ? "Divoom" : "LaMetric")) + (an ? " · animated" : " · still"));
    if (o) btn(pl, 18, 360, 300, 56, "Show on SKY", "\U000F040A", "vio", "black", [this]() { sky("lib_show"); toast("Sent to the SKY"); }, "", R20);
    else btn(pl, 18, 360, 300, 56, "Switch on the SKY", "\U000F0425", "yel", "black", [this]() { sky("power", "1"); }, "", R20);
    if (mine || save == 2) btn(pl, 18, 425, 300, 56, "In My pictures", "\U000F012C", "acc2", "acc", nullptr, "acc");
    else if (save == 1) { O *q = box(pl, 18, 425, 300, 56, 16, "vio2"); pic(q, 78, 14, 28, 28, "spin", 0, ""); lbl(q, 120, 18, 160, R16, "vio", "Saving…"); }
    else btn(pl, 18, 425, 300, 56, save == 3 ? "Not saved · Try again" : "Save to My pictures", save == 3 ? "\U000F0450" : "\U000F024D", save == 3 ? "red2" : "btn", save == 3 ? "red" : "tx",
             [this]() { save = 1; save_ms = millis(); save_was = now()[7]; sky("lib_save"); refresh(); }, save == 3 ? "red" : "");
  }
  void cog() {
    sub = box(scr, 0, 0, 1024, 600, 0, "bg");
    btn(sub, 16, 12, 72, 56, "", "\U000F0141", "btn", "tx", [this]() { go(from > 2 ? 0 : from); }, "", nullptr, M36);
    lbl(sub, 104, 14, 500, R24, "tx", "SKY settings");
    lbl(sub, 104, 46, 500, R14, "sx2", "For the whole device");
    cont = box(sub, 0, 80, 1024, 520, 0, "");
  }
  void upd_cog() {
    if (page != 4 || !cont) return;
    auto n = now(); S md = main_()[2];
    S s = md + n[2] + n[3] + n[4];
    if (s == sig_cog) return;
    if (pressed(cont)) { ev_all = millis() | 1; return; }
    sig_cog = s;
    lv_obj_clean(cont);
    lbl(cont, 24, 12, 500, R16, "sx2", "What the SKY shows by itself");
    static const char *K[4] = {"manual", "auto", "schedule", "kiosk"}, *N[4] = {"Manual", "Auto", "Schedule", "Kiosk"},
                      *D[4] = {"Stays on one app", "Changes the app itself", "Follows its timetable", "One app, locked"},
                      *I[4] = {"\U000F0741", "\U000F006A", "\U000F00F0", "\U000F033E"};
    for (int i = 0; i < 4; i++) {
      bool a = md == K[i];
      O *b = box(cont, 16 + i * 250, 40, 242, 140, 18, a ? "vio2" : "card", a ? "vio" : "bd");
      lbl(b, 0, 18, 238, M36, a ? "vio" : "tx", I[i], 1); lbl(b, 8, 68, 222, R20, a ? "vio" : "tx", N[i], 1); lbl(b, 8, 100, 222, R14, "tx", D[i], 1);
      S v = K[i];
      id(l_tap)(b, [this, v]() { sky("mode", v); });
    }
    lbl(cont, 24, 200, 500, R16, "sx2", "SKY Effects");
    auto row = [this](int y, const char *ic, const char *t, const char *u) { O *b = box(cont, 16, y, 992, 84, 16, "card"); lbl(b, 12, 24, 56, M36, "vio", ic, 1); lbl(b, 84, 16, 400, R20, "tx", t); lbl(b, 84, 48, 400, R14, "sx2", u); return b; };
    O *b = row(228, "\U000F0379", "Output", "Auto picks what suits the effect");
    int k = 0;
    for (const char *o : {"Auto", "Stream", "sACN"}) { S v = o; chip(b, 638 + k++ * 114, 14, 106, 56, v, "", n[3] == v, [this, v]() { id(l_do)("script.demo_display_sky", {{"what", "set"}, {"entity", "select.demo_sky_effects_output"}, {"value", v}}); }); }
    b = row(320, "\U000F04C5", "Frames per second", "Lower it if effects stutter");
    if (!ok(n[4])) lbl(b, 500, 30, 476, R16, "sx2", "Available while an effect is on", 2);
    else {
    int f = std::max(1, atoi(n[4].c_str()));
    O *vl = lbl(b, 900, 30, 76, R20, "vio", to_string(f), 2);
    O *sl = id(l_slider)(b, 500, 32, 380, 20, 1, 30, "vio", [](int v) { id(l_do)("script.demo_display_sky", {{"what", "set"}, {"entity", "number.demo_sky_effects_frames_per_second"}, {"value", to_string(v)}}); });
    lv_slider_set_value(sl, f, LV_ANIM_OFF);
    id(l_ev)(sl, LV_EVENT_VALUE_CHANGED, [vl](lv_event_t *e) { lv_label_set_text_fmt(vl, "%d", (int) lv_slider_get_value((O *) lv_event_get_target(e))); });
    }
    b = row(412, "\U000F075A", "Music player", "Music and Level follow this player");
    run_lbl(b, 520, 30, 410, R20, "vio", ok(n[2]) ? n[2] : S("Choose"), 2);
    lbl(b, 940, 26, 40, M28, "tx", "\U000F0142", 1);
    id(l_tap)(b, []() { id(l_pick_req)("select.demo_sky_effects_music_player", "generic", "", -1); });
  }
  void place() { big.last = wide.last = mini.last = -1; }
  void refresh() { ev_all = millis() | 1; if (vis) update(); }
  void update() {
    ev_all = 0;
    upd_head(); upd_bri();
    if (page == 0) { upd_gallery(); left_effects(); }
    else if (page == 1) { upd_apps(); left_apps(); }
    else if (page == 2) { upd_src(); left_pictures(); }
    else if (page == 3) { if (tpl && run() == tpl) { tpl = 0; app = "Effects"; adj_ms = millis(); sig_adj = sig_act = ""; fxs("view", app); sig_adj_pic(); }
      if (fx && !tpl && run() == 0 && on() && millis() - adj_ms > 3000) { go(0); return; } upd_act(); upd_adjust(); }
    else upd_cog();
  }
  void event(int w) {
    uint32_t t = millis() | 1;
    if (w == 1) { S last = id(ts_x_last).state; parse_fx(); if (busy && fx && last != last_now) { busy = 0; } last_now = last; sig_left = sig_left + "?"; ev_all = t; }
    else if (w == 2) ev_ui = t;
    else if (w == 3) ev_grid = t;
    else if (w == 4) { if (busy && !fx) busy = 0; sig_left = ""; ev_all = t; if (vis && page == 3) app_pic(app); }
    else if (w == 6) { sig_apps = ""; ev_all = t; } 
    else ev_all = t;
  }
  S last_now;
  uint32_t age(uint32_t t) { int32_t d = (int32_t) (millis() - t); return d < 0 ? 0 : d; }   
  void tick() {
    vis = id(l_screen) == 1 && !id(l_night_on);
    bool here = id(l_screen) == 1;
    if (!here && was_here) {
      jobs.clear(); asked.clear(); 
      if (page > 2) go(from > 2 ? 0 : from);
    }
    if (here && !was_here) ev_all = millis() | 1;
    was_here = here;
    if (vis) pump();
    else if (id(xl_idle)) {
      if (!job && jobs.empty()) {
        if (grp.empty() && !items.empty()) pick_group();
        auto t = tiles.find(grp);
        if (t != tiles.end()) fetch("t" + grp, t->second);
        if (jobs.empty() && run() > 0) strip(run());
      }
      pump();
    }
    if (pend) {
      if (run() == pend) { toast("Now on the SKY"); int p = pend; pend = 0; if (sel == p) sel = 0; dirty = millis() | 1; fx = true; refresh(); }
      else if (age(pend_ms) > 10000) { fail = sel == pend; pend = 0; refresh(); }
    }
    if (!apend.empty()) {
      if (run_app() == apend) { toast("Now on the SKY"); apend = ""; refresh(); }
      else if (age(apend_ms) > 10000) { afail = true; apend = ""; refresh(); }
    }
    if (save == 1) {
      if (now()[7] != save_was) { save = 2; toast("Saved to My pictures"); refresh(); }
      else if (age(save_ms) > 15000) { save = 3; refresh(); }
    }
    if (toast_ms && age(toast_ms) > 2800) { toast_ms = 0; if (toast_o) { lv_obj_delete(toast_o); toast_o = nullptr; } }
    if (undo_ms && age(undo_ms) > 3000) { undo_ms = 0; if (undo_t) id(l_txt)(undo_t, "Undo all"); }
    if (busy && age(busy) > 9000) busy = 0;
    if (dirty && age(dirty) > 900) { dirty = 0; if (tpl && page == 3) fxs("tpl_now", to_string(tpl)); else fxs(fx ? "now" : "app"); if (g.wait >= 0) g.wait = -1; }
    if (!vis) return;
    if (ev_grid && age(ev_grid) > 80) { ev_grid = 0; got_grid(); }
    if (g.box && !g.ready && age(g.ms) > (g.page == -2 ? 28000 : 20000)) ask_grid();
    if (ev_ui && age(ev_ui) > 50) { ev_ui = 0; if (page == 3) upd_adjust(); else if (page == 1) ev_all = millis() | 1; }
    if (ev_all && age(ev_all) > 50) update();
    need();
    if (av_ms && age(av_ms) > 12000 && age(av_ms) < 12300) { sig_left = ""; ev_all = millis() | 1; if (page == 3 && !fx && !app_pic(app)) sig_adj_pic(); }
    if (page == 3) upd_note();
    if (!id(l_ov).empty()) return;              
    for (Live *l : {&big, &wide, &mini}) play(*l);
    play_film();
    for (auto o : anims) if (lv_obj_is_visible(o)) lv_obj_invalidate(o);
  }
  void build() {
    R14 = id(r14)->get_lv_font(); R16 = id(r16)->get_lv_font(); R20 = id(r20)->get_lv_font(); R24 = id(r24)->get_lv_font();
    M20 = id(m20)->get_lv_font(); M28 = id(m28)->get_lv_font(); M36 = id(m36)->get_lv_font(); M48 = id(m48)->get_lv_font();
    auto &O_ = id(l_o);
    bool shown_ = !lv_obj_has_flag(O_["sky"], LV_OBJ_FLAG_HIDDEN);
    id(l_sh)(O_["sky"], false);
    scr = box(id(page_main)->obj, 0, 0, 1024, 600, 0, "bg");
    lv_obj_add_flag(scr, LV_OBJ_FLAG_CLICKABLE);
    id(l_sh)(scr, shown_);
    O_["sky"] = scr;
    id(l_ev)(scr, LV_EVENT_GESTURE, [this](lv_event_t *) {
      lv_indev_t *in = lv_indev_active();
      if (in && lv_indev_get_gesture_dir(in) == LV_DIR_RIGHT) { if (page > 2) go(from > 2 ? 0 : from); else id(l_go)(0); }
    });
    head();
    for (int i = 0; i < 3; i++) { pg[i] = box(scr, 0, 80, 1024, 520, 0, ""); id(l_sh)(pg[i], i == 0); }
    build_gallery(); build_apps(); build_pictures();
    parse_fx();
    id(l_build_ui) = []() {};
    id(l_build_strip) = []() {};
    id(l_sum_done) = []() {};
    id(l_lib_search) = [this](const S &q) {
      S t = q;
      while (!t.empty() && t.back() == ' ') t.pop_back();
      while (!t.empty() && t.front() == ' ') t.erase(0, 1);
      if (t.empty()) return;
      id(l_lib_q) = t;
      id(l_close)();
      if (page != 2) go(2);
      fxs("lib_search", t); wait_lib(); id(l_txt)(q_t, t); id(l_txt)(q_n, "");
    };
    auto was = id(l_pick_req);
    id(l_pick_req) = [this, was](const S &e, const S &k, const S &f, int p) {
      if (k == "library") { id(l_close)(); go(2); } else was(e, k, f, p);
    };
    ev_all = millis() | 1;
  }
} sky;
sky.build();
id(x_event) = [](int w) { sky.event(w); };
id(x_tick) = []() { sky.tick(); };
id(x_done) = [](bool good, const lv_image_dsc_t *d) { sky.loaded(good, d); };
}
});
every(1000, []() {
{
if (!id(l_built) || id(l_bat_built)) return;
auto &O = id(l_o);
if (O.find("home") == O.end()) return;
id(l_bat_built) = true;
lv_obj_t *b = id(l_box)(O["home"], 234, 18, 92, 36, 18, "", "");
O["bat_ic"] = id(l_lbl)(b, 0, 4, 30, id(m28)->get_lv_font(), "t3", "\U000F0091", 1);
O["bat_t"] = id(l_lbl)(b, 32, 9, 60, id(r16)->get_lv_font(), "t3", "--", 0);
lv_obj_t *ta = id(l_box)(O["home"], 230, 6, 98, 76, 16, "", "");
id(l_set)(ta, 0, "btn2");
lv_obj_move_to_index(ta, 0);   
lv_obj_add_flag(ta, LV_OBJ_FLAG_GESTURE_BUBBLE);
id(l_tap)(ta, []() { id(l_open)("display"); });
lv_obj_set_style_bg_opa(ta, LV_OPA_COVER, LV_PART_MAIN | LV_STATE_PRESSED);
const lv_font_t *R16 = id(r16)->get_lv_font(), *R20 = id(r20)->get_lv_font(), *R14 = id(r14)->get_lv_font();
lv_obj_t *c = id(l_panel)("display", "Display", "\U000F00E0", 640, 530);
id(l_lbl)(c, 32, 6, 300, R16, "t2", "Brightness", 0);
O["bl_val"] = id(l_lbl)(c, 448, 4, 160, R20, "tx", "", 2);
O["bl_sl"] = id(l_slider)(c, 40, 44, 560, 52, 5, 100, "vio", [](int v) {
  id(l_bl_manual) = v; id(l_bl_auto) = false; id(l_bl_upd)();
});
id(l_ev)(O["bl_sl"], LV_EVENT_VALUE_CHANGED, [](lv_event_t *e) {
  int v = lv_slider_get_value((lv_obj_t *) lv_event_get_target(e));
  id(l_bl_manual) = v;
  if (id(l_bl_auto)) { id(l_bl_auto) = false; id(l_bl_upd)(); }
  id(l_txt)(id(l_o)["bl_val"], str_sprintf("%d %%", v));
});
id(l_lbl)(c, 32, 128, 400, R20, "tx", "Automatic", 0);
id(l_lbl)(c, 32, 158, 440, R14, "t3", "Daytime 90 %, evening 55 %, night 25 %; brighter after a touch", 0);
lv_obj_t *sw = id(l_box)(c, 512, 124, 96, 52, 26, "btn2", "");
O["bl_sw"] = sw;
O["bl_knob"] = id(l_box)(sw, 4, 4, 44, 44, 22, "knob", "");
id(l_tap)(sw, []() { id(l_bl_auto) = !id(l_bl_auto); id(l_bl_upd)(); });
id(l_box)(c, 32, 204, 576, 1, 0, "bd", "");
id(l_lbl)(c, 32, 220, 0, R16, "t2", "Battery", 0);
id(l_lbl)(c, 220, 222, 110, R14, "t2", "Level", 2);
id(l_lbl)(c, 340, 222, 110, R14, "t2", "Voltage", 2);
id(l_lbl)(c, 498, 222, 110, R14, "t2", "Rate", 2);
id(l_lbl)(c, 32, 250, 0, R20, "acc", "MAX17048", 0);
id(l_lbl)(c, 32, 276, 0, R14, "t2", "Fuel gauge on the cell", 0);
O["bc_gl"] = id(l_lbl)(c, 220, 252, 110, R20, "tx", "--", 2);
O["bc_gv"] = id(l_lbl)(c, 340, 252, 110, R20, "tx", "--", 2);
O["bc_gr"] = id(l_lbl)(c, 498, 252, 110, R20, "tx", "--", 2);
id(l_lbl)(c, 32, 306, 0, R20, "tx", "Board ADC", 0);
id(l_lbl)(c, 32, 332, 0, R14, "t2", "Display BAT input (GPIO20)", 0);
O["bc_al"] = id(l_lbl)(c, 220, 308, 110, R20, "tx", "--", 2);
O["bc_av"] = id(l_lbl)(c, 340, 308, 110, R20, "tx", "--", 2);
id(l_lbl)(c, 498, 308, 110, R20, "tx", "\u2013", 2);
O["bc_st"] = id(l_box)(c, 32, 360, 576, 52, 26, "card2", "");
O["bc_si"] = id(l_lbl)(O["bc_st"], 14, 11, 32, id(m28)->get_lv_font(), "tx", "\U000F0091", 1);
O["bc_stt"] = id(l_lbl)(O["bc_st"], 54, 14, 500, R20, "tx", "", 0);
id(l_lbl)(c, 32, 428, 576, R14, "t2", "Power in / out is seen from the jump of the cell voltage and the charge rate.", 0);
id(l_bl_upd) = []() {
  auto &O = id(l_o);
  bool a = id(l_bl_auto);
  id(l_set)(O["bl_sw"], 0, a ? "vio" : "btn2");
  lv_obj_set_x(O["bl_knob"], a ? 48 : 4);
  int v = a ? (int) lroundf(id(l_bl_target)) : (int) lroundf(id(l_bl_manual));
  if (!lv_obj_has_state(O["bl_sl"], LV_STATE_PRESSED)) lv_slider_set_value(O["bl_sl"], std::max(5, std::min(100, v)), LV_ANIM_OFF);
  id(l_txt)(O["bl_val"], a ? str_sprintf("Auto %d %%", v) : str_sprintf("%d %%", v));
};
id(l_on_open)["display"] = []() { id(l_bl_upd)(); id(l_upd_bat).execute(); };
id(l_upd_bat).execute();
}
});
every(100, []() {
{
struct Status {
  typedef lv_obj_t O_;
  typedef std::string S;
  O_ *bub = nullptr, *ba[2] = {}, *bi[2] = {}, *bt[2] = {}, *lay = nullptr, *win[2] = {}, *lin[2] = {};
  O_ *sl = nullptr, *sv = nullptr, *sw = nullptr, *kn = nullptr, *pm[2] = {};
  O_ *hp = nullptr, *dial = nullptr, *ht = nullptr, *hs = nullptr, *hi = nullptr, *hw = nullptr, *hx = nullptr, *hc[5] = {}, *hv[4] = {}, *hd = nullptr;
  int open = -1, tock = 0;
  float want = -1; uint32_t want_ms = 0; bool drag = false;
  std::map<S, int> moved;
  const lv_font_t *R14, *R16, *R20, *R24, *M20, *M28, *M36;
  O_ *box(O_ *p, int x, int y, int w, int h, int r, const char *bg = "", const char *bd = "") { return id(l_box)(p, x, y, w, h, r, bg, bd); }
  O_ *txt(O_ *p, int x, int yc, int w, const lv_font_t *f, const char *role, const char *t, int al = 0) {
    O_ *l = id(l_lbl)(p, al == 1 ? x - w / 2 : (al == 2 ? x - w : x), yc - (int) lv_font_get_line_height(f) / 2, w, f, role, t, al);
    if (w > 0) lv_obj_set_height(l, lv_font_get_line_height(f));
    return l;
  }
  O_ *btn(O_ *p, int x, int y, int w, int h, const char *g, const char *t, std::function<void()> f, int r = 20) {
    O_ *b = box(p, x, y, w, h, r, "btn", "btn");
    lv_obj_set_flex_flow(b, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(b, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(b, 8, LV_PART_MAIN);
    lv_obj_set_style_border_width(b, 2, LV_PART_MAIN);
    if (g[0]) id(l_lbl)(b, 0, 0, 0, M28, "tx", g, 0);
    if (t[0]) id(l_lbl)(b, 0, 0, 0, R16, "tx", t, 0);
    id(l_tap)(b, f);
    return b;
  }
  void act(O_ *b, bool a) { id(l_set)(b, 0, a ? "yel2" : "btn"); id(l_set)(b, 2, a ? "yel" : "btn"); }
  void bubble() {
    const bool dark = id(sb_look) % 10 == 1, val = id(sb_look) >= 10;
    bub = box(lv_layer_top(), 876, 12, 132, 56, 28, dark ? "tx" : "card", dark ? "tx" : "tx");
    lv_obj_set_style_border_width(bub, 2, LV_PART_MAIN);
    const char *fg = dark ? "card" : "tx";
    box(bub, 63, 12, 2, 28, 1, dark ? "t2" : "bd");
    for (int i = 0; i < 2; i++) {
      O_ *a = box(bub, i * 66 - 2 + (i ? 1 : 0), -2, 66, 56, 28);
      ba[i] = a;
      bi[i] = id(l_lbl)(a, i ? 0 : 3, val ? 5 : 14, 64, M28, fg, i ? "\U000F0079" : "\U000F00E0", 1);
      bt[i] = id(l_lbl)(a, i ? 0 : 3, 34, 64, id(sb_r14)->get_lv_font(), fg, "", 1);
      id(l_sh)(bt[i], val);
      lv_obj_set_ext_click_area(a, 8);
      id(l_tap)(a, [this, i]() { show(open == i ? -1 : i); });
    }
  }
  void paint() {
    const bool dark = id(sb_look) % 10 == 1;
    const int v = (int) lroundf(id(l_bl_auto) ? id(l_bl_target) : id(l_bl_manual));
    const char *sun = v < 35 ? "\U000F00DE" : "\U000F00E0";
    id(l_txt)(bi[0], S(sun));
    id(l_txt)(bt[0], str_sprintf("%d%%", v));
    auto &O = id(l_o);
    const S g = lv_label_get_text(O["bat_ic"]);
    id(l_txt)(bi[1], g);
    id(l_txt)(bt[1], S(lv_label_get_text(O["bat_t"])));
    const float p = id(bat_pct).state;
    const char *c = g == "\U000F0084" ? "acc" : (g == "\U000F06A5" ? "blue" : (!std::isnan(p) && p < 15 ? "red" : (dark ? "card" : "tx")));
    if (dark && c[0] != 'c') c = g == "\U000F0084" ? "acc2" : (g == "\U000F06A5" ? "blue2" : "red2");
    id(l_set)(bi[1], 1, c); id(l_set)(bt[1], 1, c);
  }
  void show(int w) {
    if (open == w) return;
    open = w;
    id(l_sh)(lay, w >= 0);
    for (int i = 0; i < 2; i++) id(l_sh)(win[i], i == w);
    if (w >= 0) { lv_obj_move_foreground(lay); lv_obj_move_foreground(bub); id(l_upd_bat).execute(); fill(); }
    lv_display_trigger_activity(NULL);         
  }
  void windows() {
    lay = box(lv_layer_top(), 0, 0, 1024, 600, 0);
    lv_obj_add_flag(lay, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_remove_flag(lay, LV_OBJ_FLAG_GESTURE_BUBBLE);
    id(l_ev)(lay, LV_EVENT_CLICKED, [this](lv_event_t *e) { if (lv_event_get_target(e) == lv_event_get_current_target(e)) show(-1); });
    id(l_sh)(lay, false);
    static const int H[2] = {244, 372};
    for (int i = 0; i < 2; i++) {
      O_ *c = win[i] = box(lay, 536, 80, 472, H[i], 24, "card", "tx");
      lv_obj_set_style_border_width(c, 2, LV_PART_MAIN);
      lv_obj_add_flag(c, LV_OBJ_FLAG_CLICKABLE);
      O_ *t = lin[i] = box(c, 24, H[i] - 14, 420, 4, 2, "tx");
      lv_obj_set_style_bg_opa(t, 77, LV_PART_MAIN);
    }
    O_ *c = win[0];
    txt(c, 24, 36, 40, M28, "tx", "\U000F00E0", 1 - 1);
    txt(c, 64, 36, 260, R20, "tx", "Display brightness");
    sv = txt(c, 444, 36, 120, R20, "tx", "", 2);
    sl = id(l_slider)(c, 34, 72, 400, 52, 5, 100, "vio", [this](int v) { id(l_bl_manual) = v; id(l_bl_auto) = false; fill(); });
    id(l_ev)(sl, LV_EVENT_VALUE_CHANGED, [this](lv_event_t *e) { id(l_bl_manual) = lv_slider_get_value((O_ *) lv_event_get_target(e)); id(l_bl_auto) = false; fill(); });
    txt(c, 24, 166, 200, R20, "tx", "Automatic");
    txt(c, 24, 194, 320, R14, "tx", "Day 90 %, evening 55 %, night 25 %");
    sw = box(c, 348, 150, 96, 52, 26, "btn2");
    kn = box(sw, 4, 4, 44, 44, 22, "knob");
    lv_obj_set_ext_click_area(sw, 6);
    id(l_tap)(sw, [this]() { id(l_bl_auto) = !id(l_bl_auto); fill(); });
    c = win[1];
    auto &O = id(l_o);
    hi = txt(c, 24, 36, 40, M28, "tx", "\U000F0079");
    txt(c, 64, 36, 200, R20, "tx", "Battery");
    O["sb_pct"] = txt(c, 444, 36, 120, R24, "tx", "--", 2);
    O_ *q = lv_obj_get_parent(O["bc_stt"]);
    lv_obj_set_parent(q, c); lv_obj_set_pos(q, 22, 68); lv_obj_set_width(q, 424);
    for (int k = 0; k < 3; k++) txt(c, 256 + k * 94, 148, 90, R14, "tx", k == 0 ? "Level" : (k == 1 ? "Voltage" : "Rate"), 2);
    static const char *const N[2][2] = {{"MAX17048", "Fuel gauge on the cell"}, {"Board ADC", "Display BAT input"}};
    static const char *const K[2][3] = {{"bc_gl", "bc_gv", "bc_gr"}, {"bc_al", "bc_av", ""}};
    for (int r = 0; r < 2; r++) {
      const int y = 180 + r * 60;
      txt(c, 24, y, 160, R20, "tx", N[r][0]);
      txt(c, 24, y + 24, 170, R14, "tx", N[r][1]);
      for (int k = 0; k < 3; k++) {
        if (!K[r][k][0]) { txt(c, 256 + k * 94, y, 90, R20, "tx", "\u2013", 2); continue; }
        O_ *l = O[K[r][k]];
        lv_obj_set_parent(l, c); lv_obj_set_width(l, 100);
        lv_obj_set_pos(l, 256 + k * 94 - 100, y - (int) lv_font_get_line_height(R20) / 2);
      }
    }
    O_ *n = txt(c, 24, 0, 424, R14, "tx", "Power in / out is seen from the jump of the cell voltage and the charge rate.");
    lv_obj_set_pos(n, 24, 300); lv_obj_set_height(n, 40); lv_label_set_long_mode(n, LV_LABEL_LONG_WRAP);
  }
  void fill() {
    const bool a = id(l_bl_auto);
    const int v = (int) lroundf(a ? id(l_bl_target) : id(l_bl_manual));
    id(l_set)(sw, 0, a ? "vio" : "btn2");
    lv_obj_set_x(kn, a ? 48 : 4);
    if (!lv_obj_has_state(sl, LV_STATE_PRESSED)) lv_slider_set_value(sl, std::max(5, std::min(100, v)), LV_ANIM_OFF);
    id(l_txt)(sv, str_sprintf(a ? "Auto %d %%" : "%d %%", v));
    { S t = lv_label_get_text(id(l_o)["bat_t"]); size_t q = t.find('%'); if (q != S::npos && q > 0 && t[q - 1] != ' ') t.insert(q, " "); id(l_txt)(id(l_o)["sb_pct"], t); }
    id(l_txt)(hi, S(lv_label_get_text(id(l_o)["bat_ic"])));
  }
  void clear_corner(const S &n) {
    auto it = id(l_ovs).find(n);
    if (it == id(l_ovs).end()) return;
    O_ *c = it->second[1];
    lv_obj_update_layout(c);
    const int cx = lv_obj_get_x(c), cy = lv_obj_get_y(c);
    struct B { O_ *o; int x, w, y, to; };
    std::vector<B> L;
    for (uint32_t i = 0; i < lv_obj_get_child_count(c); i++) {
      O_ *b = lv_obj_get_child(c, i);
      if (lv_obj_has_flag(b, LV_OBJ_FLAG_HIDDEN)) continue;
      const int x = cx + lv_obj_get_x(b), y = cy + lv_obj_get_y(b), w = lv_obj_get_width(b), h = lv_obj_get_height(b);
      if (y > 80 || y + h > 140 || w > 200 || x < 480) continue;
      L.push_back({b, x, w, y, x});
    }
    std::sort(L.begin(), L.end(), [](const B &a, const B &b) { return a.x + a.w > b.x + b.w; });
    int lim = 864;
    for (auto &b : L) {
      if (b.x + b.w > lim) b.to = lim - b.w;
      lim = std::min(lim, b.to - 12);
      if (b.to != b.x) lv_obj_set_x(b.o, lv_obj_get_x_aligned(b.o) + b.to - b.x);
    }
  }
  bool build() {
    if (!id(l_built) || !id(l_bat_built)) return false;
    R14 = id(r14)->get_lv_font(); R16 = id(r16)->get_lv_font(); R20 = id(r20)->get_lv_font(); R24 = id(r24)->get_lv_font();
    M20 = id(m20)->get_lv_font(); M28 = id(m28)->get_lv_font(); M36 = id(m36)->get_lv_font();
    windows();
    bubble();
    return true;
  }
  void frame() {
    auto &w = id(l_ovs)["heat"];
    O_ *card = w[1], *old = w[3], *x = lv_obj_get_parent(old);
    lv_obj_add_flag(old, LV_OBJ_FLAG_HIDDEN);
    lv_obj_set_style_border_width(x, 2, LV_PART_MAIN); id(l_set)(x, 2, "tx");
    O_ *l = lv_obj_get_child(x, 1); lv_obj_set_pos(l, -2, 11);
    O_ *t = box(card, 24, 566, 948, 4, 2, "tx"), *f = box(t, 0, 0, 948, 4, 2, "tx");
    lv_obj_set_style_bg_opa(t, 26, LV_PART_MAIN); lv_obj_set_style_bg_opa(f, 77, LV_PART_MAIN);
    id(li_line)["heat"] = {f, t, nullptr};
  }
  S was; bool vis = true;
  void tick() {
    const bool v = !id(l_night_on) && !id(l_rest_on);
    if (v != vis) { vis = v; id(l_sh)(bub, v); if (!v) show(-1); }
    if (!v) return;
    if (id(l_ov) != was) {
      was = id(l_ov);
      if (!was.empty()) clear_corner(was);
      if (open >= 0) lv_obj_move_foreground(lay);
      lv_obj_move_foreground(bub);
    }
    if (tock++ % 5 == 0) { paint(); if (!was.empty()) clear_corner(was); }
    if (open >= 0) {
      const uint32_t q = lv_display_get_inactive_time(NULL);
      if (open == 0 && tock % 5 == 0) fill();
      lv_obj_set_width(lin[open], std::max(1, (int) (420 - std::min<uint32_t>(q, 10000) * 420 / 10000)));
      if (q > 10000) show(-1);
    }
  }
};
static Status *s = nullptr;
if (s == nullptr) {
  static Status t;
  if (t.build()) s = &t;
  return;
}
s->tick();
}
});
every(1000, []() {
{
static bool done = false;
if (done) return;
lv_indev_t *in = lv_indev_get_next(nullptr);
if (in == nullptr) return;
done = true;
lv_indev_add_event_cb(in, [](lv_event_t *e) {
  (void) e;
  const lv_style_selector_t P = (lv_style_selector_t) LV_PART_MAIN | (lv_style_selector_t) LV_STATE_PRESSED;
  lv_obj_t *o = lv_indev_get_active_obj();
  if (o == nullptr || !lv_obj_has_style_prop(o, P, LV_STYLE_BG_OPA)) return;
  if (lv_obj_get_width(o) * lv_obj_get_height(o) > 1024 * 600 / 3) return;
  static const lv_style_prop_t PR[] = {LV_STYLE_RECOLOR_OPA, LV_STYLE_BG_OPA, 0};
  static lv_style_transition_dsc_t back, now_;
  static bool ready = false;
  if (!ready) {
    ready = true;
    lv_style_transition_dsc_init(&back, PR, lv_anim_path_linear, 90, 120, nullptr);
    lv_style_transition_dsc_init(&now_, PR, lv_anim_path_linear, 0, 0, nullptr);
  }
  const bool dark = id(l_dark);
  if (lv_obj_has_flag(o, LV_OBJ_FLAG_USER_4) || lv_obj_get_style_bg_opa(o, LV_PART_MAIN) < 40) {
    lv_obj_add_flag(o, LV_OBJ_FLAG_USER_4);
    if (lv_obj_get_style_radius(o, LV_PART_MAIN) == 0) lv_obj_set_style_radius(o, 14, P);
    lv_obj_set_style_bg_color(o, lv_color_hex(dark ? 0xFFFFFF : 0x000000), P);
    lv_obj_set_style_bg_opa(o, dark ? 46 : 32, P);
  } else {
    const uint8_t l = lv_color_luminance(lv_obj_get_style_bg_color(o, LV_PART_MAIN));
    const bool light = l > 90;
    lv_obj_set_style_bg_opa(o, LV_OPA_COVER, P);
    lv_obj_set_style_recolor(o, lv_color_hex(light ? 0x000000 : 0xFFFFFF), P);
    lv_obj_set_style_recolor_opa(o, light ? (l > 190 ? 42 : 72) : 48, P);
  }
  lv_obj_set_style_transition(o, &back, LV_PART_MAIN);
  lv_obj_set_style_transition(o, &now_, P);
}, LV_EVENT_PRESSED, nullptr);
}
});
}
