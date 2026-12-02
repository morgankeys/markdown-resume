ENGINE_DIR := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))

.PHONY: export publish
# Preview: writes only to the ignored Export/ folder.
export:
	python3 "$(ENGINE_DIR)scripts/export.py" $(if $(SOURCE),"$(SOURCE)",)

# Also replaces the tracked copies in Published/. Commit and push them to update the public files.
publish:
	python3 "$(ENGINE_DIR)scripts/export.py" --publish $(if $(SOURCE),"$(SOURCE)",)
