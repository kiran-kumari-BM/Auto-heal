
# Initial thresholds for the hackathon MVP.
# These are configurable starting values, not universal limits.

CPU_WARNING_THRESHOLD = 80.0
CPU_CRITICAL_THRESHOLD = 95.0

MEMORY_WARNING_THRESHOLD = 80.0
MEMORY_CRITICAL_THRESHOLD = 95.0

# Number of consecutive samples required before alerting.
CONSECUTIVE_SAMPLES = 3

# Number of consecutive healthy samples required before resolving an incident.
CONSECUTIVE_HEALTHY_SAMPLES = 3

# Minimum number of recent samples needed for evaluation.
MINIMUM_SAMPLES = 3
