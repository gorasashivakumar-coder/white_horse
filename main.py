from dhanhq import dhanhq
import pandas as pd
from datetime import datetime, timedelta
import config
import strategy
import security_lookup
import time
import sys
import json

# Global state to track positions (Simulation)
# "CE" or "PE" or None
current_position = None 
position_strike = None

def authenticate():
    try:
        dhan = dhanhq(config.CLIENT_ID, config.ACCESS_TOKEN)
        print("Authentication Successful")
        return dhan
    except Exception as e:
        print(f"Authentication Failed: {e}")
        return None

def update_dashboard_status(balance, ce_strike, pe_strike):
    """Writes balance and active strikes to a JSON file for dashboard."""
    status_data = {
        "balance": balance,
        "ce_strike": ce_strike,
        "pe_strike": pe_strike,
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    try:
        with open("dashboard_data.json", "w") as f:
            json.dump(status_data, f)
    except Exception as e:
        print(f"Error updating dashboard status: {e}")

def fetch_data(dhan, symbol_or_id, is_index=False, from_date_param=None):
    """
    Fetches data for Index (5min) or Option (1min).
    """
    try:
        to_date = datetime.now().date()
        if from_date_param:
            from_date = datetime.strptime(from_date_param, '%Y-%m-%d').date()
        else:
            from_date = to_date - timedelta(days=5) # Default 5 days
        
        if is_index:
            # Index Data
            sec_id = '13' # Nifty 50
            segment = dhanhq.INDEX
            interval = int(config.TIMEFRAME) # 5
        else:
            # Option Data
            sec_id = symbol_or_id # Passed as ID
            segment = dhanhq.FNO # Options
            interval = 1 # 1 minute for options
            
        # print(f"Fetching data for ID: {sec_id} Interval: {interval}")
        
        data = dhan.intraday_minute_data(
            security_id=sec_id,
            exchange_segment=segment, 
            instrument_type='INDEX' if is_index else 'OPTIDX',
            from_date=from_date.strftime('%Y-%m-%d'),
            to_date=to_date.strftime('%Y-%m-%d'),
            interval=interval
        )
        
        if data['status'] == 'success':
            df = pd.DataFrame(data['data'])
            
            # Handle timestamps
            if 'timestamp' in df.columns:
                 df['time'] = pd.to_datetime(df['timestamp'], unit='s')
                 df['time'] = df['time'] + timedelta(hours=5, minutes=30)
            elif 'kline_time' in df.columns:
                 df['time'] = pd.to_datetime(df['kline_time'], unit='s')
                 df['time'] = df['time'] + timedelta(hours=5, minutes=30)
            elif 'start_Time' in df.columns:
                df['time'] = pd.to_datetime(dhan.convert_to_date_time(df['start_Time']))
            
            df = df.sort_values(by='time')
            return df
        else:
            # print(f"API Error fetching data for {sec_id}: {data.get('remarks')}")
            return pd.DataFrame()

    except Exception as e:
        print(f"Error fetching data: {e}")
        return pd.DataFrame()

import trade_logger

def place_order(dhan, symbol, transaction_type, quantity, price=0):
    """
    Places an order (Mock for now).
    """
    global current_position, position_strike
    print(f"\n[ORDER ALERT] {transaction_type} {quantity} qty of {symbol} @ {price}")
    
    # Log trade
    status = "OPEN" if transaction_type == "BUY" else "CLOSED"
    pnl = 0 # Calculated outside or via diff
    
    trade_logger.log_trade(
        strike=symbol,
        signal_type=transaction_type,
        price=price,
        quantity=quantity,
        status=status
    )
    
    # Real Order Execution
    if not config.DRY_RUN:
        # dhan.place_order(...)
        print(f"REAL ORDER PLACED (Not implemented yet): {symbol} {transaction_type}")
    else:
        print(f"[DRY RUN] Order simulated for {symbol}")

def trade_loop(dhan, ce_strike, pe_strike, expiry_date, ce_id, pe_id):
    global current_position, position_strike
    
    # ... (existing print statements)
    
    # 1. Check Time
    now = datetime.now()
    # ...
    
    # 2. Fetch Option Data (Use standard flow)
    ce_df = fetch_data(dhan, ce_id, is_index=False)
    pe_df = fetch_data(dhan, pe_id, is_index=False)
    
    # Prices
    ce_ltp = ce_df.iloc[-1]['close'] if not ce_df.empty else 0
    pe_ltp = pe_df.iloc[-1]['close'] if not pe_df.empty else 0
    
    # ... (Supertrend Calcs)
    
    # 4. Trade Logic
    # Entry
    if current_position is None:
        if ce_sig == 'BUY':
            place_order(dhan, f"{ce_strike} CE", "BUY", config.QUANTITY, price=ce_ltp)
            current_position = "CE"
            position_strike = ce_strike
        elif pe_sig == 'BUY':
            place_order(dhan, f"{pe_strike} PE", "BUY", config.QUANTITY, price=pe_ltp)
            current_position = "PE"
            position_strike = pe_strike
            
    # Exit / Trail
    elif current_position == "CE":
        if ce_sig == 'SELL': 
             place_order(dhan, f"{ce_strike} CE", "SELL", config.QUANTITY, price=ce_ltp)
             current_position = None
             position_strike = None
             print("Exited CE Position.")
             
    elif current_position == "PE":
        if pe_sig == 'SELL':
             place_order(dhan, f"{pe_strike} PE", "SELL", config.QUANTITY, price=pe_ltp)
             current_position = None
             position_strike = None
             print("Exited PE Position.")


def scan_missed_trades(dhan, ce_strike, pe_strike, ce_id, pe_id):
    """
    Scans for trades that would have triggered before bot start time.
    """
    print("Scanning for missed trades today...")
    
    # Define today's market hours so far
    start_time = datetime.now().replace(hour=9, minute=15, second=0, microsecond=0)
    now = datetime.now()
    if now < start_time:
        return # Market hasn't started
        
    # Fetch full day data
    ce_df = fetch_data(dhan, ce_id, is_index=False, from_date_param=start_time.strftime('%Y-%m-%d'))
    pe_df = fetch_data(dhan, pe_id, is_index=False, from_date_param=start_time.strftime('%Y-%m-%d'))
    
    def process_missed(df, strike):
        if df.empty: 
            return
        
        df_st = strategy.get_supertrend(df)
        
        # Dynamic Column Lookup
        st_cols = [c for c in df_st.columns if c.startswith('SUPERT_') and not c.startswith('SUPERTd') and not c.startswith('SUPERTl') and not c.startswith('SUPERTs')]
        st_col = st_cols[0] if st_cols else 'SUPERT_2_2.0'
        
        in_trade = False
        entry_price = 0
        entry_time = ""
        
        for i in range(1, len(df_st)):
             curr = df_st.iloc[i]
             prev = df_st.iloc[i-1]
             
             # Detect Flip to BUY
             if prev[st_col] > prev['close'] and curr[st_col] < curr['close']:
                 # BUY Signal
                 if not in_trade:
                     in_trade = True
                     entry_price = curr['close']
                     entry_time = curr['time'].strftime("%Y-%m-%d %H:%M:%S")
                     trade_time = curr['time']
                     
                     if (now - trade_time).total_seconds() > 300: 
                         trade_logger.log_trade(strike, "BUY", entry_price, config.QUANTITY, status="MISSED", pnl=0, exit_time=entry_time)

             elif prev[st_col] < prev['close'] and curr[st_col] > curr['close']:
                 if in_trade:
                     in_trade = False

    process_missed(ce_df, f"{ce_strike} CE")
    process_missed(pe_df, f"{pe_strike} PE")


def main():
    print("Starting Dhan Trading Bot...")
    if config.DRY_RUN:
        print("⚠️  DRY RUN MODE ACTIVE: No Real Trades Will Be Placed.")
    else:
        print("🚨 LIVE TRADING MODE ACTIVE 🚨")
        
    dhan = authenticate()
    if not dhan: return

    # --- Step 1: Nifty Spot Analysis (5min) ---
    while True:
        try:
            # Update Balance immediately to show connectivity
            try:
                funds = dhan.get_fund_limits()
                balance = funds['data'].get('availablCash', 0) if funds['status'] == 'success' else 0
            except: 
                balance = 0
            
            # Write "Pending" status
            update_dashboard_status(balance, "Scanning...", "Scanning...")
            
            df = fetch_data(dhan, '13', is_index=True)
            if df.empty:
                print("No Index Data. Retrying in 10s...")
                time.sleep(10)
                continue

            # Get today's 09:15 candle
            latest_date = df['time'].max().date()
            todays_data = df[df['time'].dt.date == latest_date]
            session_start_candle = todays_data[
                (todays_data['time'].dt.hour == 9) & 
                (todays_data['time'].dt.minute == 15)
            ]
            
            if session_start_candle.empty:
                print(f"Waiting for 09:15 candle (Current time: {datetime.now().strftime('%H:%M:%S')})...")
                time.sleep(10)
                continue
                
            break # Exit retry loop once found
        except Exception as e:
            print(f"Error in startup loop: {e}. Retrying...")
            time.sleep(10)
        
    first_candle = session_start_candle.iloc[0]
    # Check if 09:15 candle is from TODAY (Safety check)
    if first_candle['time'].date() != datetime.now().date():
        print(f"Warning: Latest data is from {first_candle['time'].date()}, not today.")
        
    levels = strategy.calculate_levels(first_candle['high'], first_candle['low'])
    
    print(f"\nLevels for {first_candle['time'].date()}:")
    print(f"PE_T1 (Support): {levels['PE_T1']:.2f}")
    print(f"CE_T1 (Resistance): {levels['CE_T1']:.2f}")

    # --- Step 2: Strike Selection ---
    ce_strike = strategy.get_closest_strike(levels['PE_T1']) # CE from PE_T1
    pe_strike = strategy.get_closest_strike(levels['CE_T1']) # PE from CE_T1
    expiry = strategy.get_expiry_date()
    
    print(f"\nStrikes Selected (Expiry {expiry}):")
    print(f"CE: {ce_strike} (Based on Support)")
    print(f"PE: {pe_strike} (Based on Resistance)")
    
    # --- Step 3: Get Security IDs ---
    print("\nFetching Security IDs...")
    ce_id = security_lookup.find_option_id(expiry, ce_strike, 'CE')
    pe_id = security_lookup.find_option_id(expiry, pe_strike, 'PE')
    
    if not ce_id or not pe_id:
        print(f"Could not find Security IDs. CE_ID={ce_id}, PE_ID={pe_id}")
        return
        
    print(f"CE ID: {ce_id}")
    print(f"PE ID: {pe_id}")
    
    # --- Step 3.5: Update Dashboard & Scan Missed ---
    # Update with actual strikes
    update_dashboard_status(balance, ce_strike, pe_strike)
    scan_missed_trades(dhan, ce_strike, pe_strike, ce_id, pe_id)

    # --- Step 4: Trade Execution Loop ---
    # Initialize Bot Control to STOPPED (Warmup Mode)
    with open("bot_control.json", "w") as f:
        json.dump({"status": "STOPPED", "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}, f)
    print("\n[WARMUP MODE] Bot initialized. Waiting for START command from Dashboard...")

    while True:
        try:
            # 1. Check Control Status
            bot_status = "STOPPED"
            try:
                if os.path.exists("bot_control.json"):
                    with open("bot_control.json", "r") as f:
                        data = json.load(f)
                        bot_status = data.get("status", "STOPPED")
            except: pass
            
            # 1.5 Check Auto-Stop Time (11:30 AM)
            # If 11:30 reached, force STOP
            now = datetime.now()
            if now.hour == 11 and now.minute >= 30:
                 if bot_status == "RUNNING":
                     print("[TIME ALERT] 11:30 AM reached. Auto-Stopping Bot.")
                     with open("bot_control.json", "w") as f:
                         json.dump({"status": "STOPPED", "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}, f)
                     bot_status = "STOPPED"

            if bot_status == "STOPPED":
                # Warmup / Idle: Just update dashboard status (balance/strikes) but NO TRADING
                # Maybe print a heartbeat every 30s
                print(f"\r[PAUSED] Waiting for Start... ({now.strftime('%H:%M:%S')})", end="")
                
                # Still verify connection/balance to keep dashboard alive?
                # For now, just sleep to save API calls in paused mode
                time.sleep(5) 
                continue
                
            # --- RUNNING MODE ---
            trade_loop(dhan, ce_strike, pe_strike, expiry, ce_id, pe_id)
            time.sleep(60) 
        except KeyboardInterrupt:
            print("Bot Stopped by User.")
            break
        except Exception as e:
            print(f"Error in loop: {e}")
            time.sleep(10)

if __name__ == "__main__":
    main()
