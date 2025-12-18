import pandas as pd
import pandas_ta as ta
from datetime import datetime, timedelta

def calculate_levels(session_high, session_low):
    """
    Calculates CE/PE Entry and Target levels based on Session High/Low.
    Ported from 'indicator.pine'.
    """
    difference = session_high - session_low
    
    levels = {
        # CE Entry (Green Line)
        "CE_ENTRY": session_high,
        # PE Entry (Red Line)
        "PE_ENTRY": session_low,
        
        # CE Targets (Above CE Entry)
        "CE_T1": session_high + 0.760 * difference,
        "CE_T2": session_high + 1.250 * difference,
        "CE_T3": session_high + 1.860 * difference,
        "CE_T4": session_high + 2.460 * difference,
        
        # PE Targets (Below PE Entry)
        "PE_T1": session_low - 0.760 * difference,
        "PE_T2": session_low - 1.250 * difference,
        "PE_T3": session_low - 1.860 * difference,
        "PE_T4": session_low - 2.460 * difference,

        "DIFFERENCE": difference
    }
    return levels

def get_supertrend(df, length=2, multiplier=2):
    """
    Calculates Supertrend using pandas_ta.
    """
    if df.empty:
        return df
    
    # pandas_ta supertrend returns 3 columns: SUPERT_length_multiplier, SUPERTd_..., SUPERTl_...
    supertrend = df.ta.supertrend(length=length, multiplier=multiplier)
    
    # Rename for easier access appropriately if needed, but standard names are usually fine.
    # We'll just return the concatenated dataframe for now.
    return pd.concat([df, supertrend], axis=1)

def get_closest_strike(price, step=50):
    """
    Rounds price to the nearest strike price based on step (50 for NIFTY).
    """
    return round(price / step) * step

def get_expiry_date(date_obj=None):
    """
    Returns the current weekly expiry date relative to date_obj.
    Logic: Find next Tuesday (1). If today is Tuesday, return today.
    """
    if date_obj is None:
        today = datetime.now().date()
    else:
        # data_obj might be datetime or date
        if isinstance(date_obj, datetime):
            today = date_obj.date()
        else:
            today = date_obj # Assume date
            
    # 0=Monday, 1=Tuesday, ..., 6=Sunday
    target_day = 1 # Tuesday
    
    days_ahead = target_day - today.weekday()
    if days_ahead < 0: # Target day already happened this week
        days_ahead += 7
    
    next_expiry = today + timedelta(days=days_ahead)
    return next_expiry

def check_supertrend_signal(df):
    """
    Checks for Supertrend Signal on the latest closed candle.
    Returns: 'BUY', 'SELL', or 'HOLD'
    """
    if df.empty or 'SUPERT_10_3.0' not in df.columns:
        return 'HOLD'
    
    # We look at the latest closed candle (-1)
    # The 'close' vs 'SUPERT...'
    
    # Determine the column name. pandas_ta usually creates SUPERT_{length}_{multiplier}
    # and SUPERTd... (direction: 1 for up, -1 for down).
    
    # Let's find the exact column name dynamically if possible, or assume default.
    st_col = 'SUPERT_2_2.0'
    direction_col = 'SUPERTd_2_2.0' # 1 = Buy, -1 = Sell
    
    if direction_col not in df.columns:
        # Fallback search
        cols = [c for c in df.columns if c.startswith('SUPERTd')]
        if cols:
            direction_col = cols[0]
        else:
            return 'HOLD'

    latest = df.iloc[-1]
    direction = latest[direction_col]
    
    if direction == 1:
        return 'BUY'
    elif direction == -1:
        return 'SELL'
        
    return 'HOLD'
    """
    Returns the market condition label based on the difference.
    """
    if 0 <= difference <= 130:
        return "WAIT FOR ONE-SIDED TRADE"
    elif 130 < difference <= 145:
        return "CAN BE SL HUNTING DAY"
    elif 145 < difference <= 190:
        return "WAIT FOR RETRACEMENT"
    elif 190 < difference <= 250:
        return "WAIT FOR ONE-SIDED"
    elif difference > 250:
        return "BREAKOUT OR SIDEWAYS"
    return "UNKNOWN"
