"""
文字軸驗證：對產出圖跑 OCR，與 ground_truth 比對。
確保重要欄位（亡者姓名、廳名、日期、家屬姓名）無錯字。

OCR 策略：
- 主路徑：Gemini 2.5 Flash（直書中文辨識較強）
- 備援：GPT-4o-mini（Gemini 失敗時 fallback）

比對策略（v2 — JSON structured output）：
- 優先：LLM 以 JSON schema 強制逐區辨識（response_mime_type='application/json'），
        按結構化欄位比對 → 避免「漏整區」（v1 free-form 的主要偽陽源）
- Fallback：若 LLM 回 non-JSON 或解析失敗，退回 free-form OCR + substring 比對

日期/姓名近似匹配：
- 日期：阿拉伯數字 → 國字（115 → 一一五），訃聞渲染為國字直書
- 姓名：以「至少 N-1 字元命中」近似匹配，容忍 OCR 對直書中文的單字錯誤
- 比對前對 OCR 結果與目標字串都做空白/換行正規化
"""
from __future__ import annotations

import base64
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import config  # 觸發 dotenv 載入
from generator.number_utils import digits_to_chinese, number_to_chinese

logger = logging.getLogger(__name__)

# ── v1 free-form OCR prompt（fallback 用）──────────────────────────────────────
_OCR_PROMPT = (
    "這是一張中文訃聞圖片，內容含直書（vertical-rl）主文、橫排紅字訃告對象、"
    "方框內的場地廳名、左側「聞」字裝飾、家屬區的稱謂與姓名。"
    "請完整辨識圖中所有可見的中文字，**逐區辨識**："
    "(1) 頂部橫排紅字 (2) 左側「聞」字與其下方文字 (3) 直書主文（由右至左）"
    "(4) 方框內場地廳名 (5) 家屬區（每位家屬：上方稱謂 + 下方姓名）"
    "(6) 簽署「同/合 泣 啟」(7) 底部備註。"
    "只輸出辨識到的文字，不要加說明、不要加標題、不要加 markdown。"
)

# ── v2 JSON structured OCR prompt（主路徑）─────────────────────────────────────
_OCR_PROMPT_STRUCTURED = (
    "你是訃聞圖像辨識專家。圖中所有可見中文字按版面分區辨識，輸出**單一合法 JSON 物件**。\n\n"
    "Schema：\n"
    "{\n"
    '  "header_red":   "頂部橫排紅字（如「煙親戚友鄉學寅世」）",\n'
    '  "wen_char":     "左側單一裝飾大字（通常是「聞」）",\n'
    '  "subtitle":     "左側四字直書（通常是「謹哀此訃」）",\n'
    '  "main_body":    "中央/右側直書主文的核心字串（亡者標題、辭世日期、生於日期、儀式日期、家祭時間），按閱讀順序串連；可省略感謝詞、地址、佛經迴向句，控制在 200 字內",\n'
    '  "venue_hall":   "場地廳名（在方框內或顯眼大字，如「至仁二廳」）",\n'
    '  "family":       [{"role": "稱謂", "name": "姓名"}, ...],\n'
    '  "sign_off":     "底部署名（「同泣啟」或「合泣啟」）"\n'
    "}\n\n"
    "規則：\n"
    "- 嚴格只輸出 JSON 物件，無 markdown、無註解、無前後說明文字\n"
    "- 找不到該區則該 key 回空字串、family 回空陣列\n"
    "- **家屬區易漏，請仔細掃描每一位**：每個橫向 column 通常上方為稱謂、下方為姓名\n"
    "- **家屬區由右至左掃描**，最右第一欄通常是「護喪妻」或「杖期夫」（單一人物，易被遺漏）\n"
    "- 直書字按閱讀順序串入單一字串（由上而下、由右而左）\n"
)


def _image_to_b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def _normalize(s: str) -> str:
    """移除空白與換行，便於子字串比對。"""
    return re.sub(r"\s+", "", s)


def _ocr_with_gemini(image_path: Path) -> str:
    """用 Gemini 2.5 Flash 對產出圖做 OCR。"""
    from google import genai
    from google.genai import types

    if not config.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY 未設定")

    client = genai.Client(api_key=config.GEMINI_API_KEY)
    image_bytes = image_path.read_bytes()
    mime = "image/png" if image_path.suffix.lower() == ".png" else "image/jpeg"

    response = client.models.generate_content(
        model=config.GEMINI_OCR_MODEL,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime),
            _OCR_PROMPT,
        ],
        config=types.GenerateContentConfig(
            temperature=0,
            max_output_tokens=2048,
        ),
    )
    return response.text or ""


def _ocr_with_gpt(image_path: Path) -> str:
    """備援：GPT-4o-mini。"""
    from openai import OpenAI
    client = OpenAI(api_key=config.OPENAI_API_KEY)
    b64 = _image_to_b64(image_path)
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": _OCR_PROMPT},
                {"type": "image_url", "image_url": {
                    "url": f"data:image/jpeg;base64,{b64}"
                }},
            ],
        }],
        max_tokens=2048,
    )
    return resp.choices[0].message.content or ""


def ocr_rendered_image(image_path: Path) -> str:
    """對產出圖做 OCR：Gemini 主、GPT-4o-mini 備援。"""
    try:
        text = _ocr_with_gemini(image_path)
        if text.strip():
            return text
        logger.warning("[verify.text] Gemini 回傳空字串，fallback to GPT-4o-mini")
    except Exception as e:
        logger.warning("[verify.text] Gemini 失敗，fallback to GPT-4o-mini: %s", e)
    return _ocr_with_gpt(image_path)


# ── v2 結構化 OCR（JSON schema 強制逐區辨識） ─────────────────────────────────

def _ocr_structured_gemini(image_path: Path, max_attempts: int = 2) -> Optional[Dict[str, Any]]:
    """用 Gemini 做結構化 OCR，回 dict；失敗回 None。

    觀察：Gemini 對長 JSON main_body 偶發回 malformed（unterminated string），
    成功率 ~33%。第 2 次重試（temperature 微擾動 0.1）通常能拿到合法 JSON。
    """
    from google import genai
    from google.genai import types

    if not config.GEMINI_API_KEY:
        return None

    image_bytes = image_path.read_bytes()
    mime = "image/png" if image_path.suffix.lower() == ".png" else "image/jpeg"

    for attempt in range(max_attempts):
        client = genai.Client(api_key=config.GEMINI_API_KEY)
        response = client.models.generate_content(
            model=config.GEMINI_OCR_MODEL,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime),
                _OCR_PROMPT_STRUCTURED,
            ],
            config=types.GenerateContentConfig(
                # 第 1 次 deterministic；後續微擾動避免重現同樣的截斷
                temperature=0 if attempt == 0 else 0.15,
                max_output_tokens=4096,
                response_mime_type="application/json",
            ),
        )
        raw = (response.text or "").strip()
        if not raw:
            continue
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            logger.warning(
                "[verify.text v2] Gemini JSON 解析失敗 (attempt %d/%d): %s",
                attempt + 1, max_attempts, e,
            )
            if attempt + 1 < max_attempts:
                logger.info("[verify.text v2] 重試（temperature=0.15）...")
    return None


def _ocr_structured_gpt(image_path: Path) -> Optional[Dict[str, Any]]:
    """備援：用 GPT-4o-mini 做結構化 OCR；失敗回 None。"""
    from openai import OpenAI
    if not config.OPENAI_API_KEY:
        return None
    client = OpenAI(api_key=config.OPENAI_API_KEY)
    b64 = _image_to_b64(image_path)
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": _OCR_PROMPT_STRUCTURED},
                {"type": "image_url", "image_url": {
                    "url": f"data:image/jpeg;base64,{b64}"
                }},
            ],
        }],
        max_tokens=4096,
        response_format={"type": "json_object"},
    )
    raw = (resp.choices[0].message.content or "").strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        logger.warning("[verify.text v2] GPT JSON 解析失敗: %s; raw[:200]=%s", e, raw[:200])
        return None


def ocr_rendered_structured(image_path: Path) -> Optional[Dict[str, Any]]:
    """對產出圖做結構化 OCR：Gemini 主、GPT 備援。
    雙引擎都失敗或回非 JSON → 回 None（呼叫端 fallback v1 free-form）。
    """
    try:
        result = _ocr_structured_gemini(image_path)
        if result:
            return result
        logger.warning("[verify.text v2] Gemini 結構化失敗，fallback to GPT-4o-mini")
    except Exception as e:
        logger.warning("[verify.text v2] Gemini 例外 fallback to GPT: %s", e)
    try:
        return _ocr_structured_gpt(image_path)
    except Exception as e:
        logger.warning("[verify.text v2] GPT 結構化也失敗: %s", e)
        return None


def _structured_field_match(structured: Dict[str, Any],
                            expected_list: List[str],
                            field: str) -> tuple[bool, List[str]]:
    """在結構化 OCR 結果中比對 ground_truth 欄位。
    回 (是否全部命中, missing list)。
    """
    missing: List[str] = []

    if field == "deceased_name":
        name = expected_list[0] if expected_list else ""
        # 亡者姓名可能在 main_body（直書主標）或 wen_char/header_red
        haystacks = [
            structured.get("main_body", ""),
            structured.get("wen_char", ""),
            structured.get("header_red", ""),
        ]
        combined = _normalize("".join(haystacks))
        ok = _name_match(name, combined)
        return ok, [] if ok else [name]

    if field == "venue_hall":
        hall = expected_list[0] if expected_list else ""
        # 廳名可能在 venue_hall 區或 main_body 中
        combined = _normalize((structured.get("venue_hall", "") or "")
                              + (structured.get("main_body", "") or ""))
        ok = _name_match(hall, combined)
        return ok, [] if ok else [hall]

    if field == "ceremony_date":
        # 日期一定在 main_body 直書段
        body = _normalize(structured.get("main_body", ""))
        ok = all(_name_match(d, body) for d in expected_list if d)
        miss = [d for d in expected_list if d and not _name_match(d, body)]
        return ok, miss

    if field == "family_names":
        # 結構化的 family list 比對最精準
        fam_list = structured.get("family", []) or []
        ocr_names = [m.get("name", "") for m in fam_list if isinstance(m, dict)]
        # 也加上 fallback：把所有 family name 連起來當 free-form
        combined_fam = _normalize("".join(ocr_names))
        miss = []
        for n in expected_list:
            if not n:
                continue
            # 結構化精確比對 → 命中
            if any(_name_match(n, o) for o in ocr_names):
                continue
            # fallback 整段比對（避免 LLM 把姓名擠在一起）
            if _name_match(n, combined_fam):
                continue
            miss.append(n)
        return (not miss), miss

    # 預設：把所有 structured value 連起來做 substring
    flat = _normalize("".join(str(v) for v in structured.values() if isinstance(v, str)))
    miss = [e for e in expected_list if e and e not in flat]
    return (not miss), miss


def _extract_key_fields(gt: Dict[str, Any]) -> Dict[str, List[str]]:
    """從 ground_truth dict 抽出關鍵文字欄位（日期已國字化）。"""
    fields: Dict[str, List[str]] = {}

    # 亡者姓名
    fields["deceased_name"] = [gt["deceased"]["name"]]

    # 廳名
    fields["venue_hall"] = [gt["ceremony"]["venue_hall"]]

    # 日期（國字）：roc_year 用逐字、month/day 用一般國字
    d = gt["ceremony"]["date"]
    fields["ceremony_date"] = [
        digits_to_chinese(d["roc_year"]),
        number_to_chinese(d["month"]),
        number_to_chinese(d["day"]),
    ]

    # 家屬姓名（前 5 位）
    fields["family_names"] = [m["name"] for m in gt.get("family_members", [])[:5]]

    return fields


def _name_match(name: str, ocr_text: str) -> bool:
    """
    姓名近似匹配：整字串命中 或「至少 N-1 字元命中」。
    用於容忍 GPT-4o-mini 對直書中文的單字 OCR 錯誤（例如：陳雅文 → 吳雅文）。
    2 字以下要求全字命中；3 字以上允許 1 字差。
    """
    if not name:
        return True
    if name in ocr_text:
        return True
    if len(name) <= 2:
        return False
    hit = sum(1 for ch in name if ch in ocr_text)
    return hit >= len(name) - 1


def _field_match(field: str, expected_list: List[str], ocr_text: str) -> bool:
    """欄位內所有目標字串都要命中。
    family_names / deceased_name / ceremony_date 用近似匹配，
    容忍 OCR 對「重複字元（一一→一二）」「形近字（陳→吳）」的常見誤判。
    """
    if field == "family_names":
        return all(_name_match(n, ocr_text) for n in expected_list if n)
    if field == "deceased_name":
        # 亡者姓名可能被拆段呈現（如「顯姚吳媽 聞名葉麗玲」）→ 用拆字元命中
        name = expected_list[0] if expected_list else ""
        return _name_match(name, ocr_text)
    if field == "ceremony_date":
        # 日期含「一一X」「廿X」這類連續/罕用字，OCR 易錯一字
        return all(_name_match(d, ocr_text) for d in expected_list if d)
    return all(exp in ocr_text for exp in expected_list if exp)


def text_axis_score(
    rendered_image: Path,
    ground_truth: Dict[str, Any],
    verbose: bool = False,
) -> Dict[str, Any]:
    """
    文字軸評分。

    優先用 v2 結構化 OCR（JSON schema 強制 LLM 逐區辨識，
    解決 v1 free-form 容易「漏整區」的偽陽性）；
    結構化失敗 → fallback v1 free-form OCR + substring 比對。

    Returns:
        {
            "score": 0.0~1.0,
            "key_field_match": {"deceased_name": bool, "venue_hall": bool, ...},
            "ocr_text": str,                # 完整 OCR 結果（已正規化）
            "ocr_structured": dict | None,  # 結構化 OCR 結果（v2 成功才有）
            "ocr_mode": "v2_structured" | "v1_legacy",
            "missing": [...],               # 關鍵字串未找到
        }
    """
    key_fields = _extract_key_fields(ground_truth)

    # ── v2 結構化 OCR 優先 ─────────────────────────────────────
    structured = None
    try:
        structured = ocr_rendered_structured(rendered_image)
    except Exception as e:
        logger.warning("[verify.text v2] 結構化 OCR 例外，將 fallback v1: %s", e)

    if structured:
        results: Dict[str, bool] = {}
        missing: List[str] = []
        for field, expected_list in key_fields.items():
            ok, miss = _structured_field_match(structured, expected_list, field)
            results[field] = ok
            missing.extend(miss)

        if verbose:
            logger.info("[verify.text v2] structured OCR: %s",
                        {k: (v if not isinstance(v, str) else v[:50] + ('...' if len(v) > 50 else ''))
                         for k, v in structured.items()})

        passed = sum(results.values())
        total = len(results)
        return {
            "score": round(passed / total if total > 0 else 0.0, 3),
            "key_field_match": results,
            "ocr_text": _normalize(json.dumps(structured, ensure_ascii=False)),
            "ocr_structured": structured,
            "ocr_mode": "v2_structured",
            "missing": missing,
            "passed": passed,
            "total": total,
        }

    # ── v1 fallback：free-form OCR + substring ────────────────
    logger.info("[verify.text] 走 v1 free-form fallback")
    try:
        ocr_text = _normalize(ocr_rendered_image(rendered_image))
    except Exception as e:
        logger.error("OCR 失敗: %s", e)
        return {"score": 0.0, "error": str(e), "key_field_match": {},
                "ocr_text": "", "ocr_structured": None,
                "ocr_mode": "error", "missing": []}

    if verbose:
        logger.info("OCR 結果 (%d chars): %s...", len(ocr_text), ocr_text[:200])

    results = {}
    missing = []
    for field, expected_list in key_fields.items():
        ok = _field_match(field, expected_list, ocr_text)
        results[field] = ok
        if not ok:
            missing.extend([e for e in expected_list if e and e not in ocr_text])

    passed = sum(results.values())
    total = len(results)
    return {
        "score": round(passed / total if total > 0 else 0.0, 3),
        "key_field_match": results,
        "ocr_text": ocr_text,
        "ocr_structured": None,
        "ocr_mode": "v1_legacy",
        "missing": missing,
        "passed": passed,
        "total": total,
    }


__all__ = ["text_axis_score", "ocr_rendered_image", "ocr_rendered_structured"]
