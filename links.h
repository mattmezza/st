/* See LICENSE file for copyright and license details. */
#ifndef ST_LINKS_H
#define ST_LINKS_H

#include <stddef.h>
#include <sys/types.h>

enum { LINK_SIZE = 4096 };
enum LinkType { NO_LINK, WEB_LINK, FILE_LINK };

enum LinkType linkuri(const char *);
enum LinkType linktext(char *, size_t);
enum LinkType tgetlink(int, int, char *);
int linkdecode(char *);
int linkfilepath(char *, const char *, pid_t);

#endif
