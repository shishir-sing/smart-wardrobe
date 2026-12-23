import os
import numpy as np
from ai_client import client

EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-2")


def embed_texts(texts):
    vectors = []
    for text in texts:
        response = client.models.embed_content(model=EMBED_MODEL, contents=text)
        vectors.append(np.array(response.embeddings[0].values, dtype=np.float32))
    return vectors


def to_blob(vector):
    return vector.astype(np.float32).tobytes()


def from_blob(blob):
    return np.frombuffer(blob, dtype=np.float32)


def cosine_similarity(query, matrix):
    query = query / np.linalg.norm(query)
    matrix = matrix / np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix @ query