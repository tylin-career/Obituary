"""
驗證 app.py 的兩道護欄（I1+I2）：

I1: Path B/C 失敗自動 fallback 到 Path A，並回 user-facing warning
I2: 渲染完成後跑文字軸 OCR 回讀；若亡者/廳名/家屬姓名渲染不符，
    透過 X-Render-Warnings header 帶回前端

策略：完全用 monkeypatch 替換掉外部依賴（Playwright / OCR / Gemini），
只驗證決策路徑——不需要實際渲染或呼叫外部 API。
"""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as app_module
from models import ObituaryRequest


# ── Fixture：最小合法 payload + 一張 dummy PIL.Image ────────────────────────────

def _make_req() -> ObituaryRequest:
    return ObituaryRequest(**{
        "deceased": {
            "name": "陳伯言", "gender": "男", "age": 101,
            "birth_date": {"roc_year": 14, "month": 1, "day": 1},
            "death_date": {"roc_year": 115, "month": 4, "day": 15,
                           "hour": 8, "minute": 30},
            "religion": "一般信仰",
        },
        "ceremony": {
            "date": {"roc_year": 115, "month": 4, "day": 20},
            "weekday": "日",
            "venue_name": "懷愛館",
            "venue_hall": "至仁二廳",
            "venue_address": "台北市大安區辛亥路三段三三○號",
            "family_time": "七時十分",
        },
        "family_members": [{"role": "孝男", "name": "陳家明"}],
        "template_id": "mountain_green",
    })


def _dummy_image() -> Image.Image:
    return Image.new("RGB", (100, 70), color=(240, 240, 240))


@pytest.fixture(autouse=True)
def _clear_cache():
    """每個測試開始時清掉 app._image_cache，避免互相污染。"""
    app_module._image_cache.clear()
    yield
    app_module._image_cache.clear()


# ── I1：Path B 失敗 fallback 到 Path A ─────────────────────────────────────────

def test_path_b_failure_falls_back_to_path_a(monkeypatch):
    req = _make_req()

    # 1) 假設 generator 不影響行為（回 dict 而已）
    monkeypatch.setattr("generator.generate_text", lambda r: {"dummy": "text"})

    # 2) Path B 渲染拋例外（模擬 Gemini quota / 安全審查 / 網路）
    fake_path_b = MagicMock(side_effect=RuntimeError("Gemini quota exceeded"))
    monkeypatch.setattr("renderer.composite.path_b_render", fake_path_b)

    # 3) compose（Path A）回 dummy image
    monkeypatch.setattr(app_module, "compose", lambda text_data, tpl, preview=False: _dummy_image())

    img, warnings = app_module._render_image(req, path="B", preview=True)

    # 確認真的呼叫了 Path B（驗 fallback 不是 short-circuit）
    fake_path_b.assert_called_once()
    # 回的是 fallback 的 Path A 圖
    assert isinstance(img, Image.Image)
    # 有 user-facing fallback warning
    assert any("Path B" in w and "標準版" in w for w in warnings), warnings


def test_path_a_does_not_emit_fallback_warning(monkeypatch):
    """Path A 正常路徑不該有 fallback warning。"""
    req = _make_req()
    monkeypatch.setattr("generator.generate_text", lambda r: {"dummy": "text"})
    monkeypatch.setattr(app_module, "compose", lambda text_data, tpl, preview=False: _dummy_image())

    img, warnings = app_module._render_image(req, path="A", preview=True)
    assert isinstance(img, Image.Image)
    assert warnings == []


def test_api_rejects_path_c(monkeypatch):
    """I3: web API 拒絕 ?path=C（實驗模式僅供 CLI），回 400 with 友善訊息。"""
    req = _make_req()
    client = app_module.app.test_client()

    resp = client.post("/api/preview?path=C", json=req.model_dump(mode="json"))
    assert resp.status_code == 400
    body = resp.get_json()
    assert "path" in body.get("error", "").lower() or "C" in body.get("error", "")
    # 訊息應該指引使用者選 A 或 B
    assert "A" in body["error"] and "B" in body["error"]


def test_api_rejects_path_c_on_generate(monkeypatch):
    """I3: /api/generate 同樣拒絕 path=C。"""
    req = _make_req()
    client = app_module.app.test_client()

    resp = client.post("/api/generate?path=C&format=jpg",
                       json=req.model_dump(mode="json"))
    assert resp.status_code == 400


def test_render_image_internal_still_handles_c(monkeypatch, tmp_path):
    """I3: 內部 _render_image('C') 仍能用（CLI / test 路徑保留），
    找不到 reference image → fallback Path A + warning。"""
    req = _make_req()
    monkeypatch.setattr("generator.generate_text", lambda r: {"dummy": "text"})
    # 把 BASE_DIR 改到 tmp_path → samples/001_chen_boyan/output.jpg 一定不存在
    monkeypatch.setattr("config.BASE_DIR", tmp_path)
    monkeypatch.setattr(app_module, "compose", lambda text_data, tpl, preview=False: _dummy_image())

    img, warnings = app_module._render_image(req, path="C", preview=True)
    assert isinstance(img, Image.Image)
    assert any("Path C" in w for w in warnings), warnings


# ── I2：文字軸 OCR 回讀護欄 ──────────────────────────────────────────────────

def test_text_check_emits_warning_when_deceased_name_mismatch(monkeypatch):
    """text_axis_score 回 deceased_name=False → _run_text_check 產出對應 warning。"""
    req = _make_req()

    # mock config 有 key（觸發實際檢查）
    monkeypatch.setattr("config.GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr("config.OPENAI_API_KEY", "fake-key")

    # mock text_axis_score 回「亡者姓名不符」
    fake_score = MagicMock(return_value={
        "score": 0.5,
        "key_field_match": {
            "deceased_name": False,
            "venue_hall": True,
            "ceremony_date": True,
            "family_names": True,
        },
        "missing": ["陳伯言"],
    })
    monkeypatch.setattr("verify.text_check.text_axis_score", fake_score)

    warnings = app_module._run_text_check(b"\xff\xd8\xff\xe0fake jpeg bytes", req)

    assert len(warnings) == 1
    assert "亡者姓名" in warnings[0]
    assert "陳伯言" in warnings[0]


def test_text_check_emits_multiple_warnings(monkeypatch):
    """多個欄位都不符 → 多筆 warning。"""
    req = _make_req()
    monkeypatch.setattr("config.GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr("config.OPENAI_API_KEY", "fake-key")

    monkeypatch.setattr("verify.text_check.text_axis_score", MagicMock(return_value={
        "score": 0.0,
        "key_field_match": {
            "deceased_name": False,
            "venue_hall": False,
            "ceremony_date": False,
            "family_names": False,
        },
        "missing": ["陳家明"],
    }))

    warnings = app_module._run_text_check(b"fake", req)
    assert len(warnings) == 4
    assert any("亡者姓名" in w for w in warnings)
    assert any("廳名" in w for w in warnings)
    assert any("日期" in w for w in warnings)
    assert any("家屬姓名" in w for w in warnings)


def test_text_check_fail_open_on_exception(monkeypatch):
    """OCR 失敗（API 異常 / 網路）→ fail-open 回空 list，不阻塞下載。"""
    req = _make_req()
    monkeypatch.setattr("config.GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr("config.OPENAI_API_KEY", "fake-key")

    monkeypatch.setattr(
        "verify.text_check.text_axis_score",
        MagicMock(side_effect=RuntimeError("Gemini 503")),
    )

    warnings = app_module._run_text_check(b"fake", req)
    assert warnings == []  # 不應該因 OCR 失敗就拒絕下載


def test_text_check_no_api_key_returns_empty(monkeypatch):
    """完全沒有 OCR API key → 直接跳過，不調用 text_axis_score。"""
    req = _make_req()
    monkeypatch.setattr("config.GEMINI_API_KEY", "")
    monkeypatch.setattr("config.OPENAI_API_KEY", "")

    called = MagicMock()
    monkeypatch.setattr("verify.text_check.text_axis_score", called)

    warnings = app_module._run_text_check(b"fake", req)
    assert warnings == []
    called.assert_not_called()


def test_text_check_all_pass_returns_empty(monkeypatch):
    """所有欄位都命中 → 空 warning list。"""
    req = _make_req()
    monkeypatch.setattr("config.GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr("config.OPENAI_API_KEY", "")

    monkeypatch.setattr("verify.text_check.text_axis_score", MagicMock(return_value={
        "score": 1.0,
        "key_field_match": {
            "deceased_name": True, "venue_hall": True,
            "ceremony_date": True, "family_names": True,
        },
        "missing": [],
    }))

    warnings = app_module._run_text_check(b"fake", req)
    assert warnings == []


# ── header 編碼/解碼 round-trip ────────────────────────────────────────────────

def test_warnings_header_roundtrip_utf8():
    """中文 warning 經過 base64 編碼後能正確還原（驗前後端 UTF-8 對齊）。"""
    warnings = ["渲染後辨識的亡者姓名與輸入「陳伯言」不符，請放大檢查"]
    header_value = app_module._warnings_header_value(warnings)
    assert header_value  # 非空
    assert header_value.isascii()  # 必須是純 ASCII（HTTP header 要求）

    decoded = json.loads(
        base64.b64decode(header_value).decode("utf-8")
    )
    assert decoded == warnings


def test_warnings_header_empty():
    assert app_module._warnings_header_value([]) == ""


def test_attach_warnings_only_when_nonempty():
    headers = {"Content-Type": "image/jpeg"}
    out = app_module._attach_warnings(dict(headers), [])
    assert out == headers  # 空 warnings 不應汙染 header

    out2 = app_module._attach_warnings(dict(headers), ["錯字警示"])
    assert "X-Render-Warnings" in out2
    assert "Access-Control-Expose-Headers" in out2


# ── _req_to_gt_dict 介面 ────────────────────────────────────────────────────

def test_req_to_gt_dict_extracts_only_text_fields():
    """_req_to_gt_dict 必須回 text_axis_score 期待的扁平 schema。"""
    req = _make_req()
    gt = app_module._req_to_gt_dict(req)

    assert gt["deceased"]["name"] == "陳伯言"
    assert gt["ceremony"]["venue_hall"] == "至仁二廳"
    assert gt["ceremony"]["date"] == {"roc_year": 115, "month": 4, "day": 20}
    assert gt["family_members"] == [{"name": "陳家明"}]
