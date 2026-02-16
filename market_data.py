from py_clob_client.client import ClobClient
import requests
import json
import config
from datetime import datetime
import pytz


class MarketDataFetcher:
    def __init__(self):
        # Ako imaš private key, inicijaliziraj s autentifikacijom
        if config.PRIVATE_KEY and config.WALLET_ADDRESS:
            try:
                print("🔐 Initializing authenticated CLOB client...")
                
                # Step 1: Initial client with private key
                temp_client = ClobClient(
                    host=config.CLOB_API_URL,
                    key=config.PRIVATE_KEY,
                    chain_id=config.CHAIN_ID
                )
                
                # Step 2: Derive API credentials
                print("   Deriving API credentials...")
                self.user_api_creds = temp_client.create_or_derive_api_creds()
                
                # Step 3: Reinitialize with full authentication
                self.clob_client = ClobClient(
                    host=config.CLOB_API_URL,
                    key=config.PRIVATE_KEY,
                    chain_id=config.CHAIN_ID,
                    creds=self.user_api_creds,
                    signature_type=0,  # EOA wallet (MetaMask)
                    funder=config.WALLET_ADDRESS
                )
                
                print("   ✅ CLOB Client authenticated successfully!")
                
            except Exception as e:
                print(f"   ⚠️  Authentication failed: {e}")
                print("   Continuing with unauthenticated client (limited access)...")
                self.clob_client = ClobClient(
                    host=config.CLOB_API_URL,
                    chain_id=config.CHAIN_ID
                )
        else:
            # Bez private key-a, samo read-only
            print("⚠️  No credentials provided - using read-only mode")
            self.clob_client = ClobClient(
                host=config.CLOB_API_URL,
                chain_id=config.CHAIN_ID
            )
        
        self.gamma_url = "https://gamma-api.polymarket.com"
    
    def get_current_15min_timestamp(self):
        """Generira timestamp za trenutni i sljedeći 15-min interval u ET timezone"""
        et_tz = pytz.timezone('America/New_York')
        now_et = datetime.now(et_tz)
        
        minutes = (now_et.minute // 15) * 15
        current_interval = now_et.replace(minute=minutes, second=0, microsecond=0)
        
        prev_ts = int(current_interval.timestamp()) - 900
        current_ts = int(current_interval.timestamp())
        next_ts = current_ts + 900
        
        return [prev_ts, current_ts, next_ts]
    
    def get_active_btc_15min_markets(self):
        """Dohvati trenutna BTC 15-min tržišta"""
        try:
            timestamps = self.get_current_15min_timestamp()
            markets = []
            
            for ts in timestamps:
                slug = f"btc-updown-15m-{ts}"
                url = f"{self.gamma_url}/markets/slug/{slug}"
                
                if config.DEBUG:
                    print(f"   Trying: {url}")
                
                try:
                    response = requests.get(url, timeout=5)
                    if response.status_code == 200:
                        market = response.json()
                        
                        if not market.get('closed', True) and market.get('active', False):
                            # FIX: clobTokenIds može biti JSON string, mora se parsirati
                            clob_token_ids_raw = market.get('clobTokenIds', [])
                            
                            # Ako je string (JSON), parsiraj ga u listu
                            if isinstance(clob_token_ids_raw, str):
                                try:
                                    clob_token_ids = json.loads(clob_token_ids_raw)
                                except:
                                    clob_token_ids = []
                            else:
                                clob_token_ids = clob_token_ids_raw
                            
                            market_info = {
                                'question': market.get('question'),
                                'slug': slug,
                                'condition_id': market.get('conditionId') or market.get('condition_id'),
                                'market_slug': market.get('market_slug') or market.get('marketSlug'),
                                'question_id': market.get('questionID') or market.get('question_id'),
                                'end_date': market.get('endDate') or market.get('end_date_iso'),
                                'tokens': market.get('tokens', []),
                                'clobTokenIds': clob_token_ids,
                                'outcomes': market.get('outcomes', []),
                                'raw': market
                            }
                            
                            markets.append(market_info)
                            
                            if config.DEBUG:
                                print(f"   ✅ Found active market!")
                                print(f"      Question: {market_info['question']}")
                                print(f"      Token ID 1 (first 20 chars): {clob_token_ids[0][:20] if clob_token_ids else 'N/A'}...")
                                print(f"      Token ID 2 (first 20 chars): {clob_token_ids[1][:20] if len(clob_token_ids) > 1 else 'N/A'}...")
                                print(f"      Outcomes: {market_info['outcomes']}")
                    elif config.DEBUG:
                        print(f"   ❌ Status {response.status_code}")
                except requests.exceptions.RequestException as e:
                    if config.DEBUG:
                        print(f"   ❌ Request error: {e}")
            
            return markets
            
        except Exception as e:
            print(f"   Error fetching markets: {e}")
            if config.DEBUG:
                import traceback
                traceback.print_exc()
            return []
    
    def debug_order_book(self, token_id):
        """Debug metoda - ispisuje sirovi order book response"""
        try:
            token_id = str(token_id)
            print(f"\n🔍 DEBUG: Fetching order book for token")
            print(f"   Token ID (first 30 chars): {token_id[:30]}...")
            print(f"   Token ID (last 30 chars): ...{token_id[-30:]}")
            print(f"   Full length: {len(token_id)} characters")
            
            # Napravi direktni HTTP request da vidiš raw response
            response = requests.get(
                f"{self.clob_client.host}/book",
                params={"token_id": token_id},
                timeout=10
            )
            
            print(f"   Status Code: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                print(f"\n📖 ORDER BOOK STRUCTURE:")
                print(f"   Market: {data.get('market', 'N/A')[:20]}...")
                print(f"   Asset ID: {data.get('asset_id', 'N/A')[:20]}...")
                print(f"   Timestamp: {data.get('timestamp', 'N/A')}")
                print(f"   Number of Bids: {len(data.get('bids', []))}")
                print(f"   Number of Asks: {len(data.get('asks', []))}")
                
                if data.get('bids'):
                    print(f"\n   📗 TOP 5 BIDS:")
                    for i, bid in enumerate(data['bids'][:5]):
                        print(f"      {i+1}. Price: ${bid['price']} | Size: {bid['size']}")
                
                if data.get('asks'):
                    print(f"\n   📕 TOP 5 ASKS:")
                    for i, ask in enumerate(data['asks'][:5]):
                        print(f"      {i+1}. Price: ${ask['price']} | Size: {ask['size']}")
                
                return data
            else:
                print(f"   ❌ Error: {response.text}")
                return None
                
        except Exception as e:
            print(f"   ❌ Exception: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def get_real_prices(self, token_id_up, token_id_down):
        """Dohvati stvarne cijene iz CLOB order book-a"""
        token_id_up = str(token_id_up)
        token_id_down = str(token_id_down)
        
        # UP token order book (vraća OrderBookSummary objekt, ne dict!)
        book_up = self.clob_client.get_order_book(token_id_up)
        best_bid_up = float(book_up.bids[0].price) if book_up.bids and len(book_up.bids) > 0 else None
        best_ask_up = float(book_up.asks[0].price) if book_up.asks and len(book_up.asks) > 0 else None
        
        # DOWN token order book
        book_down = self.clob_client.get_order_book(token_id_down)
        best_bid_down = float(book_down.bids[0].price) if book_down.bids and len(book_down.bids) > 0 else None
        best_ask_down = float(book_down.asks[0].price) if book_down.asks and len(book_down.asks) > 0 else None
        
        if config.DEBUG:
            print(f"   ✅ Order book fetched successfully!")
            print(f"      UP: {len(book_up.bids)} bids, {len(book_up.asks)} asks")
            print(f"      DOWN: {len(book_down.bids)} bids, {len(book_down.asks)} asks")
        
        return {
            'up_bid': best_bid_up,
            'up_ask': best_ask_up,
            'down_bid': best_bid_down,
            'down_ask': best_ask_down,
            'up_mid': (best_bid_up + best_ask_up) / 2 if best_bid_up and best_ask_up else None,
            'down_mid': (best_bid_down + best_ask_down) / 2 if best_bid_down and best_ask_down else None,
            'market_spread_up': best_ask_up - best_bid_up if best_bid_up and best_ask_up else None,
            'market_spread_down': best_ask_down - best_bid_down if best_bid_down and best_ask_down else None
        }
