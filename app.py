"""Flask Web 應用 + API 路由

管線（v4）：
  ObituaryRequest
      ├── generator.generate_text     規則式文案組裝 → text_data dict
      └── renderer.compose / path_b_render / generate_full_obituary
          Path A（預設）：Jinja2 + Playwright → PIL Image
          Path B：Nano Banana 空版 + HTML 文字 + Pillow 合成
          Path C：全 Nano Banana（實驗）
  API 參數：?path=A|B|C（預設 A）
"""
import io
import logging
import uuid
from pathlib import Path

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


# ── 圖片快取（payload hash → JPEG bytes） ───────────────────
# 避免同 session 預覽 / 下載重複跑 Playwright
_image_cache: dict[str, bytes] = {}


VALID_PATHS = {"A", "B", "C"}


def _render_image(req: ObituaryRequest, path: str = "A",
                  preview: bool = False) -> "PIL.Image.Image":
    """依 path 選擇管線，回傳 PIL Image。"""
    from generator import generate_text as _gen
    text_data = _gen(req)
    p = path.upper()
    if p == "B":
        from renderer.composite import path_b_render
        return path_b_render(text_data, req.template_id, output_path=None)
    elif p == "C":
        from renderer.nano_banana_renderer import generate_full_obituary
        import config as _cfg
        mapping = {
            "mountain_green": "001_chen_boyan",
            "mountain_warm":  "002_hou_quanfeng",
            "lotus_gold":     "003_wu_yelin",
        }
        sid = mapping.get(req.template_id, "001_chen_boyan")
        ref = _cfg.BASE_DIR / "samples" / sid / "output.jpg"
        if not ref.exists():
            logger.warning("Path C: 找不到 reference，fallback 到 Path A")
            return compose(text_data, req.template_id, preview=preview)
        return generate_full_obituary(text_data, ref, req.template_id)
    else:  # Path A
        return compose(text_data, req.template_id, preview=preview)


def _render_to_jpeg(req: ObituaryRequest, path: str = "A",
                    preview: bool = False) -> bytes:
    """ObituaryRequest -> JPEG bytes（含快取）"""
    cache_key = f"{'p' if preview else 'f'}|{path}|{req.model_dump_json()}"
    cache_hash = str(hash(cache_key))
    if cache_hash in _image_cache:
        logger.info("image cache hit (%s path=%s)", "preview" if preview else "full", path)
        return _image_cache[cache_hash]

    img = _render_image(req, path=path, preview=preview)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=95,
             dpi=(config.OUTPUT_DPI, config.OUTPUT_DPI))
    jpeg_bytes = buf.getvalue()
    _image_cache[cache_hash] = jpeg_bytes
    return jpeg_bytes


def _render_to_pdf(req: ObituaryRequest, path: str = "A") -> bytes:
    """ObituaryRequest -> PDF bytes（A4 橫向）"""
    img = _render_image(req, path=path, preview=False)
    tmp = config.GENERATED_DIR / f"_tmp_{uuid.uuid4().hex}.pdf"
    try:
        save_pdf(img, tmp)
        return tmp.read_bytes()
    finally:
        tmp.unlink(missing_ok=True)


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
        return jsonify({"error": f"無效的 path 參數：{path}，必須是 A/B/C"}), 400

    try:
        req = ObituaryRequest(**(request.get_json(silent=True) or {}))
    except Exception as e:
        return jsonify({"error": f"資料格式錯誤：{e}"}), 400

    try:
        jpeg_bytes = _render_to_jpeg(req, path=path, preview=True)
        return Response(jpeg_bytes, mimetype="image/jpeg")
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
        return jsonify({"error": f"無效的 path 參數：{path}，必須是 A/B/C"}), 400

    try:
        req = ObituaryRequest(**(request.get_json(silent=True) or {}))
    except Exception as e:
        return jsonify({"error": f"資料格式錯誤：{e}"}), 400

    try:
        if fmt == "pdf":
            data = _render_to_pdf(req, path=path)
            return Response(
                data,
                mimetype="application/pdf",
                headers={
                    "Content-Disposition":
                        "attachment; filename*=UTF-8''%E8%A8%83%E8%81%9E.pdf"
                },
            )
        else:
            data = _render_to_jpeg(req, path=path, preview=False)
            return Response(
                data,
                mimetype="image/jpeg",
                headers={
                    "Content-Disposition":
                        "attachment; filename*=UTF-8''%E8%A8%83%E8%81%9E.jpg"
                },
            )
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
