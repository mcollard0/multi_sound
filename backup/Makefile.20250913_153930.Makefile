PLUGIN_NAME = multi_output_ladspa
PLUGIN_SO = $(PLUGIN_NAME).so

# Directories
C_DIR = c
SRC_DIR = src
BUILD_DIR = build

# Compiler settings
CC = gcc
CFLAGS = -O2 -Wall -fPIC -DPIC -DLADSPA_INCLUDE="/usr/include/ladspa.h"
LDFLAGS = -shared -lm

# Source files
C_SOURCES = $(C_DIR)/$(PLUGIN_NAME).c
C_OBJECTS = $(BUILD_DIR)/$(PLUGIN_NAME).o

# Targets
.PHONY: all clean install uninstall test backup

all: $(BUILD_DIR)/$(PLUGIN_SO)

$(BUILD_DIR)/$(PLUGIN_SO): $(C_OBJECTS) | $(BUILD_DIR)
	$(CC) $(LDFLAGS) -o $@ $^
	@echo "LADSPA plugin built successfully: $@"

$(BUILD_DIR)/$(PLUGIN_NAME).o: $(C_SOURCES) | $(BUILD_DIR)
	$(CC) $(CFLAGS) -c -o $@ $<

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

# Install plugin to user LADSPA directory
install: $(BUILD_DIR)/$(PLUGIN_SO)
	mkdir -p ~/.ladspa
	cp $(BUILD_DIR)/$(PLUGIN_SO) ~/.ladspa/
	@echo "Plugin installed to ~/.ladspa/$(PLUGIN_SO)"

# Remove plugin from user LADSPA directory
uninstall:
	rm -f ~/.ladspa/$(PLUGIN_SO)
	@echo "Plugin uninstalled from ~/.ladspa/"

# Test if plugin loads correctly
test: install
	@echo "Testing LADSPA plugin..."
	listplugins | grep -i "multi.*output" || echo "Plugin not found in LADSPA path"
	analyseplugin ~/.ladspa/$(PLUGIN_SO) || echo "Plugin analysis failed"

# Create backup with timestamp
backup:
	@timestamp=$$(date +%Y%m%d_%H%M%S) ; \
	mkdir -p backup ; \
	for file in $(C_SOURCES) src/*.py gui/*.py *.md Makefile ; do \
		if [ -f "$$file" ]; then \
			dir_path="backup/$$(dirname "$$file")" ; \
			mkdir -p "$$dir_path" ; \
			base_name=$$(basename "$$file") ; \
			ext="$${base_name##*.}" ; \
			name="$${base_name%.*}" ; \
			cp "$$file" "$$dir_path/$${name}.$$timestamp.$$ext" ; \
		fi ; \
	done ; \
	echo "Backup created with timestamp $$timestamp"

# Clean build artifacts
clean:
	rm -rf $(BUILD_DIR)
	@echo "Build directory cleaned"

# Help target
help:
	@echo "Available targets:"
	@echo "  all        - Build the LADSPA plugin"
	@echo "  install    - Install plugin to ~/.ladspa/"
	@echo "  uninstall  - Remove plugin from ~/.ladspa/"
	@echo "  test       - Test if plugin loads correctly"
	@echo "  backup     - Create timestamped backup of source files"
	@echo "  clean      - Remove build artifacts"
	@echo "  help       - Show this help message"