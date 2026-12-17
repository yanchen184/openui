"""/openui/<name>.svg 佔位圖示的 SVG 內容；預覽路由與發佈時轉 inline 共用。"""

import html
from pathlib import Path
from typing import Optional, Tuple

QUESTION_SVG = (Path(__file__).parent / "assets" / "question.svg").read_text()


def _dimensions(name: str) -> Tuple[int, int]:
    dims = name.split("x")
    try:
        if len(dims) == 2:
            return int(dims[0]), int(dims[1])
        if name.isdigit():
            return int(name), int(name)
    except ValueError:
        pass
    return 24, 24


def placeholder_svg(name: str, text: Optional[str]) -> str:
    """有 text 時畫 text（超過 2 字改畫 ℹ️），沒有 text 回問號圖示。"""
    if not text:
        return QUESTION_SVG
    width, height = _dimensions(name)
    glyph = html.escape(text if len(text) <= 2 else "ℹ️")
    return f"""<svg width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg">
            <text x="50%" y="50%" font-size="{int(width * 0.9)}" text-anchor="middle" alignment-baseline="central">{glyph}</text>
        </svg>
        """
