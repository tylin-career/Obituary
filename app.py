"""Flask Web 應用 + API 路由"""
import json
import uuid
import logging
from pathlib import Path
from flask import (
    Flask, render_template, request, jsonify,
    send_file, session, url_for
)

import config
from models import ObituaryRequest, DeceasedInfo, CeremonyInfo, FamilyMember
from ocr import recognize, to_models
from generator import generate_text
from renderer import compose, save_jpg, save_pdf

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__, template_folder="web/templates", static_folder="web/static")
app.secret_key = config.SECRET_KEY

UPLOAD_DIR = config.GENERATED_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# ── 頁面路由 ────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("upload.html")


@app.route("/edit/<session_id>")
def edit(session_id):
    data = session.get(session_id)
    templates = [
        {"id": k, "name": v["name"]}
        for k, v in config.TEMPLATES.items()
    ]
    return render_template("edit.html",
                           session_id=session_id,
                           ocr_data=data,
                           templates=templates)


@app.route("/preview/<session_id>")
def preview(session_id):
    return render_template("preview.html", session_id=session_id)


# ── API 路由 ────────────────────────────────────────────────

@app.route("/api/ocr", methods=["POST"])
def api_ocr():
    """上傳圖片 → OCR 辨識"""
    if "image" not in request.files:
        return jsonify({"error": "請上傳圖片"}), 400

    file = request.files["image"]
    if not file.filename:
        return jsonify({"error": "無效的檔案"}), 400

    # 儲存上傳檔案
    ext = Path(file.filename).suffix.lower() or ".jpg"
    sid = str(uuid.uuid4())
    upload_path = UPLOAD_DIR / f"{sid}{ext}"
    file.save(str(upload_path))

    try:
        raw_dict, errors, warnings = recognize(upload_path)
    except Exception as e:
        logger.error("OCR 失敗: %s", e)
        return jsonify({"error": f"OCR 辨識失敗：{e}"}), 500

    # 儲存到 session
    session[sid] = {
        "ocr": raw_dict,
        "upload_path": str(upload_path),
        "errors": errors,
        "warnings": warnings,
    }

    return jsonify({
        "session_id": sid,
        "data": raw_dict,
        "errors": errors,
        "warnings": warnings,
        "redirect": url_for("edit", session_id=sid),
    })


@app.route("/api/preview", methods=["POST"])
def api_preview():
    """ObituaryRequest JSON → 訃聞預覽圖（縮圖）"""
    try:
        req = ObituaryRequest(**request.json)
    except Exception as e:
        return jsonify({"error": f"資料格式錯誤：{e}"}), 400

    try:
        text_data = generate_text(req)
        img = compose(text_data, req.template_id)
        # 縮圖供預覽（1/3 尺寸）
        thumb = img.resize(
            (config.OUTPUT_WIDTH // 3, config.OUTPUT_HEIGHT // 3)
        )
        sid = str(uuid.uuid4())
        thumb_path = config.GENERATED_DIR / f"preview_{sid}.jpg"
        thumb.save(str(thumb_path), "JPEG", quality=80)
        return send_file(str(thumb_path), mimetype="image/jpeg")
    except Exception as e:
        logger.error("預覽失敗: %s", e, exc_info=True)
        return jsonify({"error": f"預覽生成失敗：{e}"}), 500


@app.route("/api/generate", methods=["POST"])
def api_generate():
    """ObituaryRequest JSON → 下載 JPG 或 PDF"""
    fmt = request.args.get("format", "jpg").lower()

    try:
        req = ObituaryRequest(**request.json)
    except Exception as e:
        return jsonify({"error": f"資料格式錯誤：{e}"}), 400

    try:
        text_data = generate_text(req)
        img = compose(text_data, req.template_id)
        sid = str(uuid.uuid4())

        if fmt == "pdf":
            out_path = config.GENERATED_DIR / f"obituary_{sid}.pdf"
            save_pdf(img, out_path)
            return send_file(str(out_path), mimetype="application/pdf",
                             as_attachment=True,
                             download_name="訃聞.pdf")
        else:
            out_path = config.GENERATED_DIR / f"obituary_{sid}.jpg"
            save_jpg(img, out_path)
            return send_file(str(out_path), mimetype="image/jpeg",
                             as_attachment=True,
                             download_name="訃聞.jpg")
    except Exception as e:
        logger.error("生成失敗: %s", e, exc_info=True)
        return jsonify({"error": f"生成失敗：{e}"}), 500


@app.route("/api/templates")
def api_templates():
    return jsonify([
        {"id": k, "name": v["name"]}
        for k, v in config.TEMPLATES.items()
    ])


if __name__ == "__main__":
    app.run(debug=config.DEBUG, port=5001, use_reloader=False)
