from dhanhq import dhanhq
import config
import pandas as pd
import os
from datetime import datetime

# Cache the dataframe
_SCRIP_MASTER_DF = None

def load_scrip_master(force_refresh=False):
    global _SCRIP_MASTER_DF
    if _SCRIP_MASTER_DF is not None and not force_refresh:
        return _SCRIP_MASTER_DF

    dhan = dhanhq(config.CLIENT_ID, config.ACCESS_TOKEN)
    print("Loading Security List...")
    try:
        # fetch_security_list returns a DataFrame directly in recent versions based on successful fetch test
        res = dhan.fetch_security_list()
        
        # Verify columns and normalize if needed
        # Expected columns: SEM_SMST_SECURITY_ID, SEM_INSTRUMENT_NAME, SEM_TRADING_SYMBOL, SEM_EXPIRY_DATE, SEM_STRIKE_PRICE, SEM_OPTION_TYPE
        
        # Map known columns if names vary slightly (e.g., whitespace)
        res.columns = [c.strip() for c in res.columns]
        
        _SCRIP_MASTER_DF = res
        print(f"Loaded {_SCRIP_MASTER_DF.shape[0]} securities.")
        return _SCRIP_MASTER_DF
        
    except Exception as e:
        print(f"Error loading security list: {e}")
        return pd.DataFrame()

def find_option_id(expiry_date, strike, option_type, underlying='NIFTY'):
    """
    Finds the Security ID for an Option.
    expiry_date: datetime date object (or string 'YYYY-MM-DD')
    strike: float or int
    option_type: 'CE' or 'PE' (or 'CALL'/'PUT')
    underlying: 'NIFTY' (default)
    """
    df = load_scrip_master()
    if df.empty:
        return None

    # Ensure format
    if isinstance(expiry_date, datetime):
        expiry_date_str = expiry_date.strftime('%Y-%m-%d')
    else:
        expiry_date_str = str(expiry_date)
        
    s_price = float(strike)
    o_type = option_type.upper().strip() # CE/PE
    
    # Filter 1: Instrument Name (OPTIDX)
    # Check column name first
    instr_col = 'SEM_INSTRUMENT_NAME'
    if instr_col not in df.columns:
        # Try finding column that contains 'INSTRUMENT'
        cols = [c for c in df.columns if 'INSTRUMENT' in c]
        if cols: instr_col = cols[0]
        else: 
            print("Instrument column not found")
            return None

    df_filtered = df[df[instr_col] == 'OPTIDX']
    
    # Filter 2: Trading Symbol contains Underlying
    symbol_col = 'SEM_TRADING_SYMBOL' # Contains NIFTY...
    if symbol_col not in df.columns:
        cols = [c for c in df.columns if 'SYMBOL' in c and 'NAME' not in c] # Avoid SM_SYMBOL_NAME if unique
        if cols: symbol_col = cols[0]
        
    # 'SM_SYMBOL_NAME' or 'SEM_TRADING_SYMBOL'. Based on fetch_csv output 'SM_SYMBOL_NAME' existed.
    # Let's try likely candidates.
    
    df_filtered = df_filtered[df_filtered[symbol_col].str.contains(underlying, case=False, na=False)]
    
    # Filter 3: Expiry
    # Need to match expiry date. 
    # Usually 'SEM_EXPIRY_DATE' or 'SEM_EXPIRY_CODE'
    # Format might be '2025-12-23 00:00:00'
    
    expiry_col = 'SEM_EXPIRY_DATE'
    if expiry_col not in df.columns:
         cols = [c for c in df.columns if 'EXPIRY' in c and 'DATE' in c]
         if cols: expiry_col = cols[0]
    
    # Normalize expiry column to YYYY-MM-DD
    # It might be object or datetime.
    # Try string match first
    df_filtered = df_filtered[df_filtered[expiry_col].astype(str).str.contains(expiry_date_str)]
    
    # Filter 4: Strike Price
    strike_col = 'SEM_STRIKE_PRICE'
    if strike_col not in df.columns:
        cols = [c for c in df.columns if 'STRIKE' in c]
        if cols: strike_col = cols[0]

    # Use approximate matching for float
    # df_filtered = df_filtered[df_filtered[strike_col] == s_price]
    # Better: abs diff < 0.1
    df_filtered = df_filtered[abs(df_filtered[strike_col].astype(float) - s_price) < 0.1]
    
    # Filter 5: Option Type
    opt_type_col = 'SEM_OPTION_TYPE'
    if opt_type_col not in df.columns:
        cols = [c for c in df.columns if 'OPTION' in c and 'TYPE' in c]
        if cols: opt_type_col = cols[0]
        
    if opt_type_col in df.columns:
        df_filtered = df_filtered[df_filtered[opt_type_col] == o_type]
    else:
        # Fallback: Check symbol ending with CE/PE?
        # NIFTY 23 DEC 26000 CE
        df_filtered = df_filtered[df_filtered[symbol_col].str.endswith(o_type)]
        
    if not df_filtered.empty:
        # Return ID
        id_col = 'SEM_SMST_SECURITY_ID'
        if id_col not in df.columns:
            cols = [c for c in df.columns if 'SECURITY_ID' in c]
            if cols: id_col = cols[0]
            
        found_id = df_filtered.iloc[0][id_col]
        return str(found_id)
        
    return None

if __name__ == "__main__":
    # Test
    # Load and print columns to debug
    load_scrip_master()
    if _SCRIP_MASTER_DF is not None:
        print(f"Columns found: {_SCRIP_MASTER_DF.columns.tolist()}")
    
    # Test find
    # Next Tuesday is 23 Dec 2025
    # Let's try finding NIFTY 26000 CE for 23 Dec 2025
    # Note: 2025-12-23
    test_id = find_option_id('2025-12-23', 26000, 'CE')
    print(f"Found ID for NIFTY 26000 CE 23-Dec: {test_id}")
