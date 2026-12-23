import time
from ai_client import client

start = time.time()
for m in client.models.list():
    if "generateContent" in (m.supported_actions or []):
        print(m.name)
print(f"Took {time.time() - start:.1f} seconds")