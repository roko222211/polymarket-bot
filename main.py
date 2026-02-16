import time
from datetime import datetime, timezone
from market_data import MarketDataFetcher
from order_manager import OrderManager
from inventory_manager import InventoryManager
import config


def calculate_order_prices(midpoint_up, midpoint_down, inventory_status):
    """Izračunaj bid/ask cijene s obzirom na inventory disbalans"""
    spread = config.TARGET_SPREAD
    
    # Ako imamo previše UP tokena, smanji ask za UP (rasprodaja)
    if inventory_status['up_ratio'] > 0.5 + config.MAX_INVENTORY_IMBALANCE:
        up_spread_adjust = -0.005
        down_spread_adjust = 0.005
    elif inventory_status['down_ratio'] > 0.5 + config.MAX_INVENTORY_IMBALANCE:
        up_spread_adjust = 0.005
        down_spread_adjust = -0.005
    else:
        up_spread_adjust = down_spread_adjust = 0
    
    up_bid = midpoint_up - (spread/2) + up_spread_adjust
    up_ask = midpoint_up + (spread/2) + up_spread_adjust
    down_bid = midpoint_down - (spread/2) + down_spread_adjust
    down_ask = midpoint_down + (spread/2) + down_spread_adjust
    
    return {
        'up_bid': max(0.01, up_bid),
        'up_ask': min(0.99, up_ask),
        'down_bid': max(0.01, down_bid),
        'down_ask': min(0.99, down_ask)
    }


def main():
    print("=" * 70)
    print("🤖 Polymarket Market Making Bot Started")
    print("=" * 70)
    print(f"Mode: {'🧪 DRY RUN (Simulation)' if config.DRY_RUN else '💰 LIVE TRADING'}")
    print(f"Initial Capital: ${config.INITIAL_SPLIT_AMOUNT}")
    print(f"Target Spread: {config.TARGET_SPREAD*100}%")
    print(f"Order Size: ${config.ORDER_SIZE}")
    print("=" * 70)
    
    fetcher = MarketDataFetcher()
    order_mgr = OrderManager(dry_run=config.DRY_RUN)
    inventory = InventoryManager(initial_usdc=config.INITIAL_SPLIT_AMOUNT)
    
    current_market = None
    iteration = 0
    
    while True:
        try:
            iteration += 1
            print(f"\n{'='*70}")
            print(f"🔄 Iteration #{iteration} | {datetime.now().strftime('%H:%M:%S')}")
            print(f"{'='*70}")
            
            # 1. Pronađi aktivno tržište
            if not current_market or iteration % 3 == 0:
                print("\n🔍 Searching for active BTC 15-min markets...")
                markets = fetcher.get_active_btc_15min_markets()
                
                if not markets:
                    print("⏳ No active markets. Waiting...")
                    time.sleep(30)
                    continue
                
                current_market = markets[0]
                print(f"✅ Selected: {current_market['question']}")
            
            # 2. Napravi početni split (samo jednom)
            if not inventory.split_done:
                print(f"\n{'='*70}")
                inventory.split_position(config.INITIAL_SPLIT_AMOUNT)
                print(f"{'='*70}")
            
            # 3. Dohvati PRAVE cijene iz CLOB order book-a
            token_ids = current_market['clobTokenIds']
            if not token_ids or len(token_ids) < 2:
                print("⚠️  No token IDs available, waiting...")
                time.sleep(30)
                continue

            token_id_up = token_ids[0]
            token_id_down = token_ids[1]

            print(f"\n📡 Fetching real-time prices from CLOB...")

            # DEBUG: Isprintaj sirovi order book SAMO PRVI PUT
            if config.DEBUG and iteration == 1:
                print("\n" + "="*70)
                print("DEBUG MODE: Inspecting raw order book data")
                print("="*70)
                fetcher.debug_order_book(token_id_up)
                fetcher.debug_order_book(token_id_down)
                print("="*70 + "\n")

            prices_data = fetcher.get_real_prices(token_id_up, token_id_down)

            midpoint_up = prices_data['up_mid']
            midpoint_down = prices_data['down_mid']

            if midpoint_up is None or midpoint_down is None:
                print("⚠️  Order book is empty. Skipping this iteration...")
                time.sleep(30)
                continue

            print(f"\n📊 Market Prices (REAL from Order Book):")
            print(f"   UP:   Bid ${prices_data['up_bid']:.4f} | Ask ${prices_data['up_ask']:.4f} | Mid ${midpoint_up:.4f}")
            print(f"   DOWN: Bid ${prices_data['down_bid']:.4f} | Ask ${prices_data['down_ask']:.4f} | Mid ${midpoint_down:.4f}")
            print(f"   Market Spread: UP {prices_data['market_spread_up']:.4f} | DOWN {prices_data['market_spread_down']:.4f}")
            
            # 4. Provjeri inventory status
            inv_status = inventory.get_inventory_status()
            print(f"\n💼 Inventory Status:")
            print(f"   USDC: ${inv_status['usdc']:.2f}")
            print(f"   UP tokens:   {inv_status['up_tokens']:.2f} ({inv_status['up_ratio']*100:.1f}%)")
            print(f"   DOWN tokens: {inv_status['down_tokens']:.2f} ({inv_status['down_ratio']*100:.1f}%)")
            print(f"   Balanced: {'✅ Yes' if inv_status['is_balanced'] else '⚠️  No - Rebalancing needed'}")
            
            # 5. Otkaži stare narudžbe
            if iteration > 1:
                order_mgr.cancel_all_orders()
            
            # 6. Izračunaj nove cijene za naše narudžbe
            our_prices = calculate_order_prices(midpoint_up, midpoint_down, inv_status)
            
            print(f"\n📝 Placing Market Making Orders:")
            order_mgr.place_limit_order(token_id_up, "BUY", our_prices['up_bid'], config.ORDER_SIZE, "UP")
            order_mgr.place_limit_order(token_id_up, "SELL", our_prices['up_ask'], config.ORDER_SIZE, "UP")
            order_mgr.place_limit_order(token_id_down, "BUY", our_prices['down_bid'], config.ORDER_SIZE, "DOWN")
            order_mgr.place_limit_order(token_id_down, "SELL", our_prices['down_ask'], config.ORDER_SIZE, "DOWN")
            
            # 7. Simuliraj fills
            filled = order_mgr.simulate_fills(midpoint_up, midpoint_down)
            
            # 8. Izračunaj P&L
            pnl = inventory.calculate_pnl(midpoint_up, midpoint_down)
            print(f"\n💰 P&L Summary:")
            print(f"   Portfolio Value: ${pnl['inventory_value']:.2f}")
            print(f"   P&L: ${pnl['pnl']:+.2f} ({pnl['pnl_percent']:+.2f}%)")
            
            # 9. Čekaj prije sljedeće iteracije
            print(f"\n⏸️  Waiting {config.REBALANCE_CHECK_INTERVAL}s before next iteration...")
            time.sleep(config.REBALANCE_CHECK_INTERVAL)
            
        except KeyboardInterrupt:
            print("\n" + "="*70)
            print("🛑 Bot stopped by user")
            print("="*70)
            
            final_pnl = inventory.calculate_pnl(midpoint_up, midpoint_down)
            print(f"\n📊 FINAL SUMMARY:")
            print(f"   Initial Capital: ${config.INITIAL_SPLIT_AMOUNT}")
            print(f"   Final Value: ${final_pnl['inventory_value']:.2f}")
            print(f"   Total P&L: ${final_pnl['pnl']:+.2f} ({final_pnl['pnl_percent']:+.2f}%)")
            print(f"   Filled Orders: {len(order_mgr.filled_orders)}")
            break
            
        except Exception as e:
            print(f"❌ Error: {e}")
            if config.DEBUG:
                import traceback
                traceback.print_exc()
            time.sleep(10)


if __name__ == "__main__":
    main()
