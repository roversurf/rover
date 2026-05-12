import logging
import os
import time
from datetime import datetime

# logs/ klasörünü oluştur
_log_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs')
os.makedirs(_log_dir, exist_ok=True)

# Logger kur
_logger = logging.getLogger('rover_search')
_logger.setLevel(logging.DEBUG)

if not _logger.handlers:
    _fh = logging.FileHandler(os.path.join(_log_dir, 'search.log'), encoding='utf-8')
    _fh.setFormatter(logging.Formatter('%(message)s'))
    _logger.addHandler(_fh)
    _logger.propagate = False


class _FlushHandler(logging.FileHandler):
    """Handler that flushes on every write"""
    def emit(self, record):
        super().emit(record)
        self.flush()


# Eski handler'ı kaldır, flush eden handler koy
for h in _logger.handlers[:]:
    _logger.removeHandler(h)

_fh2 = _FlushHandler(os.path.join(_log_dir, 'search.log'), encoding='utf-8')
_fh2.setFormatter(logging.Formatter('%(message)s'))
_logger.addHandler(_fh2)
_logger.propagate = False


def slog(msg: str):
    """logs/search.log dosyasına bir satır yaz - anında flush"""
    _logger.info(msg)
