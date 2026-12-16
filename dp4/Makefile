# DP/4 authoritative build.
#
#   make -C dp4 all          # interpreter, native library and native CLI
#   make -C dp4 check-all    # aggregate acceptance gate
#
# Untracked build outputs stay under dp4/c/ so the existing gate scripts and
# command lines keep working.  dp4/c/Makefile forwards here.

CC ?= cc
AR ?= ar
PYTHON ?= python3
C := c

CPPFLAGS ?=
CPPFLAGS += -Icommon -Iref -Ilib/src -Ilib/include -Ilib/include/dp4
CFLAGS ?= -O2 -std=c11 -Wall -Wextra -Wno-unused-parameter
CFLAGS += -fno-math-errno
LDLIBS ?= -lm

PREFIX ?= /usr/local
DESTDIR ?=

# ---- Interpreter (ROM-dependent reference engine) -------------------------
REF_SRC = ref/es5510.c ref/program.c ref/paramvm.c ref/engine.c \
          common/wav.c common/resample.c
REF_DEPS = common/dp4_types.h ref/es5510.h ref/program.h ref/paramvm.h \
           ref/rom.h ref/param_desc.h \
           ref/engine.h common/wav.h common/resample.h
REF_CATALOG = ref/program_catalog.c ref/program_catalog.h

ref: $(C)/dp4_render
$(C)/dp4_render: ref/dp4_render.c ref/frontend.c ref/frontend.h \
                 $(REF_SRC) $(REF_DEPS) $(REF_CATALOG)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ ref/dp4_render.c ref/frontend.c \
		$(REF_SRC) ref/program_catalog.c $(LDLIBS)

# ---- Generated native engines ---------------------------------------------
NATIVE_DIRS := $(patsubst %/,%,$(sort $(dir $(wildcard algorithms/*/native.c))))
NATIVE_ENGINE_SRC := $(addsuffix /native.c,$(NATIVE_DIRS))
NATIVE_META_SRC := $(addsuffix /native_meta.c,$(NATIVE_DIRS))
NATIVE_ADAPTER_SRC := $(addsuffix /native_adapter.c,$(NATIVE_DIRS))
NATIVE_GEN_H := $(addsuffix /native.h,$(NATIVE_DIRS)) \
                $(addsuffix /native_meta.h,$(NATIVE_DIRS)) \
                $(addsuffix /native_adapter.h,$(NATIVE_DIRS))
NATIVE_INC := $(addprefix -I,$(NATIVE_DIRS))
NATIVE_SRC := $(NATIVE_ENGINE_SRC) $(NATIVE_META_SRC) $(NATIVE_ADAPTER_SRC)

REG_SRC := lib/src/native_registry.c
REG_H := lib/src/native_registry.h
NATIVE_DEPS := $(REF_DEPS) $(REG_H) $(NATIVE_GEN_H) \
               lib/src/native_paramvm.h lib/src/native_paramvm_tables.h \
               lib/include/dp4/dp4_native.h

# ---- Native library -------------------------------------------------------
LIB_DIR := lib
LIB_INC := -I$(LIB_DIR)/include/dp4
LIB_OBJ_DIR := $(C)/libobj
LIB_OBJS := $(LIB_OBJ_DIR)/dp4_native.o $(LIB_OBJ_DIR)/native_registry.o \
            $(LIB_OBJ_DIR)/native_paramvm.o \
            $(LIB_OBJ_DIR)/native_paramvm_tables.o \
            $(patsubst algorithms/%/native.c,\
              $(LIB_OBJ_DIR)/%_native.o,$(NATIVE_ENGINE_SRC)) \
            $(patsubst algorithms/%/native_meta.c,\
              $(LIB_OBJ_DIR)/%_native_meta.o,$(NATIVE_META_SRC)) \
            $(patsubst algorithms/%/native_adapter.c,\
              $(LIB_OBJ_DIR)/%_native_adapter.o,$(NATIVE_ADAPTER_SRC))
LIB_DEPS := $(NATIVE_DEPS) lib/src/native_paramvm.h

lib: $(C)/libdp4native.a $(C)/libdp4native.so.1 $(C)/libdp4native_presets.a

$(LIB_OBJ_DIR)/%.o: lib/src/%.c $(LIB_DEPS)
	@mkdir -p $(@D)
	$(CC) $(CPPFLAGS) $(LIB_INC) $(CFLAGS) -fPIC -c $< -o $@

$(LIB_OBJ_DIR)/%_native.o: algorithms/%/native.c $(LIB_DEPS)
	@mkdir -p $(@D)
	$(CC) $(CPPFLAGS) $(LIB_INC) $(CFLAGS) -fPIC -c $< -o $@

$(LIB_OBJ_DIR)/%_native_meta.o: algorithms/%/native_meta.c $(LIB_DEPS)
	@mkdir -p $(@D)
	$(CC) $(CPPFLAGS) $(LIB_INC) $(CFLAGS) -fPIC -c $< -o $@

$(LIB_OBJ_DIR)/%_native_adapter.o: algorithms/%/native_adapter.c $(LIB_DEPS)
	@mkdir -p $(@D)
	$(CC) $(CPPFLAGS) $(LIB_INC) $(CFLAGS) -fPIC -c $< -o $@

$(C)/libdp4native.a: $(LIB_OBJS)
	$(AR) rcs $@ $^

# Optional data-only preset bank, kept out of libdp4native.a/.so.
LIB_PRESET_SRC := lib/generated/native_presets.c
LIB_PRESET_H := lib/include/dp4/dp4_native_presets.h

$(LIB_OBJ_DIR)/native_presets.o: $(LIB_PRESET_SRC) $(LIB_PRESET_H)
	@mkdir -p $(@D)
	$(CC) $(CPPFLAGS) $(LIB_INC) $(CFLAGS) -fPIC -c $< -o $@

$(C)/libdp4native_presets.a: $(LIB_OBJ_DIR)/native_presets.o
	$(AR) rcs $@ $^

$(C)/libdp4native.so.1.0.0: $(LIB_OBJS)
	$(CC) -shared -Wl,-soname,libdp4native.so.1 -o $@ $^ $(LDLIBS)

$(C)/libdp4native.so.1: $(C)/libdp4native.so.1.0.0
	ln -sf libdp4native.so.1.0.0 $@

$(C)/libdp4native.so: $(C)/libdp4native.so.1
	ln -sf libdp4native.so.1 $@

# ---- Native CLI (no interpreter / ROM dependency) -------------------------
NATIVE_CLI_SRC = lib/cli/dp4_native_render.c lib/cli/native_cli.c \
                 lib/src/dp4_native.c $(REG_SRC) $(NATIVE_SRC) \
                 lib/src/native_paramvm.c lib/src/native_paramvm_tables.c \
                 common/wav.c common/resample.c
NATIVE_CLI_DEPS = $(NATIVE_DEPS) lib/cli/native_cli.h \
                  lib/include/dp4/dp4_native_presets.h \
                  common/wav.h common/resample.h

cli: $(C)/dp4_native_render
$(C)/dp4_native_render: $(NATIVE_CLI_SRC) $(NATIVE_CLI_DEPS) \
                        $(C)/libdp4native_presets.a
	$(CC) $(CPPFLAGS) -Ilib/cli $(NATIVE_INC) $(CFLAGS) \
		-DDP4_NATIVE_DEBUG -o $@ $(NATIVE_CLI_SRC) \
		$(C)/libdp4native_presets.a $(LDLIBS)

# ---- Benchmarks -----------------------------------------------------------
bench: $(C)/engine_bench
$(C)/engine_bench: c/bench/engine_bench.c $(REG_SRC) $(NATIVE_SRC) \
                   lib/src/native_paramvm.c lib/src/native_paramvm_tables.c \
                   $(REF_SRC) $(NATIVE_DEPS)
	$(CC) $(CPPFLAGS) $(NATIVE_INC) $(CFLAGS) -o $@ c/bench/engine_bench.c \
		$(REG_SRC) $(NATIVE_SRC) lib/src/native_paramvm.c \
		lib/src/native_paramvm_tables.c $(REF_SRC) $(LDLIBS)

$(C)/bench/lib_api_test: c/bench/lib_api_test.c $(C)/libdp4native.a \
                         $(C)/libdp4native_presets.a common/wav.c \
                         common/wav.h lib/include/dp4/dp4_native.h $(LIB_PRESET_H)
	$(CC) $(CPPFLAGS) $(LIB_INC) $(CFLAGS) -o $@ c/bench/lib_api_test.c \
		common/wav.c $(C)/libdp4native.a $(C)/libdp4native_presets.a $(LDLIBS)

# ---- Aliases used by the gate scripts and the c/ forwarder ----------------
dp4_render: $(C)/dp4_render
dp4_native_render: $(C)/dp4_native_render
engine_bench: $(C)/engine_bench

all: ref lib cli

# ---- Code generation ------------------------------------------------------
program-catalog:
	$(PYTHON) tools/compile/program_catalog.py --emit-all

native-compile:
	$(PYTHON) tools/compile/native.py --emit-validation

native-registry:
	$(PYTHON) tools/compile/native.py --emit-registry

native-presets:
	$(PYTHON) tools/compile/native.py --emit-presets

# ---- Gates ----------------------------------------------------------------
check-native: $(C)/dp4_render $(C)/dp4_native_render $(C)/engine_bench
	tools/verify/native_compiler_gate.sh

check-adapter:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) tools/verify/adapter_exhaustive.py
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) tools/verify/adapter_api_gate.py

check-lib-api: $(C)/dp4_render $(C)/libdp4native.a \
               $(C)/libdp4native_presets.a $(C)/bench/lib_api_test
	DP4_REF_BIN=$(CURDIR)/$(C)/dp4_render $(C)/bench/lib_api_test
	@if nm -g $(C)/libdp4native.a $(C)/libdp4native_presets.a | grep -Eq \
	    'dp4_rom_|dp4_program_|dp4_preset_|dp4_param_expand|es5510_|dp4_engine_|dp4_frontend_'; then \
		echo "check-lib-api: interpreter symbol leaked into the library"; \
		exit 1; \
	fi
	@if nm -g $(C)/libdp4native.a | grep -Eq \
	    'dp4_[a-z0-9_]+_native_n?params'; then \
		echo "check-lib-api: legacy parallel parameter table still linked" \
		     "(the generated native_adapter is the only metadata source)"; \
		exit 1; \
	fi

check-separation: all
	tools/verify/separation_gate.sh

check-provenance: all
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) tools/verify/native_provenance.py

check-lp: $(C)/dp4_render
	tools/verify/program_gate.sh 5

check-hall: $(C)/dp4_render
	tools/verify/program_gate.sh 1

check-lr: $(C)/dp4_render
	tools/verify/program_gate.sh 2

check-chorus: $(C)/dp4_render
	tools/verify/program_gate.sh 21

check-dd: $(C)/dp4_render
	tools/verify/program_gate.sh 10

check-wav: $(C)/dp4_render $(C)/dp4_native_render
	tools/verify/wav_input_gate.sh

check-all: check-lp check-hall check-lr check-chorus check-dd check-native \
           check-adapter check-lib-api check-wav check-separation \
           check-provenance

# ---- Install --------------------------------------------------------------
install: lib
	install -d $(DESTDIR)$(PREFIX)/include/dp4
	install -m 644 lib/include/dp4/dp4_native.h \
		lib/include/dp4/dp4_native_presets.h \
		$(DESTDIR)$(PREFIX)/include/dp4/
	install -d $(DESTDIR)$(PREFIX)/lib
	install -m 644 $(C)/libdp4native.a $(C)/libdp4native_presets.a \
		$(DESTDIR)$(PREFIX)/lib/
	install -m 755 $(C)/libdp4native.so.1.0.0 $(DESTDIR)$(PREFIX)/lib/
	ln -sf libdp4native.so.1.0.0 $(DESTDIR)$(PREFIX)/lib/libdp4native.so.1
	ln -sf libdp4native.so.1 $(DESTDIR)$(PREFIX)/lib/libdp4native.so
	install -d $(DESTDIR)$(PREFIX)/lib/pkgconfig
	sed 's|^prefix=.*|prefix=$(PREFIX)|' lib/dp4native.pc \
		> $(DESTDIR)$(PREFIX)/lib/pkgconfig/dp4native.pc
	chmod 644 $(DESTDIR)$(PREFIX)/lib/pkgconfig/dp4native.pc

clean:
	rm -rf $(C)/libobj
	rm -f $(C)/dp4_render $(C)/dp4_render.wav $(C)/dp4_native_render \
		$(C)/engine_bench
	rm -f $(C)/libdp4native.a $(C)/libdp4native.so $(C)/libdp4native.so.1 \
		$(C)/libdp4native.so.1.0.0 $(C)/libdp4native_presets.a \
		$(C)/bench/lib_api_test

.PHONY: all ref lib cli bench dp4_render dp4_native_render engine_bench \
        program-catalog native-compile native-registry native-presets \
        check-native check-adapter check-lib-api check-separation \
        check-provenance check-lp check-hall check-lr check-chorus check-dd \
        check-wav check-all install clean
