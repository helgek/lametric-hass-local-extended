#!/bin/bash
# build.sh <emsdk> <lvgl> <out>: compiles LVGL 9.6.0 and the pages to ../site/ui.js and ui.wasm
set -e
H=$(cd "$(dirname "$0")" && pwd); source "$1/emsdk_env.sh" >/dev/null 2>&1; LV=$2; O=$3; mkdir -p $O/lv
FL="-O2 -ffile-prefix-map=$LV/= -ffile-prefix-map=$H/= -DLV_CONF_INCLUDE_SIMPLE -I$H -I$H/pages -I$LV"
find $LV/src -name '*.c' | while read f; do o=$O/lv/$(echo ${f#$LV/src/} | tr / _).o; [ $o -nt $H/lv_conf.h ] || echo "$f $o"; done | xargs -r -P 8 -L 1 sh -c 'emcc '"$FL"' -c $0 -o $1'
for f in $H/pages/fonts.cpp $H/pages/pages.cpp $H/main.cpp; do o=$O/$(basename $f).o; [ $o -nt $f -a $o -nt $H/shell.cpp -a $o -nt $H/shell.h ] || echo "$f $o"; done | xargs -r -P 4 -L 1 sh -c 'emcc '"$FL"' -std=c++20 -Wno-c99-designator -Wno-everything -c $0 -o $1'
em++ -O2 $O/*.o $O/lv/*.o -o $H/../site/ui.js -sMODULARIZE -sEXPORT_NAME=createUI -sALLOW_MEMORY_GROWTH -sSTACK_SIZE=1048576 -sENVIRONMENT=web \
  -sEXPORTED_FUNCTIONS=_main,_malloc,_free -sEXPORTED_RUNTIME_METHODS=ccall,HEAPU8,HEAPU16 -sFILESYSTEM=0
ls -l $H/../site
