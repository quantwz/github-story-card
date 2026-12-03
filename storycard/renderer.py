"""Card rendering using Pillow."""

import io
import requests
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


CARD_WIDTH = 1080
CARD_HEIGHT = 1920

BG_COLOR = (47, 224, 106)
TEXT_COLOR = (0, 0, 0)
GRID_EMPTY_COLOR = (40, 200, 90)
GRID_LEVEL_COLORS = [
    (40, 200, 90),
    (60, 210, 100),
    (80, 220, 110),
    (120, 230, 130),
    (180, 240, 180),
]
AVATAR_BG_COLOR = (255, 255, 255)
LINE_COLOR = (30, 180, 80)


def get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Get a font at the specified size."""
    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold 
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold 
        else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf" if bold 
        else "/usr/share/fonts/TTF/DejaVuSans.ttf",
    ]
    
    for font_path in font_paths:
        if Path(font_path).exists():
            return ImageFont.truetype(font_path, size)
    
    return ImageFont.load_default()


def download_avatar(url: str | None, size: int = 100) -> Image.Image | None:
    """Download and resize user avatar."""
    if not url:
        return None
    
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        img = Image.open(io.BytesIO(response.content))
        img = img.convert("RGBA")
        img = img.resize((size, size), Image.Resampling.LANCZOS)
        return img
    except Exception:
        return None


def create_placeholder_avatar(size: int = 100) -> Image.Image:
    """Create a placeholder avatar with a simple pattern."""
    img = Image.new("RGBA", (size, size), AVATAR_BG_COLOR)
    draw = ImageDraw.Draw(img)
    
    block_size = size // 8
    colors = [(100, 100, 200), (130, 130, 220)]
    
    pattern = [
        [0, 0, 1, 1, 1, 1, 0, 0],
        [0, 1, 1, 0, 0, 1, 1, 0],
        [1, 1, 0, 0, 0, 0, 1, 1],
        [1, 0, 0, 0, 0, 0, 0, 1],
        [1, 0, 0, 0, 0, 0, 0, 1],
        [1, 1, 0, 0, 0, 0, 1, 1],
        [0, 1, 1, 0, 0, 1, 1, 0],
        [0, 0, 1, 1, 1, 1, 0, 0],
    ]
    
    for y, row in enumerate(pattern):
        for x, val in enumerate(row):
            if val:
                draw.rectangle(
                    [x * block_size, y * block_size,
                     (x + 1) * block_size - 1, (y + 1) * block_size - 1],
                    fill=colors[0]
                )
    
    return img


def draw_rounded_rect(
    draw: ImageDraw.Draw,
    xy: tuple[int, int, int, int],
    radius: int,
    fill: tuple[int, int, int],
):
    """Draw a rounded rectangle."""
    x1, y1, x2, y2 = xy
    draw.rectangle([x1 + radius, y1, x2 - radius, y2], fill=fill)
    draw.rectangle([x1, y1 + radius, x2, y2 - radius], fill=fill)
    draw.ellipse([x1, y1, x1 + 2 * radius, y1 + 2 * radius], fill=fill)
    draw.ellipse([x2 - 2 * radius, y1, x2, y1 + 2 * radius], fill=fill)
    draw.ellipse([x1, y2 - 2 * radius, x1 + 2 * radius, y2], fill=fill)
    draw.ellipse([x2 - 2 * radius, y2 - 2 * radius, x2, y2], fill=fill)


def render_card(stats: dict[str, Any], output_path: str):
    """
    Render the story card to a PNG file.
    
    Args:
        stats: Computed statistics from compute_stats()
        output_path: Path to save the PNG file
    """
    img = Image.new("RGB", (CARD_WIDTH, CARD_HEIGHT), BG_COLOR)
    draw = ImageDraw.Draw(img)
    
    font_title = get_font(80, bold=True)
    font_subtitle = get_font(36)
    font_section = get_font(28)
    font_value = get_font(48, bold=True)
    font_small = get_font(32)
    font_number = get_font(160, bold=True)
    font_label_small = get_font(26)
    
    padding = 60
    y = padding + 20
    
    avatar_size = 120
    avatar = download_avatar(stats.get("avatar_url"), avatar_size)
    if avatar is None:
        avatar = create_placeholder_avatar(avatar_size)
    
    avatar_x = padding
    avatar_y = y
    
    avatar_bg = Image.new("RGBA", (avatar_size + 10, avatar_size + 10), AVATAR_BG_COLOR)
    img.paste(avatar_bg, (avatar_x - 5, avatar_y - 5))
    img.paste(avatar, (avatar_x, avatar_y), avatar if avatar.mode == "RGBA" else None)
    
    text_x = avatar_x + avatar_size + 40
    draw.text(
        (text_x, y + 10),
        f"My {stats['year']}",
        font=font_title,
        fill=TEXT_COLOR,
    )
    
    draw.text(
        (text_x, y + 90),
        f"@{stats['username']}",
        font=font_subtitle,
        fill=TEXT_COLOR,
    )
    
    y += 180
    
    grid = stats.get("contribution_grid", [])
    if grid:
        grid_x = padding
        grid_y = y + 30
        cell_size = 16
        cell_gap = 3
        
        num_weeks = min(len(grid), 52)
        for week_idx in range(num_weeks):
            week = grid[week_idx]
            for day_idx, level in enumerate(week[:7]):
                x = grid_x + week_idx * (cell_size + cell_gap)
                dy = grid_y + day_idx * (cell_size + cell_gap)
                color = GRID_LEVEL_COLORS[min(level, len(GRID_LEVEL_COLORS) - 1)]
                draw.rectangle(
                    [x, dy, x + cell_size - 1, dy + cell_size - 1],
                    fill=color,
                )
        
        y = grid_y + 7 * (cell_size + cell_gap) + 60
    
    section_y = y + 30
    
    draw.text((padding, section_y), "TOP LANGUAGES", font=font_section, fill=TEXT_COLOR)
    
    languages = stats.get("top_languages", [])
    for i, lang in enumerate(languages[:3]):
        lang_y = section_y + 50 + i * 60
        draw.text((padding, lang_y), f"{i + 1}", font=font_small, fill=TEXT_COLOR)
        draw.text((padding + 40, lang_y), lang, font=font_value, fill=TEXT_COLOR)
    
    peak_x = CARD_WIDTH // 2 + 40
    draw.text((peak_x, section_y), "PEAK MOMENTS", font=font_section, fill=TEXT_COLOR)
    
    draw.text((peak_x, section_y + 50), stats.get("best_month", "January"), font=font_value, fill=TEXT_COLOR)
    draw.text((peak_x, section_y + 100), "Best month", font=font_label_small, fill=TEXT_COLOR)
    
    draw.text((peak_x, section_y + 150), stats.get("best_day", "Mondays"), font=font_value, fill=TEXT_COLOR)
    draw.text((peak_x, section_y + 200), "Best day", font=font_label_small, fill=TEXT_COLOR)
    
    y = section_y + 280
    
    stats_data = [
        ("COMMITS", str(stats.get("total_commits", 0))),
        ("DAY STREAK", str(stats.get("longest_streak", 0))),
        ("STARS EARNED", str(stats.get("stars_earned", 0))),
        ("PULL REQUESTS", str(stats.get("pull_requests", 0))),
        ("CODE REVIEWS", str(stats.get("reviews", 0))),
    ]
    
    for label, value in stats_data:
        draw.line([(padding, y), (CARD_WIDTH - padding, y)], fill=LINE_COLOR, width=2)
        y += 35
        
        draw.text((padding, y), label, font=font_section, fill=TEXT_COLOR)
        
        value_bbox = draw.textbbox((0, 0), value, font=font_number)
        value_width = value_bbox[2] - value_bbox[0]
        draw.text(
            (CARD_WIDTH - padding - value_width, y - 25),
            value,
            font=font_number,
            fill=TEXT_COLOR,
        )
        
        y += 185
    
    footer_y = CARD_HEIGHT - 70
    draw.text(
        (padding, footer_y),
        "Generated with storycard",
        font=font_label_small,
        fill=TEXT_COLOR,
    )
    
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, "PNG")
