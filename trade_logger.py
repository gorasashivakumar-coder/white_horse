import pandas as pd
import os
from datetime import datetime

LOG_FILE = "trade_log.csv"

def init_log():
    if not os.path.exists(LOG_FILE):
        df = pd.DataFrame(columns=[
            "timestamp", "strike", "type", "price", "quantity", "status", "pnl", "exit_time", "exit_price"
        ])
        df.to_csv(LOG_FILE, index=False)

def log_trade(strike, signal_type, price, quantity, status="OPEN", pnl=0, exit_time=None, exit_price=None):
    """
    Logs a trade to the CSV. 
    signal_type: 'BUY' or 'SELL'
    status: 'OPEN' or 'CLOSED'
    """
    init_log()
    
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # If standard BUY entry
    if status == "OPEN":
        new_row = {
            "timestamp": timestamp,
            "strike": strike,
            "type": signal_type,
            "price": price,
            "quantity": quantity,
            "status": status,
            "pnl": 0,
            "exit_time": "",
            "exit_price": 0
        }
        df = pd.DataFrame([new_row])
        df.to_csv(LOG_FILE, mode='a', header=False, index=False)
        
    elif status == "CLOSED":
        # We need to find the open trade and close it? 
        # Or just log the closure as a separate event or update the row?
        # A simple log is append-only usually. 
        # But for a dashboard, we want to match entry-exit.
        
        # Let's try to update the last OPEN trade for this strike?
        # Or simpler: Append a "SELL" row, and the Dashboard logic pairs them up.
        
        # BETTER: Just append the row. 
        # Dashboard logic: 
        # Iterate rows. If BUY -> Open Position. If SELL -> Close Position and Calc PnL.
        
        new_row = {
            "timestamp": timestamp,
            "strike": strike,
            "type": signal_type, # 'SELL'
            "price": price,
            "quantity": quantity,
            "status": status,
            "pnl": pnl, # Calculated by caller
            "exit_time": timestamp, # redundancy
            "exit_price": price # redundancy
        }
        df = pd.DataFrame([new_row])
        df.to_csv(LOG_FILE, mode='a', header=False, index=False)

def get_trades():
    init_log()
    try:
        return pd.read_csv(LOG_FILE)
    except:
        return pd.DataFrame()
