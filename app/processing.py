import io
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from app.errors import ImageError, ImageTooLarge, UnsupportedImage

FORMATS = {
    "jpeg": ("JPEG", "image/jpeg", "jpg"),
    "png": ("PNG", "image/png", "png"),
    "webp": ("WEBP", "image/webp", "webp"),
}


@dataclass(frozen=True)
class Result:
    content: bytes
    media_type: str
    extension: str
    width: int
    height: int


def open_image(data: bytes, max_pixels: int) -> tuple[Image.Image, str]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            source = Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"])
        if source.width * source.height > max_pixels:
            raise ImageTooLarge(f"Зображення перевищує ліміт {max_pixels} пікселів")
        if getattr(source, "is_animated", False):
            raise UnsupportedImage("Анімовані зображення не підтримуються")
        source_format = "jpeg" if source.format == "MPO" else source.format.lower()
        source.load()
        ImageOps.exif_transpose(source, in_place=True)
        return source, source_format
    except ImageError:
        raise
    except Image.DecompressionBombError as error:
        raise ImageTooLarge(f"Зображення перевищує ліміт {max_pixels} пікселів") from error
    except UnidentifiedImageError as error:
        raise UnsupportedImage("Підтримуються лише файли JPEG, PNG і WebP") from error
    except (OSError, SyntaxError, ValueError) as error:
        raise UnsupportedImage("Файл пошкоджений або не є зображенням") from error


def target_size(
    current: tuple[int, int], width: int | None, height: int | None, keep_aspect: bool
) -> tuple[int, int]:
    source_width, source_height = current
    if width is None and height is None:
        raise ImageError("Вкажіть width, height або обидва параметри")
    if (width or 0) > source_width or (height or 0) > source_height:
        raise ImageError(
            f"Модуль лише зменшує зображення: поточний розмір {source_width}x{source_height}"
        )
    if not keep_aspect:
        return width or source_width, height or source_height
    ratio = min(
        width / source_width if width else 1,
        height / source_height if height else 1,
    )
    return max(1, round(source_width * ratio)), max(1, round(source_height * ratio))


def resize(
    image: Image.Image, width: int | None, height: int | None, keep_aspect: bool
) -> Image.Image:
    size = target_size(image.size, width, height, keep_aspect)
    if image.mode == "P":
        image = image.convert("RGBA" if "transparency" in image.info else "RGB")
    return image.resize(size, Image.Resampling.LANCZOS)


def crop(image: Image.Image, x: int, y: int, width: int, height: int) -> Image.Image:
    if x + width > image.width or y + height > image.height:
        raise ImageError(
            f"Область обрізки виходить за межі зображення {image.width}x{image.height}"
        )
    return image.crop((x, y, x + width, y + height))


def flatten(image: Image.Image) -> Image.Image:
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        layer = image if image.mode == "RGBA" else image.convert("RGBA")
        background = Image.new("RGB", layer.size, "white")
        background.paste(layer, mask=layer.getchannel("A"))
        return background
    return image if image.mode in ("RGB", "L") else image.convert("RGB")


def encode(image: Image.Image, output_format: str, quality: int) -> Result:
    pillow_format, media_type, extension = FORMATS[output_format]
    options = {}
    if output_format == "jpeg":
        image = flatten(image)
        options = {"quality": quality, "progressive": True}
    elif output_format == "webp":
        options = {"quality": quality}
    profile = image.info.get("icc_profile")
    if profile and image.mode in ("RGB", "RGBA"):
        options["icc_profile"] = profile
    image.info = {
        key: value for key, value in image.info.items() if key == "transparency"
    }
    buffer = io.BytesIO()
    image.save(buffer, pillow_format, **options)
    return Result(buffer.getvalue(), media_type, extension, image.width, image.height)
