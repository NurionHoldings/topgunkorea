import io

from PIL import Image, ImageOps

CANVAS = (1200, 1600)
THUMB = (400, 534)
PAD = (247, 247, 245)
MAX_BYTES = 15 * 1024 * 1024


def _near_white(rgb: tuple[int, int, int]) -> bool:
    red, green, blue = rgb
    return min(red, green, blue) >= 245 and max(red, green, blue) - min(red, green, blue) <= 12


def _matte(image: Image.Image) -> tuple[Image.Image, bool]:
    pixels = image.load()
    width, height = image.size
    total = width * height
    seen: set[tuple[int, int]] = set()
    queue = [(x, 0) for x in range(width)] + [(x, height - 1) for x in range(width)]
    queue += [(0, y) for y in range(height)] + [(width - 1, y) for y in range(height)]
    background: list[tuple[int, int]] = []
    while queue:
        x, y = queue.pop()
        if (x, y) in seen or x < 0 or y < 0 or x >= width or y >= height:
            continue
        seen.add((x, y))
        if not _near_white(pixels[x, y]):
            continue
        background.append((x, y))
        queue.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    remaining = (total - len(background)) / total
    if remaining < 0.08 or len(background) / total > 0.92:
        return image, False
    output = image.copy()
    painted = output.load()
    for x, y in background:
        painted[x, y] = PAD
    return output, True


def _encode(image: Image.Image, size: tuple[int, int] | None = None) -> bytes:
    frame = image
    if size is not None:
        fitted = image.copy()
        fitted.thumbnail(size, Image.Resampling.LANCZOS)
        frame = Image.new("RGB", size, PAD)
        frame.paste(fitted, ((size[0] - fitted.width) // 2, (size[1] - fitted.height) // 2))
    buffer = io.BytesIO()
    frame.save(buffer, format="WEBP", quality=90, method=6)
    return buffer.getvalue()


def prepare(data: bytes) -> dict:
    if not data or len(data) > MAX_BYTES:
        raise ValueError("파일이 비어 있거나 15MB를 넘습니다.")
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception as exc:
        raise ValueError("이미지로 확인할 수 없습니다.") from exc
    if image.format not in {"JPEG", "PNG", "WEBP"}:
        raise ValueError("JPEG, PNG, WebP만 등록합니다.")
    image = ImageOps.exif_transpose(image).convert("RGB")
    if image.width < 64 or image.height < 64:
        raise ValueError("해상도가 낮아 등록할 수 없습니다.")
    source_center = image.getpixel((image.width // 2, image.height // 2))
    matted, removed = _matte(image)
    fitted = matted.copy()
    fitted.thumbnail((1120, 1520), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", CANVAS, PAD)
    offset = ((CANVAS[0] - fitted.width) // 2, (CANVAS[1] - fitted.height) // 2)
    canvas.paste(fitted, offset)
    canvas_center = canvas.getpixel((offset[0] + fitted.width // 2, offset[1] + fitted.height // 2))
    webp = _encode(canvas)
    thumb = _encode(canvas, THUMB)
    detail = _encode(canvas)
    return {
        "webp": webp,
        "thumbnail": thumb,
        "detail": detail,
        "backgroundRemoved": removed,
        "backgroundMethod": "edge-near-white-matte" if removed else "skipped",
        "colorSampleUnchanged": canvas_center == source_center,
        "sourceCenter": list(source_center),
        "canvasCenter": list(canvas_center),
        "imageModel": False,
    }
