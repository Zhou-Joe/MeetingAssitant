"""GPU device selection — shared by ASR / VAD / speaker models.

funasr's AutoModel defaults to CPU unless told otherwise, so a CUDA GPU goes
unused even with CUDA torch installed. Every model load goes through
pick_device(): "cuda" when torch reports an available NVIDIA GPU (typical
Windows/Linux deploy), else "cpu" (Mac dev boxes — MPS is not supported by
funasr).
"""

import logging

logger = logging.getLogger(__name__)


def pick_device() -> str:
    try:
        import torch

        if torch.cuda.is_available():
            name = torch.cuda.get_device_name(0)
            logger.info("using CUDA device: %s", name)
            return "cuda"
    except Exception as e:  # pragma: no cover — torch optional at import time
        logger.warning("device probe failed (%s); defaulting to cpu", e)
    return "cpu"
