"""
驗證 verify/text_check.py 的 v2 結構化 OCR 比對邏輯。

策略：mock 掉 ocr_rendered_structured / ocr_rendered_image 兩個 LLM 邊界，
純測試決策路徑（v2 命中 / v2 缺欄位 / v2 失敗 fallback v1）。
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verify.text_check import _structured_field_match, text_axis_score


# ── _structured_field_match 純函數測試 ─────────────────────────────────────────

def test_structured_deceased_name_in_main_body():
    structured = {"main_body": "我們最摯愛的父親陳伯言先生於民國一一五年..."}
    ok, miss = _structured_field_match(structured, ["陳伯言"], "deceased_name")
    assert ok is True
    assert miss == []


def test_structured_deceased_name_missing():
    structured = {"main_body": "我們最摯愛的父親王大明先生..."}
    ok, miss = _structured_field_match(structured, ["陳伯言"], "deceased_name")
    assert ok is False
    assert miss == ["陳伯言"]


def test_structured_venue_hall_in_dedicated_field():
    structured = {"venue_hall": "至仁二廳", "main_body": "..."}
    ok, _ = _structured_field_match(structured, ["至仁二廳"], "venue_hall")
    assert ok is True


def test_structured_venue_hall_fallback_to_main_body():
    """venue_hall 欄位空但 main_body 中有 → 仍命中。"""
    structured = {"venue_hall": "", "main_body": "假懷愛館【至仁二廳】上午..."}
    ok, _ = _structured_field_match(structured, ["至仁二廳"], "venue_hall")
    assert ok is True


def test_structured_family_names_match_structured_list():
    structured = {
        "family": [
            {"role": "孝男", "name": "陳隆昌"},
            {"role": "孝男", "name": "陳忠澤"},
            {"role": "孝媳", "name": "楊淑惠"},
        ]
    }
    ok, miss = _structured_field_match(
        structured, ["陳隆昌", "陳忠澤", "楊淑惠"], "family_names"
    )
    assert ok is True
    assert miss == []


def test_structured_family_names_intimate_style_minus_surname():
    """親暱式去姓：gt 是「陳隆昌」、OCR 看到「隆昌」，N-1 命中規則應該過。"""
    structured = {
        "family": [
            {"role": "孝男", "name": "隆昌"},   # OCR 從直書親暱式渲染抓到
            {"role": "孝男", "name": "忠澤"},
        ]
    }
    ok, miss = _structured_field_match(
        structured, ["陳隆昌", "陳忠澤"], "family_names"
    )
    assert ok is True, f"missing={miss}"


def test_structured_family_names_one_missing():
    """gt 有 3 位、OCR 只抓到 2 位（罕用字漏）。"""
    structured = {
        "family": [
            {"role": "孝男", "name": "陳隆昌"},
            {"role": "孝媳", "name": "楊淑惠"},
        ]
    }
    ok, miss = _structured_field_match(
        structured, ["陳隆昌", "楊淑惠", "廖玉霞"], "family_names"
    )
    assert ok is False
    assert "廖玉霞" in miss


def test_structured_ceremony_date_in_main_body():
    structured = {"main_body": "謹擇於民國一一五年四月二十日星期日..."}
    ok, _ = _structured_field_match(
        structured, ["一一五", "四", "二十"], "ceremony_date"
    )
    assert ok is True


def test_structured_ceremony_date_one_digit_missing():
    """OCR 漏一個「一」字（一一五 → 一五）→ N-1 容忍應該命中（3 字差 1）。"""
    structured = {"main_body": "謹擇於民國一五年四月二十日..."}  # OCR 漏一字
    ok, _ = _structured_field_match(
        structured, ["一一五", "四", "二十"], "ceremony_date"
    )
    assert ok is True


# ── text_axis_score 走 v2 / fallback v1 切換 ──────────────────────────────────

def test_text_axis_score_v2_path_when_structured_succeeds(monkeypatch, tmp_path):
    """ocr_rendered_structured 回 dict → 走 v2、不打 v1 free-form。"""
    structured = {
        "main_body": "父親陳伯言先生於民國一一五年四月二十日...假懷愛館至仁二廳設奠",
        "venue_hall": "至仁二廳",
        "family": [
            {"role": "護喪妻", "name": "陳張秀娥"},
            {"role": "孝男", "name": "陳隆昌"},
        ],
    }
    monkeypatch.setattr(
        "verify.text_check.ocr_rendered_structured",
        MagicMock(return_value=structured),
    )
    # ocr_rendered_image 不應被呼叫
    free_form_mock = MagicMock(return_value="v1 不該跑")
    monkeypatch.setattr("verify.text_check.ocr_rendered_image", free_form_mock)

    fake_img = tmp_path / "fake.jpg"
    fake_img.write_bytes(b"\xff\xd8")  # 假 JPEG header

    gt = {
        "deceased": {"name": "陳伯言"},
        "ceremony": {
            "venue_hall": "至仁二廳",
            "date": {"roc_year": 115, "month": 4, "day": 20},
        },
        "family_members": [
            {"name": "陳張秀娥"}, {"name": "陳隆昌"},
        ],
    }
    result = text_axis_score(fake_img, gt)
    assert result["ocr_mode"] == "v2_structured"
    assert result["score"] == 1.0
    free_form_mock.assert_not_called()


def test_text_axis_score_fallback_v1_when_structured_returns_none(monkeypatch, tmp_path):
    """ocr_rendered_structured 回 None → fallback v1。"""
    monkeypatch.setattr(
        "verify.text_check.ocr_rendered_structured",
        MagicMock(return_value=None),
    )
    monkeypatch.setattr(
        "verify.text_check.ocr_rendered_image",
        MagicMock(return_value="父親陳伯言先生 ... 一一五年四月二十日 ... 至仁二廳 ... 陳張秀娥"),
    )

    fake_img = tmp_path / "fake.jpg"
    fake_img.write_bytes(b"\xff\xd8")
    gt = {
        "deceased": {"name": "陳伯言"},
        "ceremony": {
            "venue_hall": "至仁二廳",
            "date": {"roc_year": 115, "month": 4, "day": 20},
        },
        "family_members": [{"name": "陳張秀娥"}],
    }
    result = text_axis_score(fake_img, gt)
    assert result["ocr_mode"] == "v1_legacy"
    assert result["score"] == 1.0


def test_text_axis_score_fallback_v1_when_structured_raises(monkeypatch, tmp_path):
    """ocr_rendered_structured 拋例外 → fallback v1（不應 propagate）。"""
    monkeypatch.setattr(
        "verify.text_check.ocr_rendered_structured",
        MagicMock(side_effect=RuntimeError("LLM 503")),
    )
    monkeypatch.setattr(
        "verify.text_check.ocr_rendered_image",
        MagicMock(return_value="陳伯言 一一五 四 二十 至仁二廳 陳張秀娥"),
    )

    fake_img = tmp_path / "fake.jpg"
    fake_img.write_bytes(b"\xff\xd8")
    gt = {
        "deceased": {"name": "陳伯言"},
        "ceremony": {"venue_hall": "至仁二廳",
                     "date": {"roc_year": 115, "month": 4, "day": 20}},
        "family_members": [{"name": "陳張秀娥"}],
    }
    result = text_axis_score(fake_img, gt)
    assert result["ocr_mode"] == "v1_legacy"


def test_text_axis_score_v2_reports_missing_fields(monkeypatch, tmp_path):
    """OCR v2 結果缺亡者姓名 → score < 1.0、missing 含對應字串。"""
    structured = {
        "main_body": "父親王大明先生於民國一一五年四月二十日...",
        "venue_hall": "至仁二廳",
        "family": [{"role": "護喪妻", "name": "陳張秀娥"}],
    }
    monkeypatch.setattr(
        "verify.text_check.ocr_rendered_structured",
        MagicMock(return_value=structured),
    )

    fake_img = tmp_path / "fake.jpg"
    fake_img.write_bytes(b"\xff\xd8")
    gt = {
        "deceased": {"name": "陳伯言"},
        "ceremony": {"venue_hall": "至仁二廳",
                     "date": {"roc_year": 115, "month": 4, "day": 20}},
        "family_members": [{"name": "陳張秀娥"}],
    }
    result = text_axis_score(fake_img, gt)
    assert result["ocr_mode"] == "v2_structured"
    assert result["key_field_match"]["deceased_name"] is False
    assert "陳伯言" in result["missing"]
    assert result["score"] < 1.0
