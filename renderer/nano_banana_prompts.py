"""
Nano Banana (Gemini imagen) 的 prompt 庫。

Path B 用 LAYOUT_PROMPT 產生空版（無文字）。
Path C 用 FULL_GENERATION_PROMPT 一次到位（含文字，實驗用）。
"""

# ── Path B：空版（無文字）────────────────────────────────────────
LAYOUT_PROMPT_BASE = """Generate a blank traditional Chinese ceremonial paper layout template.
DO NOT include any Chinese text, characters, names, calligraphy strokes, or readable writing of any kind.
Output a purely decorative ornamental frame layout.

Composition (A4 landscape, 3508x2480 pixels):
- Beige / cream aged paper texture as background, faint subtle ink wash gradient
- A decorative double-line square frame in the upper-left area
  (approximately 8% from left edge, 7% from top edge, sized about 12% of canvas width)
  This frame is for a single large calligraphy character to be overlaid later — leave it empty
- A subtle vertical rectangular ornamental area in the left panel (~25% of canvas width)
  with refined classical Chinese border motifs along the edges
- A horizontal accent at the very top (~5% height) in dark crimson/vermillion
  as a reserved header band — completely empty, no text
- The right 75% of canvas: wide open area, very light, for text overlay
  faint horizontal guide lines acceptable but no text
- Bottom 35% of right area: slightly different tone to suggest family section boundary
- Corner ornaments: subtle scrollwork or traditional Chinese wave/cloud motifs
- Optional: faint ink wash landscape silhouette at far edges (mountains, mist)
  purely as background texture, very low opacity

Mood: solemn, refined, classical Chinese elegance (莊嚴典雅)
Color palette: cream/ivory/buff background, dark brown ink accents, crimson accent band

CRITICAL — ABSOLUTE REQUIREMENTS:
- Zero Chinese characters, zero Asian script, zero calligraphy marks
- No human figures, no animals, no modern objects
- No text of any language anywhere in the image
- The left frame box MUST be visually distinct and empty
- High enough contrast that dark text overlaid later will be readable
"""

LAYOUT_PROMPT_MOUNTAIN = LAYOUT_PROMPT_BASE + """
Additional style: Include a very faint, low-opacity ink wash mountain landscape
silhouette at the background edges (sides and bottom), Chinese landscape painting style (山水畫).
Overall tone: cool green-grey for mountain_green, warm amber-brown for mountain_warm.
"""

LAYOUT_PROMPT_LOTUS = LAYOUT_PROMPT_BASE + """
Additional style: Include subtle lotus flower motifs (蓮花) at corners and edges.
Gold accent lines along border frames.
The square frame in upper-left should have a circular inner border (圓形框).
Overall tone: warm ivory with gold accents, slightly more ornate than standard.
"""

# 依 template_id 選 prompt
LAYOUT_PROMPTS = {
    "mountain_green": LAYOUT_PROMPT_MOUNTAIN + "\nTone: cool green-grey ink wash palette.\n",
    "mountain_warm":  LAYOUT_PROMPT_MOUNTAIN + "\nTone: warm amber-brown ink wash palette.\n",
    "lotus_gold":     LAYOUT_PROMPT_LOTUS,
}

# ── Path C：全文字（實驗用）─────────────────────────────────────
FULL_GENERATION_PROMPT = """You are recreating a traditional Chinese obituary notice (訃聞) in the style shown
in the reference image.

Preserve the exact visual style, paper texture, ornamental frames, and spatial composition
from the reference. Replace the original text with the content below.

Render ALL text in traditional vertical right-to-left layout (traditional Chinese typography).
Use Kaiu (標楷體) style calligraphy. Every character must be reproduced exactly.

[CONTENT]
{content}
[/CONTENT]

CRITICAL:
- Reproduce every Chinese character exactly as provided — no substitutions, omissions, or additions
- Maintain vertical right-to-left reading order throughout
- The 「聞」character goes in the decorative frame (upper-left)
- Red text for the header line at top
- Family names section at the bottom right area
"""

PROMPT_VERSION = "v1"  # bump this when changing prompts to invalidate cache
