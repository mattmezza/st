#!/bin/sh
# Run in a fresh Alpine 3.23 x86_64 container.
set -eu

tag=$1
output=$2
source_dir=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
jobs=$(getconf _NPROCESSORS_ONLN)

apk add --no-cache build-base binutils curl patch pkgconf xz ncurses python3 \
    libx11-dev libx11-static libxcb-static libxext-dev libxext-static libxft-dev \
    fontconfig-dev gperf meson harfbuzz-dev harfbuzz-static glib-static \
    gettext-static pcre2-static graphite2-static freetype-static expat-static \
    bzip2-dev bzip2-static brotli-static zlib-static libpng-dev libpng-static \
    libjpeg-turbo-dev libjpeg-turbo-static giflib-dev giflib-static libwebp-dev \
    libwebp-static

fetch_source() {
    url=$1
    file=${url##*/}
    curl -fsSL --retry 3 -o "$file" "$url"
    printf '%s  %s\n' "$2" "$file" | sha256sum -c -
    tar -xf "$file"
}

mkdir "$work/deps"
cd "$work/deps"
fetch_source https://www.x.org/releases/individual/lib/libXau-1.0.12.tar.xz \
    74d0e4dfa3d39ad8939e99bda37f5967aba528211076828464d2777d477fc0fb
fetch_source https://distfiles.alpinelinux.org/distfiles/v3.23/libeconf-0.8.3.tar.gz \
    c8855f08d64c06b57a5028a14eec6ddde5e35124f9718031d592b44d8e091f83
fetch_source https://distfiles.alpinelinux.org/distfiles/edge/fontconfig-2.18.4.tar.xz \
    95013637eff5f81d4871dd16cd098c273264c16d0f9f0b27cc43b81b2794bee3
fetch_source https://downloads.sourceforge.net/project/enlightenment/imlib2-src/1.13.0/imlib2-1.13.0.tar.xz \
    97d06c64f576de8a28b7e1ed78de0f7d11ec24db1823f1a0398b349515ff7216

(
    cd libXau-1.0.12
    ./configure --prefix=/usr/local --enable-static --disable-shared
    make -j "$jobs" install
)
meson setup libeconf-0.8.3/build libeconf-0.8.3 --prefix=/usr/local --libdir=lib \
    --default-library=static --buildtype=release --wrap-mode=nofallback
meson compile -C libeconf-0.8.3/build -j "$jobs"
meson install -C libeconf-0.8.3/build --no-rebuild
(
    cd fontconfig-2.18.4
    ./configure --prefix=/usr/local --sysconfdir=/etc --localstatedir=/var \
        --enable-static --disable-shared --disable-docs --disable-nls
    make -j "$jobs" install
)

# Imlib2 normally dlopens its codecs. Compile the selected upstream loaders
# into its archive so Kitty images work in the static executable.
(
    cd imlib2-1.13.0
    patch -p1 < "$source_dir/tools/imlib2-static-loaders.patch"
    ./configure --prefix=/usr/local --enable-static --disable-shared \
        --disable-progs --disable-filters --disable-text \
        --with-gif --with-jpeg --with-png --with-webp \
        --without-avif --without-heif --without-j2k --without-jxl \
        --without-ps --without-raw --without-svg --without-tiff --without-y4m \
        --without-bz2 --without-lzma --without-zlib --without-id3
    make -C src/lib -j "$jobs" install
    install -m 644 imlib2.pc /usr/local/lib/pkgconfig/

    loaders='ani argb bmp ff gif ico jpeg lbm png pnm qoi tga webp xbm xpm'
    module_dir=src/modules/loaders
    cflags=$(pkg-config --cflags libjpeg libpng libwebpdemux)
    mkdir builtin
    # XPM named colors normally come from Imlib2's installed data directory.
    sed -i 's@fopen(PACKAGE_DATA_DIR "/rgb.txt", "r")@fmemopen(st_xpm_rgb, sizeof(st_xpm_rgb), "r")@' \
        "$module_dir/loader_xpm.c"
    {
        printf '%s\n' 'static char st_xpm_rgb[] = {'
        od -An -v -tu1 data/rgb.txt | awk '{ for (i = 1; i <= NF; i++) printf "%s,", $i; print "" }'
        printf '%s\n' '};'
    } > builtin/xpm-rgb.h
    {
        printf '%s\n' '#include <stddef.h>' '#include <string.h>' '#include "Imlib2_Loader.h"'
        for loader in $loaders; do
            # Each upstream loader exports the same symbol. Give each a unique name.
            set --
            if [ "$loader" = xpm ]; then
                set -- -include builtin/xpm-rgb.h
            fi
            cc -O2 -DHAVE_CONFIG_H -Dloader="st_loader_$loader" -I. -Isrc/lib $cflags \
                "$@" -c "$module_dir/loader_$loader.c" -o "builtin/$loader.o"
            printf 'extern ImlibLoaderModule st_loader_%s;\n' "$loader"
        done
        printf '%s\n' 'ImlibLoaderModule *st_builtin_loader(const char *name)' '{'
        for loader in $loaders; do
            printf '    if (strcmp(name, "%s") == 0) return &st_loader_%s;\n' "$loader" "$loader"
        done
        printf '%s\n' '    return NULL;' '}'
    } > builtin/loaders.c
    for file in exif ldrs_util; do
        cc -O2 -DHAVE_CONFIG_H -I. -Isrc/lib $cflags -c "$module_dir/$file.c" -o "builtin/$file.o"
    done
    cc -O2 -Isrc/lib -c builtin/loaders.c -o builtin/builtins.o
    ar rcs /usr/local/lib/libImlib2.a builtin/*.o
)

mkdir "$work/st"
cd "$source_dir"
cp Makefile config.mk ./*.h ./*.c "$work/st/"
cd "$work/st"
libs=$(pkg-config --static --libs imlib2 xft xext x11-xcb xcb-shm \
    harfbuzz zlib libjpeg libpng libwebpdemux libwebpmux)
make -j "$jobs" VERSION="${tag#v}" \
    LIBS="-Wl,--start-group $libs -lgif -lstdc++ -lm -Wl,--end-group" \
    LDFLAGS="-static -Wl,-Map,st.map"
mkdir -p "$output"

asset=st-linux-x86_64
package=$work/package
mkdir -p "$package/bin" "$package/share/applications" "$package/share/man/man1" "$package/terminfo"
strip -o "$package/bin/st" st
readelf -hW "$package/bin/st" | grep -F 'Advanced Micro Devices X86-64'
readelf -lW "$package/bin/st" > "$work/program-headers"
readelf -dW "$package/bin/st" > "$work/dynamic-section"
if grep -Eq '[[:space:]]INTERP[[:space:]]' "$work/program-headers" ||
        grep -Fq '(NEEDED)' "$work/dynamic-section"; then
    printf '%s\n' 'Release binary has dynamic dependencies.' >&2
    exit 1
fi
test "$("$package/bin/st" -v 2>&1)" = "$package/bin/st ${tag#v}"
mkdir -p "$package/share/st"
cp "$source_dir/config.ini" "$package/share/st/"
cp "$source_dir/st.desktop" "$package/share/applications/"
sed "s/VERSION/${tag#v}/g" "$source_dir/st.1" > "$package/share/man/man1/st.1"
tic -x -o "$package/terminfo" "$source_dir/st.info"

tar -czf "$output/$asset.tar.gz" -C "$package" bin share terminfo
(cd "$output" && sha256sum "$asset.tar.gz" > "$asset.tar.gz.sha256")

relink=$work/$asset-relink
python3 "$source_dir/tools/release-sources.py" st.map "$relink"
mkdir "$relink/objects"
cp ./*.o "$relink/objects/"
cp "$work/deps/"*.tar.* "$source_dir/tools/imlib2-static-loaders.patch" "$relink/sources/"
cp "$source_dir/LICENSE" "$relink/"
cp "$source_dir/tools/relink.txt" "$relink/README.txt"
cc -dumpfullversion > "$relink/gcc-version"
tar -czf "$output/$asset-relink.tar.gz" -C "$work" "$asset-relink"
