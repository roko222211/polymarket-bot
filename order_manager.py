import config
from datetime import datetime

class OrderManager:
    def __init__(self, dry_run=True):
        self.dry_run = dry_run
        self.active_orders = []
        self.filled_orders = []
        self.order_id_counter = 1
        
    def place_limit_order(self, token_id, side, price, size, market_name=""):
        """Postavi limit order (ili simuliraj u dry run mode)"""
        order = {
            'id': f"ORDER_{self.order_id_counter}",
            'token_id': token_id,
            'side': side,  # BUY ili SELL
            'price': price,
            'size': size,
            'status': 'OPEN',
            'filled': 0,
            'timestamp': datetime.now().isoformat(),
            'market': market_name
        }
        
        self.order_id_counter += 1
        self.active_orders.append(order)
        
        if config.DEBUG:
            emoji = "🟢" if side == "BUY" else "🔴"
            print(f"   {emoji} {side} {size} @ ${price:.4f} | Order ID: {order['id']}")
        
        return order
    
    def cancel_all_orders(self):
        """Otkaži sve aktivne narudžbe"""
        if self.active_orders:
            count = len(self.active_orders)
            if config.DEBUG:
                print(f"   ❌ Cancelling {count} active orders")
            self.active_orders = []
        return count
    
    def simulate_fills(self, market_price_up, market_price_down):
        """Simulira fillove narudžbi na osnovu market cijene"""
        filled = []
        
        for order in self.active_orders:
            # Jednostavna logika: BUY fill ako je naša cijena >= market, SELL fill ako <= market
            should_fill = False
            
            if order['side'] == 'BUY':
                current_market = market_price_up if 'UP' in order['market'] else market_price_down
                if order['price'] >= current_market:
                    should_fill = True
            else:  # SELL
                current_market = market_price_up if 'UP' in order['market'] else market_price_down
                if order['price'] <= current_market:
                    should_fill = True
            
            if should_fill:
                order['status'] = 'FILLED'
                order['filled'] = order['size']
                filled.append(order)
                if config.DEBUG:
                    print(f"      ✅ FILLED: {order['side']} {order['size']} @ ${order['price']:.4f}")
        
        # Ukloni filled orders iz active
        self.active_orders = [o for o in self.active_orders if o['status'] != 'FILLED']
        self.filled_orders.extend(filled)
        
        return filled
