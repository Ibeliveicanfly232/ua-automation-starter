"""All thresholds live here. Change the numbers to match your product and geo."""

# --- General ---------------------------------------------------------------
TARGET_CPI = 2.00  # the CPI you are aiming for, in account currency
CURRENCY = "$"
LOOKBACK_DAYS = 7  # how many full days step 1 pulls (yesterday and back)

# Which Meta action counts as an install. The first type found in a row wins.
INSTALL_ACTION_TYPES = ["mobile_app_install"]

# --- Step 2: alerts (a human decides) --------------------------------------
ALERT_MIN_SPEND = 20.0  # ignore ads that spent less than this over the lookback
ALERT_CPI_RATIO = 1.3  # alert when CPI is above TARGET_CPI x this
ALERT_ZERO_INSTALL_SPEND = 10.0  # alert when an ad spent this much with 0 installs
ALERT_SPEND_CHANGE = 0.5  # alert when daily spend moves 50%+ against the previous average

# --- Step 3: pause rules (the script acts) ---------------------------------
PAUSE_ZERO_INSTALL_SPEND = 15.0  # pause when an ad spent this much with 0 installs
PAUSE_CPI_RATIO = 2.0  # pause when CPI is above TARGET_CPI x this ...
PAUSE_MIN_SPEND = 30.0  # ... and the ad has spent at least this much
PAUSE_MIN_DAYS = 2  # never judge an ad with fewer days of delivery than this
MAX_PAUSES_PER_RUN = 5  # hard cap on actions per run; the rest waits for a human
PROTECTED_TAG = "[keep]"  # ads with this text in the name are never touched
