"""Constants for the recteq smoker integration."""

DOMAIN = "recteq_smoker"

CONF_LOCAL_KEY = "local_key"
CONF_VERSION = "protocol_version"
CONF_KNOWN_DPS = "known_dps"

OPT_LAYOUT = "layout"
OPT_DEVICE_UNIT = "device_unit"
OPT_DISPLAY_UNIT = "display_unit"

LAYOUT_AUTO = "auto"

PROBES = ("a", "b")

# Limits of the grill set point in °F, the controller works in steps of 5 °F.
SETPOINT_MIN_F = 180
SETPOINT_MAX_F = 500
SETPOINT_STEP_F = 5
