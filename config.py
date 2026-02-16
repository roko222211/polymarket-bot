import os
from dotenv import load_dotenv

load_dotenv()

# API Config
CLOB_API_URL = "https://clob.polymarket.com"
CHAIN_ID = 137  # Polygon Mainnet
PRIVATE_KEY = os.getenv("PRIVATE_KEY")
WALLET_ADDRESS = os.getenv("WALLET_ADDRESS")

# Trading Config
INITIAL_SPLIT_AMOUNT = 100  # USDC za split (100 YES + 100 NO)
TARGET_SPREAD = 0.02  # 2% spread
ORDER_SIZE = 10  # Veličina pojedine narudžbe
MAX_INVENTORY_IMBALANCE = 0.3  # 30% dozvoljeni disbalans
EXIT_TIME_BEFORE_CLOSE = 180  # Exit 3 min prije kraja
REBALANCE_CHECK_INTERVAL = 8  # Provjera svakih 30 sekundi

# Debug & Simulation
DEBUG = True
DRY_RUN = True  # Simulacija bez stvarnog tradinga
