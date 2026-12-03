# Patch inventory

The first commit imported an already patched tree from
[gh0stzk/st-terminal](https://github.com/gh0stzk/st-terminal), based on the
[graphics-with-patches branch of st-graphics](https://github.com/sergei-grechanik/st-graphics/tree/graphics-with-patches).
The inventory follows the running code. The diffs in [patches/](patches/) are
historical references for different upstream revisions. Their context changes
where patches overlap.

| Patch file | Status in this fork |
| --- | --- |
| [Kitty graphics](patches/st-kitty-graphics-20240922-a0274bc.diff) | Integrated. APC image commands, animation, and Unicode placeholders live in [graphics.c](graphics.c) and [st.c](st.c). This is a later version of the graphics code than the bundled diff. |
| [Scrollback](patches/st-scrollback-0.9.2.diff) | Integrated through the graphics fork's screen buffers in [st.c](st.c). Shift+Page Up and Shift+Page Down scroll by a page. |
| [Mouse scrollback](patches/st-scrollback-mouse-0.9.2.diff) | Superseded by the alternate-screen-aware variant below. |
| [Alternate-screen-aware mouse scrollback](patches/st-scrollback-mouse-altscreen-20220127-2c5edf2.diff) | Active. The wheel scrolls history on the primary screen when the app isn't capturing the mouse. The alternate screen uses the other entries in [keymap.h](keymap.h). |
| [Box drawing](patches/st-boxdraw_v2-0.8.5.diff) | Active, including bold box drawing. Braille rendering uses the font by default. See [boxdraw.c](boxdraw.c). |
| [Wide glyphs](patches/st-glyph-wide-support-boxdraw-20220411-ef05519.diff) | Integrated in the background and foreground rendering passes in [x.c](x.c). |
| [HarfBuzz ligatures](patches/st-ligatures-boxdraw-20241226-0.9.2.diff) | Active via [hb.c](hb.c) and the shaping calls in [x.c](x.c). Visible ligatures depend on the chosen font. |
| [Column redraw](patches/st-columnredraw-20241119-fb8569b.diff) | Equivalent behavior in [st.c](st.c). The allocated line width survives narrowing and is reused when the window grows again. |
| [Synchronized updates](patches/st-appsync-20200618-b27a383.diff) | Active. [st.c](st.c) handles DCS `=1s` and `=2s`, and [st.info](st.info) advertises them. The DCS parser consumes complete strings, including the capability probes sent at Neovim startup. |
| [Blinking cursor](patches/st-blinking_cursor-20230819-3a6d6d7.diff) | Implemented in [x.c](x.c). The default blink interval is zero. Set `[cursor] blink-ms` to enable blinking for blinking styles. |
| [Dynamic cursor color](patches/st-dynamic-cursor-color-0.9.diff) | Active. The focused cursor normally uses the colors of the cell under it. The configured cursor colors are also used in selection and reverse-video paths. |
| [Unfocused cursor](patches/st-unfocused-cursor-0.1.diff) | Active. The cursor is hidden when the window loses focus. |
| [Swap mouse](patches/st-swapmouse-0.8.4.diff) | Active. X11 uses the parent pointer when the application enables mouse reporting. |
| [Drag and drop](patches/st-drag-n-drop-0.9.2.diff) | Active. [x.c](x.c) handles XDND text and file URIs and escapes configured characters when pasting paths. |
| [Desktop entry](patches/st-desktopentry-0.8.5.diff) | Active via [st.desktop](st.desktop), the source install, and the Linux release. |
| [Xresources with signal reload](patches/st-xresources-signal-reloading-20220407-ef05519.diff) | Reworked. Xresources remain the fallback beneath INI settings and can be refreshed with SIGUSR1. INI saves reload automatically. Reload work runs in the event loop. |

Other inherited changes include Anysize pixel-level resizing and centering,
bold text without ANSI brightening, colored and styled underlines, and XTWINOPS
queries for cell and text-area dimensions. The original import omitted the Alpha
and External Pipe patches. Commit `1128d24` enabled **OSC 52** clipboard writes
through `allowwindowops`. The INI exposes that setting as `allow-window-ops`.
