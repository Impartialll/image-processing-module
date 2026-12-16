import io
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import httpx
from PIL import Image

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
buffer = io.BytesIO()
Image.new("RGBA", (4000, 4000), (9, 200, 30, 100)).save(buffer, "PNG")


def call(number: int) -> int:
    response = httpx.post(
        f"{url}/api/v1/images/resize",
        headers={"X-API-Key": os.environ["API_KEY"]},
        data={"width": "3999", "output_format": ("jpeg", "png")[number % 2]},
        files={"file": ("limit.png", buffer.getvalue(), "image/png")},
        timeout=120,
    )
    return response.status_code


with ThreadPoolExecutor(6) as pool:
    print(list(pool.map(call, range(12))))
