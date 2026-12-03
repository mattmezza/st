/* See LICENSE file for copyright and license details. */
#ifndef ST_CONFIG_H
#define ST_CONFIG_H

#include <wchar.h>

enum {
	defaultcs = 256,
	defaultrcs,
	defaultfg,
	defaultbg,
	PALETTE_SIZE
};

typedef struct {
	int cols, rows, tabspaces;
	int allowaltscreen, boxdraw, boxdraw_bold, boxdraw_braille;
	char shell[1024], scroll[1024], utmp[1024], stty_args[1024], termname[128];
	int image_file_limit, image_disk_limit, image_ram_limit, total_ram_limit;
	int placement_limit, animation_min_delay;
	double excess_tolerance;
} StartupConfig;

enum LinkGesture { LINK_CLICK, LINK_ALT_CLICK, LINK_GESTURES };

typedef struct {
	char command[LINK_GESTURES][1024];
	unsigned int configured;
} LinkActions;

typedef struct {
	char suffix[32];
	LinkActions actions;
} LinkFileRule;

typedef struct {
	StartupConfig startup;
	LinkActions links, weblinks, filelinks;
	LinkFileRule linkfiles[32];
	int linkfilecount;
	char font[1024], colors[PALETTE_SIZE][64], xdndescchar[128];
	wchar_t worddelimiters[128];
	int borderpx, anysize_halign, anysize_valign;
	int cursorstyle, cursorthickness, stcursor, blinktimeout, bellvolume;
	int mouseshape, mousefg, mousebg, defaultattr;
	int allowwindowops, quitonctrlw, doubleclicktimeout, tripleclicktimeout, su_timeout;
	double cwscale, chscale, minlatency, maxlatency;
} Config;

extern Config config;
extern const Config configdefaults;

int configset(Config *, const char *, const char *, const char *);
int configvalid(const Config *);
void configinit(void);
int configchanged(void);
int configread(Config *);
void configerror(const char *);
const char *configlink(enum LinkGesture, int, const char *);
int configlinkenabled(enum LinkGesture);

#endif
