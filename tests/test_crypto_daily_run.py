import sys, os
import signal
import time
from unittest import SkipTest
from concurrent.futures import ProcessPoolExecutor, as_completed
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT_DIR)

def _load_env_file():
    env_path = os.path.join(ROOT_DIR, ".env")
    if not os.path.isfile(env_path):
        return

    with open(env_path, "r", encoding="utf-8") as env_file:
        for raw_line in env_file:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue

            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            if value and not os.environ.get(key):
                os.environ[key] = value

_load_env_file()

from playwright_setup import (
    clear_browser_profile_store,
    close_browser_session,
    launch_browser,
)
from pages.metamask_page import MetaMaskPage
from pages.project_page import ProjectPage
import config.config as cfg

TOTAL_WALLETS = 10000
MAX_PARALLEL = 3

class TestCryptoDailyRun:
    SEED_WORDS_LIST = [getattr(cfg, f"SEED_WORDS{i}") for i in range(10000)]
    # =========================================================
    # 🔹 SETUP
    # =========================================================
    def setup(self, i=0, clean_profile=True):
        profile_name = f"profile_{i}"
        self.profile_name = profile_name
        playwright = None
        browser = None
        try:
            # 🔥 stagger launch to reduce burst load
            time.sleep((i % MAX_PARALLEL) * 3)
            playwright, browser = launch_browser(
                profile_name=profile_name,
                clean_profile=clean_profile,
                headless=False
            )
            # 🔥 give MV3 extension cold start time
            time.sleep(3)
            metamask_tab = None
            # ================================
            # ✅ robust popup detection
            # ================================
            for attempt in range(1):
                try:
                    page = browser.wait_for_event("page", timeout=40000)
                    if page and "chrome-extension://" in page.url:
                        metamask_tab = page
                        break
                except Exception:
                    print(f"⚠️ Wallet {i} - retry MetaMask ({attempt + 2}/4)")
                    #time.sleep(3)
                    time.sleep(2)
            # 🔥 fallback scan (VERY IMPORTANT)
            if not metamask_tab:
                for p in browser.pages:
                    if "chrome-extension://" in p.url:
                        metamask_tab = p
                        break
            if not metamask_tab:
                raise Exception("MetaMask extension did not load")
            # ================================
            # ✅ close garbage tabs
            # ================================
            for p in list(browser.pages):
                if p != metamask_tab:
                    try:
                        p.close()
                    except:
                        pass
            metamask_tab.bring_to_front()
            #metamask_tab.reload()
            metamask_tab.wait_for_load_state("domcontentloaded")
            page = metamask_tab
            # ================================
            # ✅ import wallet
            # ================================
            metamask = MetaMaskPage(page)
            metamask.import_wallet(
                self.SEED_WORDS_LIST[i],
                cfg.METAMASK_PASSWORD
            )
            return playwright, browser, page
        except Exception as e:
            print(f"❌ Wallet {i} - MetaMask setup failed: {type(e).__name__}: {e}")
            try:
                close_browser_session(playwright, browser, profile_name)
            except Exception as cleanup_error:
                print(f"❌ Wallet {i} - browser/profile cleanup failed: {cleanup_error}")
            return None, None, None
        except BaseException:
            try:
                close_browser_session(playwright, browser, profile_name)
            except Exception as cleanup_error:
                print(f"❌ Wallet {i} - browser/profile cleanup failed: {cleanup_error}")
            raise
    # =========================================================
    # 🔹 TEARDOWN
    # =========================================================
    def teardown(self, playwright, browser):
        close_browser_session(playwright, browser, self.profile_name)

# =============================================================
# 🔥 PARALLEL WORKER (COMMON FOR ALL TESTS)
# =============================================================
def run_wallet_flow(i: int, flow_name: str):
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    test = TestCryptoDailyRun()
    playwright = browser = page = None
    try:
        playwright, browser, page = test.setup(i)
        if not page:
            raise RuntimeError(f"Setup failed for wallet {i}")
        #page.wait_for_load_state("networkidle")
        page.wait_for_load_state("domcontentloaded")
        time.sleep(2)
        project = ProjectPage(page)
        if flow_name == "veerarewards":
            page.goto("https://hub.veerarewards.com/loyalty?referral_code=MKANNAN3")
            project.test_veerarewards()
        elif flow_name == "x1":
            page.goto("https://t.x1eco.com/?rcode=9Jd82wqL")
            project.testnet_x1ecochain()
        elif flow_name == "konnex":
            page.goto("https://hub.konnex.world/points?referral_code=K31CE63L")
            project.test_konnex()
        elif flow_name == "hotstuff":
            page.goto("https://testnet.hotstuff.trade/join/mkannan3105")
            project.testnet_hotstuff_trade()
        elif flow_name == "decibel":
            page.goto("https://app.decibel.trade/trade/BTC-USD")
            project.test_decibel()
        elif flow_name == "fhenix":
            page.goto("https://test.redact.money/")
            project.test_fhenix()
        elif flow_name == "czrex":
            page.goto("https://quest.czrex.com/loyalty?referral_code=8QJOQUW1")
            project.test_czrex()
        elif flow_name == "simplechain":
            page.goto("https://task.simplechain.com?inviteCode=9v673uo9125")
            project.test_simplechain()
        elif flow_name == "titanx":
            page.goto("https://testnet.titanx.cc/?ref=ED49D0FDE1")
            project.test_titanx()
        elif flow_name == "mmix":
            page.goto(
                "https://hub.mmix.io/points?referral_code=ATC34AHB",
                wait_until="commit",
            )
            project.test_mmix()
        print(f"✅ Completed wallet {i} [{flow_name}]")
    except Exception as e:
        print(f"❌ Wallet failed {i} [{flow_name}]: {e}")
        raise
    finally:
        test.teardown(playwright, browser)
        time.sleep(2)

# =============================================================
# 🚀 MASTER PARALLEL RUNNER
# =============================================================
def run_parallel(flow_name: str, start_index: int, end_index: int, max_parallel: int):
    print(f"🚀 Starting: {flow_name} [{start_index} → {end_index}] | Workers: {max_parallel}")

    failures = []
    with ProcessPoolExecutor(max_workers=max_parallel) as executor:
        futures = {
            executor.submit(run_wallet_flow, i, flow_name): i
            for i in range(start_index, end_index)
        }

        for future in as_completed(futures):
            try:
                future.result()
            except Exception as e:
                wallet_index = futures[future]
                print(f"❌ Worker crashed for wallet {wallet_index}:", e)
                failures.append(f"wallet {wallet_index}: {e}")

    if failures:
        raise RuntimeError("Wallet flow failures: " + "; ".join(failures))

def run_batched(flow_name: str, batch_size=200, cooldown=900, max_parallel=2,
                start_index=0, end_index=TOTAL_WALLETS):
    clear_browser_profile_store()
    try:
        for start in range(start_index, end_index, batch_size):
            end = min(start + batch_size, end_index)

            print(f"\n🚀 Running batch: {start} → {end} | Flow: {flow_name}")
            run_parallel(flow_name, start, end, max_parallel)

            if end < end_index:
                print(f"🧊 Cooling for {cooldown // 60} minutes...")
                time.sleep(cooldown)

        print(f"✅ Completed wallets {start_index} → {end_index} for flow: {flow_name}")
    finally:
        clear_browser_profile_store()

FLOW_NAMES = (
    "veerarewards",
    "x1",
    "konnex",
    "hotstuff",
    "decibel",
    "fhenix",
    "czrex",
    "simplechain",
    "titanx",
    "mmix",
)
BATCH_SIZE = 50
COOL_DOWN = 600


def _wallet_range():
    start = int(os.environ.get("CRYPTO_START_INDEX", "200"))
    end = int(os.environ.get("CRYPTO_END_INDEX", "500"))
    if not 0 <= start < end <= TOTAL_WALLETS:
        raise ValueError(f"Wallet range must satisfy 0 <= start < end <= {TOTAL_WALLETS}")
    return start, end


def _run_flow(flow_name: str):
    start, end = _wallet_range()
    run_batched(
        flow_name,
        BATCH_SIZE,
        COOL_DOWN,
        MAX_PARALLEL,
        start,
        end,
    )


def _run_pytest_flow(flow_name: str):
    if os.environ.get("CRYPTO_RUN_WALLET_TESTS") != "1":
        raise SkipTest(
            "Set CRYPTO_RUN_WALLET_TESTS=1 to run wallet flows against external sites."
        )
    _run_flow(flow_name)


def test_veerarewards():
    _run_pytest_flow("veerarewards")


def test_x1():
    _run_pytest_flow("x1")


def test_konnex():
    _run_pytest_flow("konnex")


def test_hotstuff():
    _run_pytest_flow("hotstuff")


def test_decibel():
    _run_pytest_flow("decibel")


def test_fhenix():
    _run_pytest_flow("fhenix")


def test_czrex():
    _run_pytest_flow("czrex")


def test_simplechain():
    _run_pytest_flow("simplechain")

def test_titanx():
    _run_pytest_flow("titanx")

def test_mmix():
    _run_pytest_flow("mmix")


if __name__ == "__main__":
    selected_flow = os.environ.get("CRYPTO_FLOW", "x1")
    if selected_flow not in FLOW_NAMES:
        raise ValueError(
            f"CRYPTO_FLOW must be one of: {', '.join(FLOW_NAMES)}"
        )
    _run_flow(selected_flow)
