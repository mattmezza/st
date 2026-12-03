# st - simple terminal
# See LICENSE file for copyright and license details.
.POSIX:

include config.mk

SRC = st.c x.c config.c links.c rowcolumn_diacritics_helpers.c graphics.c boxdraw.c hb.c
OBJ = $(SRC:.c=.o)

all: st

.c.o:
	$(CC) $(STCFLAGS) -c $<

st.o: config.h links.h st.h win.h graphics.h
x.o: arg.h config.h keymap.h links.h st.h win.h graphics.h hb.h
links.o: links.h
graphics.o: graphics.h khash.h kvec.h st.h
boxdraw.o: config.h st.h boxdraw_data.h
hb.o: st.h

$(OBJ): config.h config.mk

st: $(OBJ)
	$(CC) -o $@ $(OBJ) $(STLDFLAGS)

clean:
	rm -f st $(OBJ) st-$(VERSION).tar.gz

dist: clean
	mkdir -p st-$(VERSION)
	cp -R FAQ LEGACY LICENSE Makefile README README.md PATCHES.md config.mk config.ini \
		Xresources st.info st.1 st.desktop icat-mini.sh ./*.h $(SRC) patches tools media \
		st-$(VERSION)
	tar -cf - st-$(VERSION) | gzip > st-$(VERSION).tar.gz
	rm -rf st-$(VERSION)

check: st
	xvfb-run -a -s '-screen 0 1024x768x24 -noreset' python3 tools/test-config.py ./st

install: st
	mkdir -p $(DESTDIR)$(PREFIX)/bin
	cp -f st $(DESTDIR)$(PREFIX)/bin
	chmod 755 $(DESTDIR)$(PREFIX)/bin/st
	mkdir -p $(DESTDIR)$(MANPREFIX)/man1
	sed "s/VERSION/$(VERSION)/g" < st.1 > $(DESTDIR)$(MANPREFIX)/man1/st.1
	chmod 644 $(DESTDIR)$(MANPREFIX)/man1/st.1
	tic -sx st.info
	@echo Please see the README file regarding the terminfo entry of st.
	mkdir -p $(DESTDIR)$(APPPREFIX)
	cp -f st.desktop $(DESTDIR)$(APPPREFIX)
	mkdir -p $(DESTDIR)$(PREFIX)/share/st
	cp -f config.ini $(DESTDIR)$(PREFIX)/share/st/config.ini

uninstall:
	rm -f $(DESTDIR)$(PREFIX)/bin/st $(DESTDIR)$(PREFIX)/share/st/config.ini
	rm -f $(DESTDIR)$(APPPREFIX)/st.desktop
	rm -f $(DESTDIR)$(MANPREFIX)/man1/st.1

release: export name := $(name)
release:
	sh tools/release.sh

.PHONY: all clean dist check install uninstall release
