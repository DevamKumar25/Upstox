# marketdata/services/command_queue.py
import asyncio

_CMD_QUEUE = None

def get_command_queue():
    global _CMD_QUEUE
    if _CMD_QUEUE is None:
        _CMD_QUEUE = asyncio.Queue()
    return _CMD_QUEUE
