import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app

KEY = "test-key-0123456789-abcdefgh"
HEADERS = {"X-API-Key": KEY}


def make_client(**overrides):
    options = {"api_key": KEY, "metrics_port": 0, "rate_limit_per_minute": 1000}
    return TestClient(create_app(Settings(_env_file=None, **(options | overrides))))


@pytest.fixture
def client():
    with make_client() as test_client:
        yield test_client


def picture(size=(400, 200), file_format="PNG", mode="RGB", color="red", **options):
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, file_format, **options)
    return buffer.getvalue()


def send(client, operation, data=None, content=None, headers=HEADERS):
    return client.post(
        f"/api/v1/images/{operation}",
        headers=headers,
        data=data or {},
        files={"file": ("image", content or picture())},
    )


def opened(response):
    return Image.open(io.BytesIO(response.content))


def test_resize_keeps_aspect(client):
    response = send(client, "resize", {"width": 100})
    assert response.status_code == 200
    assert opened(response).size == (100, 50)
    assert response.headers["x-source-size"] == "400x200"


def test_resize_fits_into_box(client):
    response = send(client, "resize", {"width": 300, "height": 50})
    assert opened(response).size == (100, 50)


def test_resize_exact_size(client):
    data = {"width": 120, "height": 110, "keep_aspect": "false"}
    assert opened(send(client, "resize", data)).size == (120, 110)


@pytest.mark.parametrize("data", [{}, {"width": 401}, {"height": 201}, {"width": 0}])
def test_resize_rejects_bad_size(client, data):
    assert send(client, "resize", data).status_code == 422


def test_crop_returns_selected_area(client):
    image = Image.new("RGB", (100, 100), "red")
    image.paste("blue", (50, 50, 100, 100))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    data = {"x": 50, "y": 50, "width": 30, "height": 20}
    result = opened(send(client, "crop", data, buffer.getvalue()))
    assert result.size == (30, 20)
    assert result.getcolors() == [(600, (0, 0, 255))]


@pytest.mark.parametrize(
    "data",
    [
        {"x": 390, "y": 0, "width": 20, "height": 20},
        {"x": -1, "y": 0, "width": 20, "height": 20},
        {"x": 0, "y": 0, "width": 20},
    ],
)
def test_crop_rejects_bad_area(client, data):
    assert send(client, "crop", data).status_code == 422


@pytest.mark.parametrize("target,name", [("jpeg", "JPEG"), ("png", "PNG"), ("webp", "WEBP")])
def test_format_conversion(client, target, name):
    response = send(client, "resize", {"width": 50, "output_format": target})
    assert opened(response).format == name
    assert response.headers["content-type"] == f"image/{target}"


def test_transparent_png_to_jpeg_gets_white_background(client):
    content = picture(mode="RGBA", color=(0, 0, 0, 0))
    response = send(client, "resize", {"width": 50, "output_format": "jpeg"}, content)
    assert opened(response).getpixel((10, 10)) == (255, 255, 255)


def test_metadata_removed_and_orientation_applied(client):
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x010F] = "SecretCamera"
    content = picture(file_format="JPEG", exif=exif)
    response = send(client, "resize", {"width": 100}, content)
    assert opened(response).size == (100, 200)
    assert not opened(response).getexif()
    assert b"SecretCamera" not in response.content


@pytest.mark.parametrize("content", [b"not an image", picture()[:60], picture(file_format="GIF")])
def test_unsupported_content(client, content):
    assert send(client, "resize", {"width": 10}, content).status_code == 415


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}])
def test_key_required(client, headers):
    assert send(client, "resize", {"width": 10}, headers=headers).status_code == 401


def test_upload_size_limit():
    with make_client(max_upload_mb=1) as client:
        response = send(client, "resize", {"width": 10}, b"0" * (2 * 1024 * 1024))
        assert response.status_code == 413


def test_pixel_limit():
    with make_client(max_pixels=10_000) as client:
        assert send(client, "resize", {"width": 10}).status_code == 413


def test_rate_limit():
    with make_client(rate_limit_per_minute=2) as client:
        codes = [send(client, "resize", {"width": 10}).status_code for _ in range(3)]
        assert codes == [200, 200, 429]


def test_short_key_refused():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_key="short")


def test_service_endpoints(client):
    assert client.get("/health/live").json()["status"] == "ok"
    assert client.get("/health/ready").status_code == 200
    page = client.get("/")
    assert "Модуль обробки зображень" in page.text
    assert "default-src 'self'" in page.headers["content-security-policy"]


def test_log_has_no_key(capsys):
    with make_client() as client:
        response = send(client, "resize", {"width": 10})
    output = capsys.readouterr().out
    assert response.headers["x-request-id"] in output
    assert KEY not in output
