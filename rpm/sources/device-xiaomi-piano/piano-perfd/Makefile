CC ?= gcc
CFLAGS ?= -O2 -Wall -Wextra -Werror -D_GNU_SOURCE
LDFLAGS ?=

SRCS_COMMON = piano_policy.c piano_sysfs.c
OBJS_COMMON = $(SRCS_COMMON:.c=.o)

all: piano-perfd piano-perfctl

%.o: %.c piano_perf.h
	$(CC) $(CFLAGS) -c -o $@ $<

piano-perfd: piano_perfd.o $(OBJS_COMMON)
	$(CC) $(CFLAGS) -o $@ $^ $(LDFLAGS)

piano-perfctl: piano_perfctl.o $(OBJS_COMMON)
	$(CC) $(CFLAGS) -o $@ $^ $(LDFLAGS)

test: piano-perfctl
	./piano-perfctl --self-test

clean:
	rm -f *.o piano-perfd piano-perfctl

.PHONY: all test clean
