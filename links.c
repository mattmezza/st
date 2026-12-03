/* See LICENSE file for copyright and license details. */
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>

#include "links.h"

enum LinkType
linkuri(const char *target)
{
	const char *host;

	if (!strncasecmp(target, "https://", 8))
		host = target + 8;
	else if (!strncasecmp(target, "http://", 7))
		host = target + 7;
	else
		return !strncasecmp(target, "file://", 7) ? FILE_LINK : NO_LINK;
	return *host && !strchr("/?#", *host) ? WEB_LINK : NO_LINK;
}

enum LinkType
linktext(char *target, size_t clicked)
{
	char *start = target;
	char *end = target + strlen(target);
	const char *openings = "([{";
	const char *closings = ")]}";
	int balance[3] = {0};
	int quoted;
	enum LinkType type;

	while (*start && strchr(openings, *start))
		start++;
	quoted = *start == '\'';
	start += quoted;
	for (const char *p = start; p < end; p++) {
		const char *bracket;

		if ((bracket = strchr(openings, *p)))
			balance[bracket - openings]++;
		else if ((bracket = strchr(closings, *p)))
			balance[bracket - closings]--;
	}
	while (end > start) {
		const char *bracket = strchr(closings, end[-1]);

		if (bracket && balance[bracket - closings] < 0)
			balance[bracket - closings]++;
		else if (!strchr(".,;:!?", end[-1]) && !(quoted && end[-1] == '\''))
			break;
		end--;
	}
	if (target + clicked < start || target + clicked >= end)
		return NO_LINK;
	*end = '\0';
	memmove(target, start, end - start + 1);
	type = linkuri(target);
	if (type != NO_LINK)
		return type;
	/* Plain file candidates have a path separator or an extension. */
	if (target[strcspn(target, ":/")] == ':')
		return NO_LINK;
	return strchr(target, '/') || strchr(target + 1, '.') || target[0] == '.' ? FILE_LINK : NO_LINK;
}

int
linkdecode(char *target)
{
	char hostname[256], hex[3] = {0}, *dest = target;
	const char *host = target + 7, *path;
	size_t hostlen;

	if (!(path = strchr(host, '/')) || strpbrk(path, "?#"))
		return 0;
	hostlen = path - host;
	if (hostlen && (hostlen != 9 || strncasecmp(host, "localhost", 9))) {
		if (gethostname(hostname, sizeof(hostname) - 1) < 0)
			return 0;
		hostname[sizeof(hostname) - 1] = '\0';
		if (strlen(hostname) != hostlen || strncasecmp(host, hostname, hostlen))
			return 0;
	}
	while (*path) {
		unsigned char c = *path++;

		if (c == '%') {
			if (!isxdigit((unsigned char)path[0]) || !isxdigit((unsigned char)path[1]))
				return 0;
			memcpy(hex, path, 2);
			c = strtoul(hex, NULL, 16);
			path += 2;
		}
		if (c < ' ' || c == 0x7f)
			return 0;
		*dest++ = c;
	}
	*dest = '\0';
	return 1;
}

int
linkfilepath(char *file, const char *target, pid_t foreground)
{
	const char *dir = "";
	struct stat status;
	char cwd[LINK_SIZE];
	int len;

	if (target[0] == '~' && target[1] == '/') {
		dir = getenv("HOME");
		if (!dir || dir[0] != '/')
			return 0;
		target++;
	} else if (target[0] != '/') {
		char proc[64], executable[LINK_SIZE], *name;
		ssize_t size;

		if (foreground <= 0)
			return 0;
		/* A multiplexer or remote client has its own working directory. */
		snprintf(proc, sizeof(proc), "/proc/%ld/exe", (long)foreground);
		size = readlink(proc, executable, sizeof(executable) - 1);
		if (size <= 0 || size == sizeof(executable) - 1)
			return 0;
		executable[size] = '\0';
		name = strrchr(executable, '/');
		name = name ? name + 1 : executable;
		if (!strcmp(name, "tmux") || !strcmp(name, "ssh") || !strcmp(name, "mosh-client") ||
		    !strcmp(name, "screen"))
			return 0;

		snprintf(proc, sizeof(proc), "/proc/%ld/cwd", (long)foreground);
		size = readlink(proc, cwd, sizeof(cwd) - 2);
		if (size <= 0 || size == sizeof(cwd) - 2 || cwd[0] != '/')
			return 0;
		cwd[size++] = '/';
		cwd[size] = '\0';
		dir = cwd;
	}
	len = snprintf(file, LINK_SIZE, "%s%s", dir, target);
	return len > 0 && len < LINK_SIZE && !stat(file, &status) && S_ISREG(status.st_mode);
}
