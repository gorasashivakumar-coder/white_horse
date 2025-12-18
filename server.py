from flask import Flask, render_template, jsonify
import pandas as pd
import trade_logger
import os

app = Flask(__name__)

@app.route('/')
def home():
    return render_template('index.html')

from flask import request
from datetime import datetime

@app.route('/api/update_token', methods=['POST'])
def update_token():
    try:
        data = request.json
        new_token = data.get('token')
        if not new_token:
            return jsonify({"status": "error", "message": "Token is empty"}), 400
            
        # Read config.py
        with open('config.py', 'r') as f:
            lines = f.readlines()
            
        # Update ACCESS_TOKEN line
        new_lines = []
        updated = False
        for line in lines:
            if line.strip().startswith('ACCESS_TOKEN'):
                new_lines.append(f'ACCESS_TOKEN = "{new_token}"\n')
                updated = True
            else:
                new_lines.append(line)
        
        if not updated:
             # Append if not found
             new_lines.append(f'\nACCESS_TOKEN = "{new_token}"\n')
             
        with open('config.py', 'w') as f:
            f.writelines(new_lines)
            
        return jsonify({"status": "success", "message": "Token updated in config.py"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/bot_status', methods=['GET'])
def get_bot_status():
    try:
        status = "STOPPED"
        if os.path.exists("bot_control.json"):
            with open("bot_control.json", "r") as f:
                data = json.load(f)
                status = data.get("status", "STOPPED")
        return jsonify({"status": status})
    except:
        return jsonify({"status": "STOPPED"})

@app.route('/api/toggle_bot', methods=['POST'])
def toggle_bot():
    try:
        # Read current
        current_status = "STOPPED"
        if os.path.exists("bot_control.json"):
             with open("bot_control.json", "r") as f:
                data = json.load(f)
                current_status = data.get("status", "STOPPED")
        
        # Toggle
        new_status = "RUNNING" if current_status == "STOPPED" else "STOPPED"
        
        with open("bot_control.json", "w") as f:
            json.dump({"status": new_status, "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}, f)
            
        return jsonify({"status": "success", "new_state": new_status})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/data')
def get_data():
    # Read Dashboard Status (Balance, Strikes)
    status_data = {"balance": 0, "ce_strike": "N/A", "pe_strike": "N/A"}
    if os.path.exists("dashboard_data.json"):
        try:
            with open("dashboard_data.json", "r") as f:
                status_data = json.load(f)
        except: pass

    df = trade_logger.get_trades()
    if df.empty:
        return jsonify({
            "open_positions": [], "history": [], "missed_trades": [], "pnl": 0.0,
            "balance": status_data['balance'],
            "ce_strike": status_data['ce_strike'],
            "pe_strike": status_data['pe_strike']
        })
    
    # Filter for today
    today_str = datetime.now().strftime('%Y-%m-%d')
    try:
        df['timestamp'] = df['timestamp'].astype(str)
        df_today = df[df['timestamp'].str.startswith(today_str)]
        df = df_today if not df_today.empty else pd.DataFrame() # If today empty, show nothing? Or past? Stick to today.
    except:
         pass
        
    trades_processed = []
    missed_trades = []
    open_positions = {}
    running_pnl = 0.0
    
    for i, row in df.iterrows():
        try:
            ts = row['timestamp']
            strike = row['strike']
            side = row['type']
            price = float(row['price'])
            qty = int(row['quantity'])
            status = row.get('status', 'OPEN')
            
            # Missed Trades Logic
            if status == "MISSED":
                 missed_trades.append({
                     "time": ts,
                     "strike": strike,
                     "entry": price,
                     "qty": qty,
                     "status": "MISSED"
                 })
                 continue

            # Regular Logic
            if side == 'BUY':
                open_positions[strike] = {
                    'entry_price': price,
                    'qty': qty,
                    'entry_time': ts,
                    'strike': strike
                }
            elif side == 'SELL':
                if strike in open_positions:
                    entry = open_positions.pop(strike)
                    entry_price = entry['entry_price']
                    points = price - entry_price
                    trade_pnl = points * qty
                    
                    trades_processed.append({
                        "time": ts,
                        "strike": strike,
                        "entry": entry_price,
                        "exit": price,
                        "qty": qty,
                        "pnl": trade_pnl
                    })
                    running_pnl += trade_pnl
        except:
            pass
            
    open_list = list(open_positions.values())
    
    return jsonify({
        "open_positions": open_list,
        "history": trades_processed[::-1],
        "missed_trades": missed_trades[::-1],
        "pnl": running_pnl,
        "total_trades": len(trades_processed),
        "open_count": len(open_list),
        "balance": status_data['balance'],
        "ce_strike": status_data['ce_strike'],
        "pe_strike": status_data['pe_strike']
    })

if __name__ == '__main__':
    # Disable reloader to prevent creating child processes that might die in background
    app.run(debug=True, use_reloader=False, host='0.0.0.0', port=5000)
