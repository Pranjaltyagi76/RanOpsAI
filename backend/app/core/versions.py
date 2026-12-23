"""Version identifiers recorded on every result. See context/system_design.md §11."""

APP_NAME = "ranops-ai"
APP_VERSION = "0.1.0"

# Bump MINOR when output changes for identical inputs, MAJOR when seeding changes.
SIM_VERSION = "sim-1.0.0"
SIM_VERSION_MAJOR = int(SIM_VERSION.removeprefix("sim-").split(".")[0])

# Bump a detector when its algorithm, defaults, or training set changes.
STAT_VERSION = "stat-1.0.0"
IFOREST_VERSION = "iforest-1.0.0"
GAP_VERSION = "gap-1.0.0"
DRIFT_VERSION = "drift-1.0.0"

# Bump when the pipeline, the confidence formula, or a runbook changes.
AGENT_DEMO_VERSION = "agent-demo-1.1.0"
AGENT_LLM_VERSION = "agent-llm-1.0.0"

# Bump when a score of context/system_design.md §5.5 or §7 is computed differently.
SCORING_VERSION = "score-1.1.0"
