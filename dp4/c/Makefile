# Compatibility forwarder.  The authoritative build lives in dp4/Makefile;
# this keeps `cd dp4/c && make ...` and the gate scripts working unchanged.
.DEFAULT_GOAL := all

all:
	$(MAKE) -C ..

%:
	$(MAKE) -C .. $@

.PHONY: all
