import os

DEFAULT_OUTPUT_DIR = "output"
BROWSER_REFRESH_FILENAME = ".browser_refresh"


def notify_browser(output_dir):
    os.makedirs(output_dir, exist_ok=True)
    filepath = os.path.join(output_dir, BROWSER_REFRESH_FILENAME)
    with open(filepath, "a", encoding="utf-8"):
        os.utime(filepath, None)


def make_parent_dirs_if_not_exist(filepath):
    parent_dir = os.path.dirname(filepath)
    if not os.path.exists(parent_dir):
        os.makedirs(parent_dir, exist_ok=True)


def dump_description(description, filepath):
    make_parent_dirs_if_not_exist(filepath)
    with open(filepath, mode="w", encoding="utf-8") as file:
        file.write(description)
