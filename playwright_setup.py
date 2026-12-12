import os
import shutil
from playwright.sync_api import sync_playwright
#from config.config import EXTENSION_PATH, USER_DATA_DIR, SOL_EXTENSION_PATH
from config.config import EXTENSION_PATH

USER_DATA_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "tests", "playwright_profile"
)

def remove_browser_profile(profile_name):
    profile_root = os.path.abspath(USER_DATA_DIR)
    profile_path = os.path.abspath(os.path.join(profile_root, profile_name))
    if os.path.dirname(profile_path) != profile_root:
        raise ValueError("Browser profile must be a direct child of USER_DATA_DIR")
    if os.path.exists(profile_path):
        shutil.rmtree(profile_path)


def clear_browser_profile_store():
    profile_root = os.path.abspath(USER_DATA_DIR)
    expected_root = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "tests", "playwright_profile")
    )
    if os.path.normcase(profile_root) != os.path.normcase(expected_root):
        raise ValueError(
            "USER_DATA_DIR must point to the repository's tests/playwright_profile directory"
        )
    if os.path.exists(profile_root):
        shutil.rmtree(profile_root)


def close_browser_session(playwright, browser, profile_name):
    try:
        if browser:
            browser.close()
    finally:
        try:
            if playwright:
                playwright.stop()
        finally:
            remove_browser_profile(profile_name)


def _launch_browser(profile_name, extension_path, clean_profile, headless):
    profile_path = os.path.join(USER_DATA_DIR, profile_name)

    if clean_profile:
        remove_browser_profile(profile_name)

    playwright = sync_playwright().start()
    try:
        browser = playwright.chromium.launch_persistent_context(
            user_data_dir=profile_path,
            headless=headless,
            viewport={"width": 1500, "height": 800},
            args=[
                "--start-maximized",
                f"--disable-extensions-except={extension_path}",
                f"--load-extension={extension_path}",
                "--disable-popup-blocking",
                "--allow-file-access-from-files",
                "--disable-gpu",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        )
    except BaseException:
        try:
            playwright.stop()
        finally:
            remove_browser_profile(profile_name)
        raise
    return playwright, browser


def launch_browser(profile_name="profile_0", clean_profile=True, headless=False):
    return _launch_browser(profile_name, EXTENSION_PATH, clean_profile, headless)


def launch_browser_phantom(profile_name="profile_0", clean_profile=True, headless=False):
    extension_path = os.environ.get("PHANTOM_EXTENSION_PATH")
    if not extension_path:
        raise RuntimeError(
            "Set PHANTOM_EXTENSION_PATH to the unpacked Phantom extension directory."
        )

    extension_path = os.path.abspath(os.path.expandvars(extension_path))
    if not os.path.isdir(extension_path):
        raise FileNotFoundError(
            f"Phantom extension directory does not exist: {extension_path}"
        )
    if not os.path.isfile(os.path.join(extension_path, "manifest.json")):
        raise FileNotFoundError(
            f"No manifest.json found in Phantom extension directory: {extension_path}"
        )

    return _launch_browser(profile_name, extension_path, clean_profile, headless)