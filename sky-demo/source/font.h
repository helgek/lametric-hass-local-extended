#pragma once
#include "lvgl.h"
#include "src/font/lv_font.h"
#include <cstdint>
struct Glyph { uint32_t cp; uint32_t off; int16_t adv, ox, oy, w, h; };
// 4 bit bitmap font, laid out as on the display
struct Font {
  lv_font_t f{};
  const Glyph *g; int n; const uint8_t *b;
  Font(const Glyph *g, int n, const uint8_t *b, int base, int height) : g(g), n(n), b(b) {
    f.dsc = this; f.line_height = height; f.base_line = height - base;
    f.get_glyph_dsc = dsc; f.get_glyph_bitmap = bmp; f.subpx = LV_FONT_SUBPX_NONE;
    f.underline_position = -1; f.underline_thickness = 1;
  }
  const lv_font_t *get_lv_font() const { return &f; }
  const Glyph *find(uint32_t c) const {
    int lo = 0, hi = n - 1;
    while (lo < hi) { int m = (lo + hi + 1) / 2; if (g[m].cp <= c) lo = m; else hi = m - 1; }
    return n && g[lo].cp == c ? &g[lo] : nullptr;
  }
  static bool dsc(const lv_font_t *f, lv_font_glyph_dsc_t *d, uint32_t c, uint32_t) {
    auto *s = (const Font *) f->dsc; auto *q = s->find(c);
    if (!q) return false;
    d->adv_w = q->adv; d->ofs_x = q->ox; d->ofs_y = f->line_height - q->h - q->oy - f->base_line;
    d->box_w = q->w; d->box_h = q->h; d->is_placeholder = 0; d->format = LV_FONT_GLYPH_FORMAT_A4; d->gid.index = c;
    return true;
  }
  static const void *bmp(lv_font_glyph_dsc_t *d, lv_draw_buf_t *o) {
    auto *s = (const Font *) d->resolved_font->dsc; auto *q = s->find(d->gid.index);
    if (!q) return nullptr;
    const uint8_t *in = s->b + q->off; uint8_t *p = o->data; const uint32_t st = lv_draw_buf_width_to_stride(q->w, LV_COLOR_FORMAT_A8);
    for (int y = 0, i = 0; y < q->h; y++, p += st) for (int x = 0; x < q->w; x++, i++) p[x] = (i & 1 ? in[i / 2] & 15 : in[i / 2] >> 4) * 17;
    return o;
  }
};
