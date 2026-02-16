import config

class InventoryManager:
    def __init__(self, initial_usdc=100):
        self.initial_usdc = initial_usdc
        self.usdc_balance = initial_usdc
        self.up_tokens = 0
        self.down_tokens = 0
        self.split_done = False
        
    def split_position(self, amount):
        """Split USDC u YES/NO tokene"""
        if self.usdc_balance >= amount:
            self.usdc_balance -= amount
            self.up_tokens += amount
            self.down_tokens += amount
            self.split_done = True
            
            if config.DEBUG:
                print(f"\n💱 SPLIT EXECUTED:")
                print(f"   Spent: {amount} USDC")
                print(f"   Received: {amount} UP + {amount} DOWN")
                print(f"   Remaining USDC: {self.usdc_balance}")
            
            return True
        else:
            print(f"❌ Insufficient USDC balance: {self.usdc_balance} < {amount}")
            return False
    
    def update_from_trade(self, side, size, is_up_token):
        """Ažuriraj inventory nakon trade-a"""
        if side == 'BUY':
            if is_up_token:
                self.up_tokens += size
            else:
                self.down_tokens += size
        else:  # SELL
            if is_up_token:
                self.up_tokens -= size
            else:
                self.down_tokens -= size
    
    def get_inventory_status(self):
        """Vrati trenutni status inventorya"""
        total_tokens = self.up_tokens + self.down_tokens
        if total_tokens > 0:
            up_ratio = self.up_tokens / total_tokens
            down_ratio = self.down_tokens / total_tokens
            imbalance = abs(up_ratio - down_ratio)
        else:
            up_ratio = down_ratio = imbalance = 0
        
        return {
            'usdc': self.usdc_balance,
            'up_tokens': self.up_tokens,
            'down_tokens': self.down_tokens,
            'up_ratio': up_ratio,
            'down_ratio': down_ratio,
            'imbalance': imbalance,
            'is_balanced': imbalance < config.MAX_INVENTORY_IMBALANCE
        }
    
    def calculate_pnl(self, up_price, down_price):
        """Izračunaj profit/loss"""
        inventory_value = (self.up_tokens * up_price) + (self.down_tokens * down_price) + self.usdc_balance
        pnl = inventory_value - self.initial_usdc
        pnl_percent = (pnl / self.initial_usdc) * 100
        
        return {
            'inventory_value': inventory_value,
            'pnl': pnl,
            'pnl_percent': pnl_percent
        }
