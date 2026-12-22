"""Version identifiers recorded on every result. See context/system_design.md §11."""

APP_NAME = "ranops-ai"
APP_VERSION = "0.1.0"

# Bump MINOR when output changes for identical inputs, MAJOR when seeding changes.
SIM_VERSION = "sim-1.0.0"
SIM_VERSION_MAJOR = int(SIM_VERSION.removeprefix("sim-").split(".")[0])
