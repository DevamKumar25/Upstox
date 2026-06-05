import queue


_FEED_QUEUE = None

def get_feed_queue():
    global _FEED_QUEUE
    if _FEED_QUEUE is None:
        _FEED_QUEUE = queue.Queue()
    return _FEED_QUEUE
