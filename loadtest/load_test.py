import argparse
import io
import json
import os
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
from PIL import Image


def sample() -> bytes:
    gradient = Image.linear_gradient("L").resize((1920, 1080))
    noise = Image.effect_noise((1920, 1080), 40)
    image = Image.merge("RGB", (gradient, noise, gradient.transpose(Image.Transpose.ROTATE_180)))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=90)
    return buffer.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--requests", type=int, default=500)
    parser.add_argument("--users", type=int, default=10)
    options = parser.parse_args()
    headers = {"X-API-Key": os.environ["API_KEY"]}
    content = sample()
    operations = [
        ("resize", {"width": "800"}),
        ("crop", {"x": "200", "y": "100", "width": "800", "height": "600"}),
    ]

    with httpx.Client(base_url=options.url, headers=headers, timeout=60) as client:

        def call(number: int) -> tuple[int, float]:
            name, data = operations[number % 2]
            started = time.perf_counter()
            response = client.post(
                f"/api/v1/images/{name}",
                data=data,
                files={"file": ("load.jpg", content, "image/jpeg")},
            )
            return response.status_code, (time.perf_counter() - started) * 1000

        started = time.perf_counter()
        with ThreadPoolExecutor(options.users) as pool:
            results = list(pool.map(call, range(options.requests)))
        elapsed = time.perf_counter() - started

    times = sorted(duration for _, duration in results)
    statuses: dict[str, int] = {}
    for status, _ in results:
        statuses[str(status)] = statuses.get(str(status), 0) + 1
    report = {
        "requests": options.requests,
        "users": options.users,
        "file_kb": round(len(content) / 1024),
        "statuses": statuses,
        "seconds": round(elapsed, 2),
        "requests_per_second": round(options.requests / elapsed, 1),
        "mean_ms": round(statistics.mean(times), 1),
        "median_ms": round(statistics.median(times), 1),
        "p95_ms": round(times[int(len(times) * 0.95) - 1], 1),
        "max_ms": round(times[-1], 1),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
