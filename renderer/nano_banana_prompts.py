"""
Nano Banana (Gemini imagen) 的 prompt 庫。

Path B 用 LAYOUT_PROMPT 產生空版（純裝飾紙紋，無任何結構元素）。
Path C 用 FULL_GENERATION_PROMPT 一次到位（含文字，實驗用）。

設計原則（v2）：
  imagen 只負責「紙的質感與邊角裝飾」（fuzzy 該做的：紙紋、雲紋的美感）；
  所有結構元素（聞字框、紅帶、grid 切線、家屬區分隔、文字）由 HTML 模板繪製
  （deterministic 該做的：精準位置）。
  這樣兩層完全不競爭視覺空間，HTML 文字層疊上去後 100% 對齊。
"""

# ── Path B v2：純裝飾紙（無任何結構元素）─────────────────────────
LAYOUT_PROMPT_BASE = """Generate a blank traditional Chinese ceremonial paper backdrop.
This is ONLY a decorative paper texture — all structural layout (frames, panels, header bands,
section dividers) will be drawn separately by an HTML overlay. Do NOT draw any frames, boxes,
borders, or sectional dividers.

Composition (A4 landscape, 3508×2480 pixels):
- Beige / cream aged rice-paper texture as the primary background, soft uneven tone
- Very subtle ink wash gradient — slightly darker near edges, lighter in the centre
- Faint paper fibre / aged paper grain throughout
- Corner motifs: traditional Chinese cloud / wave scrollwork ornaments in dark sepia ink
  — kept to the four corners only, taking up roughly 8–10% of each corner
- Far-edge faint ink wash landscape silhouette (mountains, mist) at very low opacity (≤ 15%)
  — purely as ambient atmosphere, not occupying central composition
- The CENTRAL 80% of the canvas (both horizontal and vertical) must remain VERY clean and
  uniform — no marks, no lines, no shapes, no patterns. This is where HTML text will overlay.

Mood: solemn, refined, classical Chinese elegance (莊嚴典雅)
Color palette: cream / ivory / buff background, dark sepia-brown ink accents only

CRITICAL — ABSOLUTE REQUIREMENTS:
- NO frames, NO boxes, NO rectangular borders, NO panels — those are HTML's job
- NO horizontal accent bands at the top — those are HTML's job
- NO Chinese characters, NO Asian script, NO calligraphy strokes
- NO human figures, NO animals, NO modern objects
- NO text of any language anywhere in the image
- The central 80% MUST be clean — only decoration is at the four corners and far edges
- High contrast tolerance: dark text overlaid later must be readable
"""

LAYOUT_PROMPT_MOUNTAIN = LAYOUT_PROMPT_BASE + """
Style emphasis: Chinese landscape painting (山水畫) corner motifs — wisps of cloud,
distant peaks at far edges only, very low opacity.
"""

LAYOUT_PROMPT_LOTUS = LAYOUT_PROMPT_BASE + """
Style emphasis: Subtle lotus flower (蓮花) motifs at the four corners only,
with thin gold-tone accent lines along the very outer edge of the paper.
Overall tone: warmer ivory with restrained gold accents at edges only.
"""

# 依 template_id 選 prompt
LAYOUT_PROMPTS = {
    "mountain_green": LAYOUT_PROMPT_MOUNTAIN + "\nTone: cool green-grey ink wash palette at corners and edges.\n",
    "mountain_warm":  LAYOUT_PROMPT_MOUNTAIN + "\nTone: warm amber-brown ink wash palette at corners and edges.\n",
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

PROMPT_VERSION = "v2"  # v2: 移除所有結構元素，imagen 只做純裝飾紙紋（avoid HTML/imagen 雙重結構衝突）
