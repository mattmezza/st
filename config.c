/* See LICENSE file for copyright and license details. */
#define _POSIX_C_SOURCE 200809L

#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>
#include <X11/cursorfont.h>

#include "config.h"

Config config;

const Config configdefaults = {
	.startup = {
		.cols = 80, .rows = 24, .tabspaces = 4, .allowaltscreen = 1,
		.shell = "/bin/sh", .stty_args = "stty raw pass8 nl -echo -iexten -cstopb 38400",
		.termname = "st-256color", .boxdraw = 1, .boxdraw_bold = 1,
		.image_file_limit = 20 * 1024 * 1024, .image_disk_limit = 300 * 1024 * 1024,
		.image_ram_limit = 100 * 1024 * 1024, .total_ram_limit = 300 * 1024 * 1024,
		.placement_limit = 4096, .animation_min_delay = 20, .excess_tolerance = 0.05,
	},
	.font = "Liberation Mono:pixelsize=15:antialias=true:autohint=true",
	/* ANSI palette adapted from zen.nvim's zen_dark theme. */
	.colors = {
		"#222222", "#B9A0A0", "#a0b9a0", "#b9b0a0",
		"#a0a0b9", "#b0a0b9", "#a0b0b0", "#b2b2b2",
		"#323232", "#b9a0a0", "#a0b9a0", "#b9b0a0",
		"#a0a0b9", "#b0a0b9", "#a0b0b0", "#d0d0d0",
		[defaultcs] = "#E0E0E0", [defaultrcs] = "#555555",
		[defaultfg] = "#E0E0E0", [defaultbg] = "#121212",
	},
	.xdndescchar = " !\"#$&'()*;<>?[\\]^`{|}~",
	.worddelimiters = L" ",
	.borderpx = 2, .anysize_halign = 50, .anysize_valign = 50,
	.cursorstyle = 1, .cursorthickness = 2, .stcursor = 0x2603,
	.mouseshape = XC_xterm, .mousefg = 7, .mousebg = 0, .defaultattr = 11,
	.allowwindowops = 1, .quitonctrlw = 1,
	.doubleclicktimeout = 300, .tripleclicktimeout = 600,
	.su_timeout = 200, .cwscale = 1, .chscale = 1, .minlatency = 2, .maxlatency = 33,
};

typedef struct {
	const char *section, *key;
	enum { INTEGER, NUMBER, BOOLEAN, TEXT, WIDE } type;
	size_t offset, size;
	double min, max;
} Setting;

#define VALUE(section, key, type, field, min, max) \
	{section, key, type, offsetof(Config, field), sizeof(config.field), min, max}
#define INT(section, key, field, min, max) VALUE(section, key, INTEGER, field, min, max)
#define NUM(section, key, field, min, max) VALUE(section, key, NUMBER, field, min, max)
#define BOOL(section, key, field) VALUE(section, key, BOOLEAN, field, 0, 1)
#define STR(section, key, field, required) VALUE(section, key, TEXT, field, required, 0)
#define MIB (1024 * 1024)

static const Setting settings[] = {
	STR("theme", "font", font, 1),
	INT("theme", "font-mismatch-color", defaultattr, 0, 255),
	NUM("theme", "cell-width-scale", cwscale, 0.5, 3),
	NUM("theme", "cell-height-scale", chscale, 0.5, 3),
	INT("window", "columns", startup.cols, 1, 500),
	INT("window", "rows", startup.rows, 1, 250),
	INT("window", "padding", borderpx, 0, 128),
	INT("window", "horizontal-align", anysize_halign, 0, 100),
	INT("window", "vertical-align", anysize_valign, 0, 100),
	INT("cursor", "style", cursorstyle, 0, 8),
	INT("cursor", "thickness", cursorthickness, 1, 32),
	INT("cursor", "glyph", stcursor, 32, 0x10ffff),
	INT("cursor", "blink-ms", blinktimeout, 0, 60000),
	INT("mouse", "shape", mouseshape, 0, XC_num_glyphs - 2),
	INT("mouse", "foreground", mousefg, 0, 255),
	INT("mouse", "background", mousebg, 0, 255),
	INT("mouse", "double-click-ms", doubleclicktimeout, 1, 5000),
	INT("mouse", "triple-click-ms", tripleclicktimeout, 1, 5000),
	VALUE("mouse", "word-delimiters", WIDE, worddelimiters, 0, 0),
	STR("mouse", "drop-escape-characters", xdndescchar, 0),
	BOOL("terminal", "allow-window-ops", allowwindowops),
	BOOL("terminal", "quit-on-ctrl-w", quitonctrlw),
	BOOL("terminal", "alternate-screen", startup.allowaltscreen),
	INT("terminal", "bell-volume", bellvolume, -100, 100),
	INT("terminal", "tab-width", startup.tabspaces, 1, 32),
	STR("terminal", "term", startup.termname, 1),
	STR("terminal", "shell", startup.shell, 1),
	STR("terminal", "scroll", startup.scroll, 0),
	STR("terminal", "utmp", startup.utmp, 0),
	STR("terminal", "stty-command", startup.stty_args, 1),
	BOOL("terminal", "box-drawing", startup.boxdraw),
	BOOL("terminal", "bold-box-drawing", startup.boxdraw_bold),
	BOOL("terminal", "braille-box-drawing", startup.boxdraw_braille),
	NUM("rendering", "min-latency-ms", minlatency, 0.1, 1000),
	NUM("rendering", "max-latency-ms", maxlatency, 0.1, 1000),
	INT("rendering", "sync-timeout-ms", su_timeout, 1, 1000),
	INT("graphics", "image-file-limit", startup.image_file_limit, 1, 1024 * MIB),
	INT("graphics", "disk-cache-limit", startup.image_disk_limit, 1, 1024 * MIB),
	INT("graphics", "image-ram-limit", startup.image_ram_limit, 1, 1024 * MIB),
	INT("graphics", "ram-cache-limit", startup.total_ram_limit, 1, 1024 * MIB),
	INT("graphics", "placement-limit", startup.placement_limit, 1, 65536),
	INT("graphics", "animation-min-delay-ms", startup.animation_min_delay, 1, 10000),
	NUM("graphics", "excess-tolerance", startup.excess_tolerance, 0, 0.5),
};

static const char *const sections[] = {
	"theme", "window", "cursor", "mouse", "terminal", "rendering", "graphics",
};

static char *configpath;
static struct stat laststat;
static int laststatus;

enum LinkSection { NOT_LINKS, LINKS, WEB_LINKS, FILE_LINKS, FILE_SUFFIX };
static const char linkfileprefix[] = "links.file.";

static enum LinkSection
linksection(const char *section)
{
	const char *suffix;

	if (!strcmp(section, "links"))
		return LINKS;
	if (!strcmp(section, "links.web"))
		return WEB_LINKS;
	if (!strcmp(section, "links.file"))
		return FILE_LINKS;
	if (strncmp(section, linkfileprefix, sizeof(linkfileprefix) - 1))
		return NOT_LINKS;
	suffix = section + sizeof(linkfileprefix) - 1;
	if (!*suffix || *suffix == '.' || strlen(suffix) >= sizeof(config.linkfiles[0].suffix) ||
	    suffix[strlen(suffix) - 1] == '.' || strstr(suffix, "..") ||
	    suffix[strspn(suffix, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._+-")])
		return NOT_LINKS;
	return FILE_SUFFIX;
}

static int
setlink(Config *cfg, enum LinkSection kind, const char *section, const char *key,
        const char *value)
{
	LinkActions *actions;
	LinkFileRule *rule;
	const char *suffix;
	int index, gesture;

	if (!strcmp(key, "click"))
		gesture = LINK_CLICK;
	else if (!strcmp(key, "alt-click"))
		gesture = LINK_ALT_CLICK;
	else
		return 0;
	if (strlen(value) >= sizeof(cfg->links.command[0]))
		return 0;

	switch (kind) {
	case LINKS: actions = &cfg->links; break;
	case WEB_LINKS: actions = &cfg->weblinks; break;
	case FILE_LINKS: actions = &cfg->filelinks; break;
	case FILE_SUFFIX:
		suffix = section + sizeof(linkfileprefix) - 1;
		for (index = 0; index < cfg->linkfilecount; index++)
			if (!strcasecmp(cfg->linkfiles[index].suffix, suffix))
				break;
		if (index == sizeof(cfg->linkfiles) / sizeof(*cfg->linkfiles))
			return 0;
		rule = &cfg->linkfiles[index];
		if (index == cfg->linkfilecount) {
			strcpy(rule->suffix, suffix);
			cfg->linkfilecount++;
		}
		actions = &rule->actions;
		break;
	default: return 0;
	}
	strcpy(actions->command[gesture], value);
	actions->configured |= 1U << gesture;
	return 1;
}

const char *
configlink(enum LinkGesture gesture, int web, const char *target)
{
	unsigned int bit = 1U << gesture;
	const LinkActions *actions = web ? &config.weblinks : &config.filelinks;
	const char *name;
	size_t length, best = 0;

	if (!web) {
		name = strrchr(target, '/');
		name = name ? name + 1 : target;
		length = strlen(name);
		for (int i = 0; i < config.linkfilecount; i++) {
			const LinkFileRule *rule = &config.linkfiles[i];
			size_t suffixlen = strlen(rule->suffix);

			if ((rule->actions.configured & bit) && suffixlen > best &&
			    suffixlen < length && name[length - suffixlen - 1] == '.' &&
			    !strcasecmp(name + length - suffixlen, rule->suffix)) {
				actions = &rule->actions;
				best = suffixlen;
			}
		}
	}
	return (actions->configured & bit) ? actions->command[gesture] : config.links.command[gesture];
}

int
configlinkenabled(enum LinkGesture gesture)
{
	if (*config.links.command[gesture] || *config.weblinks.command[gesture] ||
	    *config.filelinks.command[gesture])
		return 1;
	for (int i = 0; i < config.linkfilecount; i++)
		if (*config.linkfiles[i].actions.command[gesture])
			return 1;
	return 0;
}

static int
colorindex(const char *key)
{
	char *end;
	long index;

	if (!strcmp(key, "foreground"))
		return defaultfg;
	if (!strcmp(key, "background"))
		return defaultbg;
	if (!strcmp(key, "cursor"))
		return defaultcs;
	if (!strcmp(key, "reverse-cursor"))
		return defaultrcs;
	if (strncmp(key, "color", 5) || !isdigit((unsigned char)key[5]))
		return -1;

	index = strtol(key + 5, &end, 10);
	return !*end && index <= 255 ? index : -1;
}

static int
setvalue(Config *cfg, const Setting *s, const char *value)
{
	void *dest = (char *)cfg + s->offset;
	char *end;
	double number;
	long integer;
	size_t count;

	switch (s->type) {
	case TEXT:
		count = strlen(value);
		if (count >= s->size || count < s->min)
			return 0;
		/* Zero the tail so shorter values have a consistent representation. */
		memset(dest, 0, s->size);
		memcpy(dest, value, count);
		return 1;
	case WIDE:
		count = mbstowcs(dest, value, s->size / sizeof(wchar_t));
		return count < s->size / sizeof(wchar_t);
	case BOOLEAN:
		if (!strcasecmp(value, "true") || !strcmp(value, "1"))
			*(int *)dest = 1;
		else if (!strcasecmp(value, "false") || !strcmp(value, "0"))
			*(int *)dest = 0;
		else
			return 0;
		return 1;
	case INTEGER:
		errno = 0;
		integer = strtol(value, &end, 10);
		if (errno || end == value || *end || integer < s->min || integer > s->max)
			return 0;
		*(int *)dest = integer;
		return 1;
	case NUMBER:
		errno = 0;
		number = strtod(value, &end);
		if (errno || end == value || *end || !isfinite(number) ||
		    number < s->min || number > s->max)
			return 0;
		*(double *)dest = number;
		return 1;
	}
	return 0;
}

int
configset(Config *cfg, const char *section, const char *key, const char *value)
{
	int index;
	enum LinkSection kind = linksection(section);

	if (kind)
		return setlink(cfg, kind, section, key, value);
	if (!strcmp(section, "theme") && (index = colorindex(key)) >= 0) {
		if (!*value || strlen(value) >= sizeof(cfg->colors[index]))
			return 0;
		snprintf(cfg->colors[index], sizeof(cfg->colors[index]), "%s", value);
		return 1;
	}
	for (size_t i = 0; i < sizeof(settings) / sizeof(*settings); i++)
		if (!strcmp(settings[i].section, section) && !strcmp(settings[i].key, key))
			return setvalue(cfg, &settings[i], value);
	return 0;
}

int
configvalid(const Config *cfg)
{
	return cfg->minlatency <= cfg->maxlatency &&
	       cfg->doubleclicktimeout <= cfg->tripleclicktimeout &&
	       cfg->mouseshape % 2 == 0 &&
	       (cfg->stcursor < 0xd800 || cfg->stcursor > 0xdfff);
}

static char *
trim(char *value)
{
	char *end;

	while (isspace((unsigned char)*value))
		value++;
	end = value + strlen(value);
	while (end > value && isspace((unsigned char)end[-1]))
		*--end = '\0';
	return value;
}

static unsigned
parse(Config *cfg, char *data)
{
	char *line, *end, *key, *value, *next = data;
	const char *section = NULL;
	enum LinkSection kind = NOT_LINKS;
	unsigned number = 0;

	while ((line = next)) {
		number++;
		next = strchr(line, '\n');
		if (next)
			*next++ = '\0';
		line = trim(line);
		if (!*line || *line == '#' || *line == ';')
			continue;

		if (*line == '[') {
			end = line + strlen(line) - 1;
			if (*end != ']')
				return number;
			*end = '\0';
			key = trim(line + 1);
			kind = linksection(key);
			section = kind ? key : NULL;
			for (size_t i = 0; i < sizeof(sections) / sizeof(*sections); i++)
				if (!strcmp(key, sections[i]))
					section = sections[i];
			if (!section)
				return number;
			continue;
		}

		if (!section || !(value = strchr(line, '=')))
			return number;
		*value++ = '\0';
		key = trim(line);
		value = trim(value);
		if (!kind && *value == '"') {
			end = value + strlen(value) - 1;
			if (end == value || *end != '"')
				return number;
			*end = '\0';
			value++;
		}
		if (!configset(cfg, section, key, value))
			return number;
	}
	return 0;
}

void
configerror(const char *error)
{
	fprintf(stderr, "st: %s: %s\n", configpath ? configpath : "configuration", error);
}

void
configinit(void)
{
	const char *base = getenv("XDG_CONFIG_HOME");
	const char *suffix = "/st/config.ini";

	if (!base || base[0] != '/') {
		base = getenv("HOME");
		suffix = "/.config/st/config.ini";
	}
	if (base && base[0] == '/') {
		configpath = malloc(strlen(base) + strlen(suffix) + 1);
		if (configpath)
			sprintf(configpath, "%s%s", base, suffix);
		else
			configerror("could not allocate configuration path");
	}
}

static int
samefile(const struct stat *a, const struct stat *b)
{
	return a->st_dev == b->st_dev && a->st_ino == b->st_ino &&
	       a->st_size == b->st_size &&
	       a->st_mtim.tv_sec == b->st_mtim.tv_sec &&
	       a->st_mtim.tv_nsec == b->st_mtim.tv_nsec &&
	       a->st_ctim.tv_sec == b->st_ctim.tv_sec &&
	       a->st_ctim.tv_nsec == b->st_ctim.tv_nsec;
}

int
configchanged(void)
{
	struct stat current;
	int status, changed;

	if (!configpath)
		return 0;
	status = stat(configpath, &current) == 0 ? 0 : errno;
	changed = status != laststatus || (status == 0 && !samefile(&current, &laststat));
	laststatus = status;
	if (status == 0)
		laststat = current;
	return changed;
}

int
configread(Config *cfg)
{
	enum { MAX_CONFIG = 64 * 1024 };
	char data[MAX_CONFIG + 1], error[96];
	struct stat before, after;
	int fd;
	ssize_t count;
	size_t size = 0;
	unsigned line;

	if (!configpath)
		return 1;
	fd = open(configpath, O_RDONLY | O_NONBLOCK);
	if (fd < 0) {
		if (errno == ENOENT)
			return 1;
		configerror(strerror(errno));
		return 0;
	}

	if (fstat(fd, &before) < 0 || !S_ISREG(before.st_mode) ||
	    before.st_size > MAX_CONFIG) {
		close(fd);
		configerror("expected a regular file of at most 64 KiB");
		return 0;
	}
	while (size < sizeof(data)) {
		count = read(fd, data + size, sizeof(data) - size);
		if (count < 0 && errno == EINTR)
			continue;
		if (count <= 0)
			break;
		size += count;
	}
	if (size == sizeof(data) || count < 0 || fstat(fd, &after) < 0 ||
	    !samefile(&before, &after) || memchr(data, '\0', size)) {
		close(fd);
		configerror("could not read a complete text file");
		return 0;
	}
	close(fd);

	data[size] = '\0';
	if ((line = parse(cfg, data))) {
		snprintf(error, sizeof(error), "line %u has an unknown setting or invalid value", line);
		configerror(error);
		return 0;
	}
	if (!configvalid(cfg)) {
		configerror("invalid latency range, click timeouts, pointer shape, or cursor glyph");
		return 0;
	}
	return 1;
}
