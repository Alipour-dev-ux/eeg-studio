import os

# The runner tests use a fake MNE layer, so the real-library preflight is skipped there.
os.environ["EEG_STUDIO_SKIP_ENV_CHECK"] = "1"
