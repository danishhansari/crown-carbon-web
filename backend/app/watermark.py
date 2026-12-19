from io import BytesIO
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, ImageOps


LOGO_PATH = Path(__file__).resolve().parents[2] / "public" / "crown-carbon-brush.png"
FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


def brand_photo(data: bytes, mime_type: str) -> bytes:
    with Image.open(LOGO_PATH) as source_logo:
        logo = source_logo.convert("RGBA")
    try:
        with Image.open(BytesIO(data), formats=list(FORMATS.values())) as source:
            frame_count = getattr(source, "n_frames", 1)
            if source.width * source.height * frame_count > 32_000_000 or frame_count > 200:
                raise HTTPException(413, "Choose a smaller image.")
            frames = []
            durations = []
            width, height = ImageOps.exif_transpose(source).size
            margin = max(1, min(width, height) // 45)
            scale = min(width / (5 * logo.width), height / (9 * logo.height))
            mark = logo.resize((max(1, round(logo.width * scale)),
                                max(1, round(logo.height * scale))), Image.Resampling.LANCZOS)
            pad = max(1, mark.width // 28)
            badge = Image.new("RGBA", (mark.width + 2 * pad, mark.height + 2 * pad), (255, 255, 255, 175))
            badge.alpha_composite(mark, (pad, pad))
            for index in range(frame_count):
                source.seek(index)
                frame = ImageOps.exif_transpose(source).convert("RGBA")
                frame.alpha_composite(badge, (max(0, width - badge.width - margin),
                                              max(0, height - badge.height - margin)))
                frames.append(frame.convert("RGB") if mime_type == "image/jpeg" else frame)
                durations.append(source.info.get("duration", 0))
            options = {"quality": 90} if mime_type != "image/png" else {}
            if len(frames) > 1 and mime_type != "image/jpeg":
                options.update(save_all=True, append_images=frames[1:], duration=durations,
                               loop=source.info.get("loop", 0))
            output = BytesIO()
            frames[0].save(output, format=FORMATS[mime_type], **options)
            return output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise HTTPException(422, "Choose a readable JPEG, PNG or WebP photo.") from error
