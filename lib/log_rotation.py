import os
import gzip
import shutil
from datetime import datetime

def rotate_log(log_path: str):
    if not os.path.exists(log_path):
        return

    # Do nothing if file is empty
    if os.path.getsize(log_path) == 0:
        return

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    base, ext = os.path.splitext(log_path)
    archive_path = f"{base}.{timestamp}{ext}.gz"

    try:
        with open(log_path, 'rb') as f_in:
            with gzip.open(archive_path, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)
        
        # Truncate the file securely to preserve file descriptors if needed
        with open(log_path, 'w') as f:
            pass
    except Exception as e:
        print(f"Error rotating log {log_path}: {e}")
