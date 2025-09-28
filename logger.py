import time
from datetime import datetime

timestamp = datetime.now().strftime("%Y-%m-%d_%A_%H-%M-%S")
log_file = f"conversation_{timestamp}.txt"
start_time = time.time()

with open(log_file, "a", encoding="utf-8") as f:
    f.write("=== Conversation Started ===\n")
    f.write(f"Date: {datetime.now().strftime('%B %d, %Y (%A)')}\n")
    f.write(f"Time: {datetime.now().strftime('%I:%M:%S %p')}\n")
    f.write("=============================\n\n")

def log_entry(role, text):
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().strftime('%I:%M:%S %p')}] {role}: {text}\n")

def close_log():
    duration = time.time() - start_time
    minutes, seconds = divmod(int(duration), 60)
    with open(log_file, "a", encoding="utf-8") as f:
        f.write("\n=== Conversation Ended ===\n")
        f.write(f"Duration: {minutes:02d}:{seconds:02d}\n")
        f.write("===========================\n")
