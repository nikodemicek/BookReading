import os
from time import perf_counter

import redis
from rq import Worker, Queue, Connection
from loguru import logger


listen = ['default']

redis_url = os.environ.get('REDIS_URL')


conn = redis.from_url(redis_url)


def _warmup_models():
    started_at = perf_counter()
    logger.info("Initializing detection and OCR models")
    from app.object_detector import warmup_model
    from app.text_detector import warmup_ocr

    warmup_model()
    warmup_ocr()
    logger.info(
        "Model initialization completed: duration_seconds={:.3f}",
        perf_counter() - started_at,
    )


if __name__ == '__main__':
    _warmup_models()
    with Connection(conn):
        worker = Worker(map(Queue, listen))
        worker.work()
