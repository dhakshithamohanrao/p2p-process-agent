import os

# numpy reserves memory for every processor core at import. This project never needs that.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
