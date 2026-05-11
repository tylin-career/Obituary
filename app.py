"""Flask Web 應用 + API 路由

管線（v4）：
  ObituaryRequest
      ├── generator.generate_text     規則式文案組裝 → text_data dict
      └── renderer.compose / path_b_render / generate_full_obituary
          Path A（預設）：Jinja2 + Playwright → PIL Image
          Path B：Nano Banana 空版 + HTML 文字 + Pillow 合成
          Path C：全 Nano Banana（實驗）
  API 參數：?path=A|B|C（預設 A）

護欄（v4.1）：
  - I1: Path B/C 失敗自動降級到 Path A（家屬不可看到 500）
  - I2: 渲染完成後跑文字軸 OCR 回讀，發現亡者/廳名/家屬姓名渲染不符時，
        透過 HTTP header X-Render-Warnings（base64 JSON）帶回前端顯示警示
"""
import base64
import io
import json
import logging
import uuid
from pathlib import Path
from typing import List, Tuple

from flask import (
    Flask, render_template, request, jsonify,
    send_file, session, url_for, Response
)

import config
from models import ObituaryRequest
from ocr import recognize, to_models
from renderer import compose, save_jpg, save_pdf

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__,
            template_folder="web/templates",
            static_folder="web/static")
app.secret_key = config.SECRET_KEY

UPLOAD_DIR = config.UPLOADS_DIR
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# ── 圖片快取（payload hash → (JPEG bytes, warnings_list)） ───
# 避免同 session 預覽 / 下載重複跑 Playwright；warnings 也一起快取
_image_cache: dict[str, Tuple[bytes, List[str]]] = {}


VALID_PATHS = {"A", "B"}    # I3: Path C 為實驗模式，僅供 CLI / research 使用，
                            # 不開放給 web 使用者（中文錯字風險）。
                            # _render_image 內部仍保留 C 的 fallback 邏輯。


# ── I2: 文字軸 OCR 回讀護欄 ─────────────────────────────────
def _req_to_gt_dict(req: ObituaryRequest) -> dict:
    """抽出 verify.text_axis_score 所需的關鍵欄位（不含 enum 值）。"""
    return {
        "deceased": {"name": req.deceased.name},
        "ceremony": {
            "venue_hall": req.ceremony.venue_hall,
            "date": {
                "roc_year": req.ceremony.date.roc_year,
                "month": req.ceremony.date.month,
                "day": req.ceremony.date.day,
            },
        },
        "family_members": [{"name": m.name} for m in req.family_members],
    }


def _run_text_check(jpeg_bytes: bytes, req: ObituaryRequest) -> List[str]:
    """跑文字軸 OCR 回讀，回傳給使用者看的 warnings。

    Fail-open：OCR 引擎不可用、API 失敗、未設 key 時回空 list，不阻塞主流程。
    """
    if not (config.GEMINI_API_KEY or config.OPENAI_API_KEY):
        return []

    tmp = config.GENERATED_DIR / f"_textcheck_{uuid.uuid4().hex}.jpg"
    try:
        tmp.write_bytes(jpeg_bytes)
        from verify.text_check import text_axis_score
        result = text_axis_score(tmp, _req_to_gt_dict(req))
    except Exception as e:
        logger.warning("text-axis check 失敗（fail-open）: %s", e)
        return []
    finally:
        tmp.unlink(missing_ok=True)

    matches = result.get("key_field_match", {})
    missing = result.get("missing", [])
    warnings: List[str] = []

    if not matches.get("deceased_name", True):
        warnings.append(
            f"渲染後辨識的亡者姓名與輸入「{req.deceased.name}」不符，請放大檢查"
        )
    if not matches.get("venue_hall", True):
        warnings.append(
            f"渲染後辨識的廳名與輸入「{req.ceremony.venue_hall}」不符，請放大檢查"
        )
    if not matches.get("ceremony_date", True):
        warnings.append("渲染後辨識的告別式日期與輸入不符，請放大檢查")
    if not matches.get("family_names", True):
        names_str = "、".join(n for n in missing if n)[:80]
        warnings.append(
            f"渲染後辨識的家屬姓名可能不符（差異：{names_str}），請放大檢查"
        )

    if warnings:
        logger.warning("文字軸警示: %s", "; ".join(warnings))
    return warnings


# ── I1: Path B/C 失敗自動降級 ──────────────────────────────
def _render_image(req: ObituaryRequest, path: str = "A",
                  preview: bool = False) -> Tuple["PIL.Image.Image", List[str]]:
    """依 path 選擇管線，回 (PIL Image, fallback_warnings)。

    Path B/C 失敗時自動 fallback 到 Path A，並回 user-facing warning。
    """
    from generator import generate_text as _gen
    text_data = _gen(req)
    p = path.upper()
    warnings: List[str] = []

    if p == "B":
        try:
            from renderer.composite import path_b_render
            img = path_b_render(text_data, req.template_id, output_path=None)
            return img, warnings
        except Exception as e:
            logger.warning("Path B 失敗，fallback 到 Path A: %s", e, exc_info=True)
            warnings.append(
                f"高品質模式（Path B）暫不可用（{type(e).__name__}），已改用標準版渲染"
            )
            return compose(text_data, req.template_id, preview=preview), warnings

    if p == "C":
        from renderer.nano_banana_renderer import generate_full_obituary
        mapping = {
            "mountain_green": "001_chen_boyan",
            "mountain_warm":  "002_hou_quanfeng",
            "lotus_gold":     "003_wu_yelin",
        }
        sid = mapping.get(req.template_id, "001_chen_boyan")
        ref = config.BASE_DIR / "samples" / sid / "output.jpg"
        if not ref.exists():
            logger.warning("Path C: 找不到 reference，fallback 到 Path A")
            warnings.append("實驗模式（Path C）找不到 reference image，已改用標準版渲染")
            return compose(text_data, req.template_id, preview=preview), warnings
        try:
            return generate_full_obituary(text_data, ref, req.template_id), warnings
        except Exception as e:
            logger.warning("Path C 失敗，fallback 到 Path A: %s", e, exc_info=True)
            warnings.append(
                f"實驗模式（Path C）失敗（{type(e).__name__}），已改用標準版渲染"
            )
            return compose(text_data, req.template_id, preview=preview), warnings

    return compose(text_data, req.template_id, preview=preview), warnings


def _render_to_jpeg(req: ObituaryRequest, path: str = "A",
                    preview: bool = False) -> Tuple[bytes, List[str]]:
    """ObituaryRequest -> (JPEG bytes, warnings)。含快取。

    warnings 來源：
      (1) Path B/C fallback —— 永遠跑
      (2) 文字軸 OCR 回讀 —— **僅在 preview=False（下載/最終輸出）跑**
          原因：preview 是縮圖（1754×1240）且 strict=False 容許 autofit overflow，
          OCR 在縮圖上對被擠出的家屬名易出現假陽性；且每次預覽都打 Gemini API
          會延遲 ~25s + 累積成本。下載時用 full-size（3508×2480）strict 模式檢查
          才有意義。
    """
    cache_key = f"{'p' if preview else 'f'}|{path}|{req.model_dump_json()}"
    cache_hash = str(hash(cache_key))
    if cache_hash in _image_cache:
        logger.info("image cache hit (%s path=%s)", "preview" if preview else "full", path)
        return _image_cache[cache_hash]

    img, warnings = _render_image(req, path=path, preview=preview)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=95,
             dpi=(config.OUTPUT_DPI, config.OUTPUT_DPI))
    jpeg_bytes = buf.getvalue()

    # I2: 文字軸 OCR 回讀（只在 full-size 下載時跑）
    if not preview:
        warnings = warnings + _run_text_check(jpeg_bytes, req)

    _image_cache[cache_hash] = (jpeg_bytes, warnings)
    return jpeg_bytes, warnings


def _render_to_pdf(req: ObituaryRequest, path: str = "A") -> Tuple[bytes, List[str]]:
    """ObituaryRequest -> (PDF bytes, warnings)。A4 橫向。"""
    img, warnings = _render_image(req, path=path, preview=False)
    tmp = config.GENERATED_DIR / f"_tmp_{uuid.uuid4().hex}.pdf"
    try:
        save_pdf(img, tmp)
        pdf_bytes = tmp.read_bytes()
    finally:
        tmp.unlink(missing_ok=True)

    # 對下載也做文字軸檢查（用同一張 image 轉成 JPEG bytes）
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    warnings = warnings + _run_text_check(buf.getvalue(), req)
    return pdf_bytes, warnings


def _warnings_header_value(warnings: List[str]) -> str:
    """把 warnings 編成 base64(JSON utf-8) 字串，可放進 HTTP header（純 ASCII）。"""
    if not warnings:
        return ""
    return base64.b64encode(
        json.dumps(warnings, ensure_ascii=False).encode("utf-8")
    ).decode("ascii")


def _attach_warnings(headers: dict, warnings: List[str]) -> dict:
    """把 warnings 寫進 response headers（若有）。"""
    v = _warnings_header_value(warnings)
    if v:
        headers["X-Render-Warnings"] = v
        # 給瀏覽器 fetch API 讀取（same-origin 不強制，但保險）
        headers["Access-Control-Expose-Headers"] = "X-Render-Warnings"
    return headers


# ── 頁面路由 ────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("upload.html")


@app.route("/edit/<session_id>")
def edit(session_id):
    data = session.get(session_id)
    templates = [{"id": k, "name": v["name"]} for k, v in config.TEMPLATES.items()]
    return render_template("edit.html",
                           session_id=session_id,
                           ocr_data=data,
                           templates=templates)


@app.route("/preview/<session_id>")
def preview_page(session_id):
    return render_template("preview.html", session_id=session_id)


@app.route("/uploads/<filename>")
def serve_upload(filename):
    """提供上傳的原始照片給 edit 頁顯示"""
    p = UPLOAD_DIR / filename
    if not p.exists():
        return "Not Found", 404
    return send_file(str(p))


# ── API 路由 ────────────────────────────────────────────────

@app.route("/api/ocr", methods=["POST"])
def api_ocr():
    """上傳圖片 -> OCR 辨識 -> 回傳 session id 與辨識結果"""
    if "image" not in request.files:
        return jsonify({"error": "請上傳圖片"}), 400

    file = request.files["image"]
    if not file.filename:
        return jsonify({"error": "無效的檔案"}), 400

    ext = Path(file.filename).suffix.lower() or ".jpg"
    sid = str(uuid.uuid4())
    upload_filename = f"{sid}{ext}"
    upload_path = UPLOAD_DIR / upload_filename
    file.save(str(upload_path))

    try:
        raw_dict, errors, warnings = recognize(upload_path)
    except Exception as e:
        logger.error("OCR 失敗: %s", e, exc_info=True)
        return jsonify({"error": f"OCR 辨識失敗：{e}"}), 500

    session[sid] = {
        "ocr": raw_dict,
        "upload_filename": upload_filename,
        "errors": errors,
        "warnings": warnings,
    }

    return jsonify({
        "session_id": sid,
        "data": raw_dict,
        "errors": errors,
        "warnings": warnings,
        "upload_url": url_for("serve_upload", filename=upload_filename),
        "redirect": url_for("edit", session_id=sid),
    })


@app.route("/api/preview", methods=["POST"])
def api_preview():
    """ObituaryRequest JSON -> 訃聞縮圖預覽 JPEG
    Query params:
      path=A|B|C  渲染管線（預設 A）
    """
    path = request.args.get("path", "A").upper()
    if path not in VALID_PATHS:
        return jsonify({
            "error": f"無效的 path 參數：{path}，必須是 A（標準版）或 B（高品質版）"
        }), 400

    try:
        req = ObituaryRequest(**(request.get_json(silent=True) or {}))
    except Exception as e:
        return jsonify({"error": f"資料格式錯誤：{e}"}), 400

    try:
        jpeg_bytes, warnings = _render_to_jpeg(req, path=path, preview=True)
        headers = _attach_warnings({}, warnings)
        return Response(jpeg_bytes, mimetype="image/jpeg", headers=headers)
    except Exception as e:
        logger.error("預覽失敗 (path=%s): %s", path, e, exc_info=True)
        return jsonify({"error": f"預覽生成失敗：{e}"}), 500


@app.route("/api/generate", methods=["POST"])
def api_generate():
    """ObituaryRequest JSON -> 完整 JPG 或 PDF（檔案附件下載）
    Query params:
      format=jpg|pdf  輸出格式（預設 jpg）
      path=A|B|C      渲染管線（預設 A）
    """
    fmt = request.args.get("format", "jpg").lower()
    path = request.args.get("path", "A").upper()
    if path not in VALID_PATHS:
        return jsonify({
            "error": f"無效的 path 參數：{path}，必須是 A（標準版）或 B（高品質版）"
        }), 400

    try:
        req = ObituaryRequest(**(request.get_json(silent=True) or {}))
    except Exception as e:
        return jsonify({"error": f"資料格式錯誤：{e}"}), 400

    try:
        if fmt == "pdf":
            data, warnings = _render_to_pdf(req, path=path)
            headers = _attach_warnings({
                "Content-Disposition":
                    "attachment; filename*=UTF-8''%E8%A8%83%E8%81%9E.pdf"
            }, warnings)
            return Response(data, mimetype="application/pdf", headers=headers)
        else:
            data, warnings = _render_to_jpeg(req, path=path, preview=False)
            headers = _attach_warnings({
                "Content-Disposition":
                    "attachment; filename*=UTF-8''%E8%A8%83%E8%81%9E.jpg"
            }, warnings)
            return Response(data, mimetype="image/jpeg", headers=headers)
    except Exception as e:
        logger.error("生成失敗 (path=%s fmt=%s): %s", path, fmt, e, exc_info=True)
        return jsonify({"error": f"生成失敗：{e}"}), 500


@app.route("/api/templates")
def api_templates():
    return jsonify([
        {"id": k, "name": v["name"]} for k, v in config.TEMPLATES.items()
    ])


# ── 啟動 ────────────────────────────────────────────────────

if __name__ == "__main__":
    logger.info("Starting Obituary server on port %s (backend=%s)",
                config.PORT, config.RENDER_BACKEND)
    app.run(
        debug=config.DEBUG,
        port=config.PORT,
        use_reloader=False,   # Windows 上 reloader 不穩，見 CLAUDE.md §14.2
    )
