import threading
import time
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from prometheus_client import start_http_server

from app import processing
from app.config import Settings, get_settings
from app.errors import ImageError, ImageTooLarge, ServiceBusy
from app.observability import (
    ACTIVE_JOBS,
    LATENCY,
    OPERATIONS,
    REQUESTS,
    setup_logging,
)
from app.security import PAGE_POLICY, SECURITY_HEADERS, RateLimiter, key_is_valid

STATIC_DIR = Path(__file__).parent / "static"
MULTIPART_OVERHEAD = 64 * 1024

Upload = Annotated[UploadFile, File(description="JPEG, PNG або WebP")]
OutputFormat = Annotated[Literal["original", "jpeg", "png", "webp"], Form()]
Quality = Annotated[int, Form(ge=1, le=95)]
IMAGE_RESPONSE = {
    200: {"content": {"image/jpeg": {}, "image/png": {}, "image/webp": {}}}
}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logger = setup_logging(settings.log_level)
    limiter = RateLimiter(settings.rate_limit_per_minute)
    slots = threading.BoundedSemaphore(settings.max_concurrent_jobs)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        server = None
        if settings.metrics_port:
            server, _thread = start_http_server(settings.metrics_port)
        logger.info("startup", extra={"fields": {"version": settings.app_version}})
        yield
        if server:
            server.shutdown()
        logger.info("shutdown")

    app = FastAPI(
        title="Image Processing Module",
        version=settings.app_version,
        lifespan=lifespan,
    )

    def reject(request: Request) -> JSONResponse | None:
        client = request.client.host if request.client else "unknown"
        if not limiter.allow(client):
            return JSONResponse(
                {"detail": "Перевищено ліміт запитів"}, 429, {"Retry-After": "60"}
            )
        if not key_is_valid(request.headers.get("x-api-key"), settings.api_key):
            return JSONResponse({"detail": "Неправильний або відсутній API-ключ"}, 401)
        if request.method == "POST":
            length = request.headers.get("content-length", "")
            if not length.isdecimal():
                return JSONResponse({"detail": "Потрібен заголовок Content-Length"}, 411)
            if int(length) > settings.max_upload_bytes + MULTIPART_OVERHEAD:
                return JSONResponse(
                    {"detail": f"Файл перевищує {settings.max_upload_mb} МБ"}, 413
                )
        return None

    @app.middleware("http")
    async def observe(request: Request, call_next):
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        failure = None
        response = reject(request) if request.url.path.startswith("/api/") else None
        if response is None:
            try:
                response = await call_next(request)
            except Exception as error:
                failure = error
                response = JSONResponse({"detail": "Внутрішня помилка сервера"}, 500)
        duration = time.perf_counter() - started
        route = getattr(request.scope.get("route"), "path", None)
        route = route or ("rejected" if response.status_code < 500 else "unknown")
        REQUESTS.labels(request.method, route, response.status_code).inc()
        LATENCY.labels(route).observe(duration)
        response.headers["X-Request-ID"] = request_id
        for name, value in SECURITY_HEADERS.items():
            response.headers[name] = value
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Content-Security-Policy"] = PAGE_POLICY
        if not request.url.path.startswith("/health"):
            fields = {
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round(duration * 1000, 1),
                "client": request.client.host if request.client else None,
            }
            log = logger.error if response.status_code >= 500 else logger.info
            log("request", extra={"fields": fields}, exc_info=failure)
        return response

    @app.exception_handler(ImageError)
    async def image_error(_: Request, error: ImageError):
        return JSONResponse({"detail": error.message}, error.status_code)

    def read_upload(file: UploadFile) -> bytes:
        data = file.file.read(settings.max_upload_bytes + 1)
        if len(data) > settings.max_upload_bytes:
            raise ImageTooLarge(f"Файл перевищує {settings.max_upload_mb} МБ")
        return data

    def run(
        operation: str,
        file: UploadFile,
        output_format: str,
        quality: int,
        action: Callable[[Image.Image], Image.Image],
    ) -> Response:
        if not slots.acquire(timeout=10):
            OPERATIONS.labels(operation, "busy").inc()
            raise ServiceBusy("Сервіс перевантажений, повторіть запит пізніше")
        try:
            with ACTIVE_JOBS.track_inprogress():
                image, source_format = processing.open_image(
                    read_upload(file), settings.max_pixels
                )
                source_size = image.size
                chosen = source_format if output_format == "original" else output_format
                image = action(image)
                result = processing.encode(image, chosen, quality)
        except Exception:
            OPERATIONS.labels(operation, "error").inc()
            raise
        finally:
            slots.release()
        OPERATIONS.labels(operation, "success").inc()
        return Response(
            result.content,
            media_type=result.media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{operation}.{result.extension}"',
                "X-Source-Size": f"{source_size[0]}x{source_size[1]}",
                "X-Result-Size": f"{result.width}x{result.height}",
            },
        )

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health/live", tags=["service"])
    def live():
        return {"status": "ok", "version": settings.app_version}

    @app.get("/health/ready", tags=["service"])
    def ready(response: Response):
        available = slots.acquire(blocking=False)
        if available:
            slots.release()
        else:
            response.status_code = 503
        return {"status": "ready" if available else "busy"}

    @app.post("/api/v1/images/resize", tags=["images"], responses=IMAGE_RESPONSE, response_class=Response)
    def resize_image(
        file: Upload,
        width: Annotated[int | None, Form(ge=1)] = None,
        height: Annotated[int | None, Form(ge=1)] = None,
        keep_aspect: Annotated[bool, Form()] = True,
        output_format: OutputFormat = "original",
        quality: Quality = 85,
    ):
        return run(
            "resize",
            file,
            output_format,
            quality,
            lambda image: processing.resize(image, width, height, keep_aspect),
        )

    @app.post("/api/v1/images/crop", tags=["images"], responses=IMAGE_RESPONSE, response_class=Response)
    def crop_image(
        file: Upload,
        x: Annotated[int, Form(ge=0)],
        y: Annotated[int, Form(ge=0)],
        width: Annotated[int, Form(ge=1)],
        height: Annotated[int, Form(ge=1)],
        output_format: OutputFormat = "original",
        quality: Quality = 85,
    ):
        return run(
            "crop",
            file,
            output_format,
            quality,
            lambda image: processing.crop(image, x, y, width, height),
        )

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app
