#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
app.py
------
二维码工具箱 Web 服务（Flask + OpenCV + pyzbar + qrcode）

接口:
    GET  /              页面
    POST /api/scan      上传图片，识别二维码，返回 JSON
    POST /api/generate  文本/链接 → 二维码 PNG（base64）
    GET  /healthz       健康检查
"""

from __future__ import annotations

import base64
import io

import cv2
import numpy as np
import qrcode
from flask import Flask, jsonify, render_template, request
from pyzbar import pyzbar
from qrcode.constants import (
    ERROR_CORRECT_H,
    ERROR_CORRECT_L,
    ERROR_CORRECT_M,
    ERROR_CORRECT_Q,
)
from qrcode.exceptions import DataOverflowError

MAX_CONTENT_LENGTH = 20 * 1024 * 1024   # 单次请求上限 20 MB
MAX_TEXT_LENGTH = 1200                  # 生成二维码的文本上限（字符）
QR_BORDER = 2

EC_MAP = {
    "L": ERROR_CORRECT_L,
    "M": ERROR_CORRECT_M,
    "Q": ERROR_CORRECT_Q,
    "H": ERROR_CORRECT_H,
}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
app.json.ensure_ascii = False


# ============ 解码：图片 → 文字 ============

def decode_text(raw: bytes) -> str:
    """尽量正确还原二维码文本（兼容中文，常见为 UTF-8 / GBK）。"""
    for enc in ("utf-8", "gb18030", "big5"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def decode_qr_from_bytes(raw: bytes):
    """从图片字节流解析二维码，返回 (宽, 高, [条目...])。"""
    buf = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("无法读取图片，可能格式不受支持或文件已损坏")

    height, width = img.shape[:2]
    img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    codes = []
    for obj in pyzbar.decode(img_rgb):
        codes.append({
            "type": obj.type,
            "data": decode_text(obj.data),
            "rect": {
                "left": int(obj.rect.left),
                "top": int(obj.rect.top),
                "width": int(obj.rect.width),
                "height": int(obj.rect.height),
            },
        })
    return width, height, codes


# ============ 生成：文本 → 二维码 ============

def make_qr_png(text: str, target_size: int, ec_key: str):
    """生成二维码 PNG 字节流，返回 (png_bytes, 边长像素)。

    先探测内容需要多少个模块，再反推 box_size，
    保证每个模块都是整数像素，边缘绝对锐利（不要用 resize 缩放，会糊）。
    """
    ec = EC_MAP.get(ec_key, ERROR_CORRECT_M)

    probe = qrcode.QRCode(version=None, error_correction=ec, box_size=1, border=QR_BORDER)
    probe.add_data(text)
    probe.make(fit=True)

    total_modules = probe.modules_count + QR_BORDER * 2
    box_size = max(1, round(target_size / total_modules))

    qr = qrcode.QRCode(
        version=probe.version,
        error_correction=ec,
        box_size=box_size,
        border=QR_BORDER,
    )
    qr.add_data(text)
    qr.make(fit=False)

    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    pixel = total_modules * box_size
    return buf.getvalue(), pixel


# ============ 路由 ============

@app.get("/")
def index():
    return render_template("index.html")


@app.get("/healthz")
def healthz():
    return jsonify({"status": "ok"})


@app.post("/api/scan")
def api_scan():
    files = [f for f in request.files.getlist("files") if f and f.filename]
    if not files:
        return jsonify({"error": "没有收到图片文件，请用字段名 files 上传"}), 400

    results = []
    for f in files:
        item = {"filename": f.filename, "width": 0, "height": 0, "codes": [], "error": None}
        try:
            width, height, codes = decode_qr_from_bytes(f.read())
            item.update(width=width, height=height, codes=codes)
        except Exception as exc:  # noqa: BLE001
            item["error"] = str(exc)
        results.append(item)

    return jsonify({"results": results})


@app.post("/api/generate")
def api_generate():
    # 同时兼容 JSON 和表单提交，方便 curl 测试
    data = request.get_json(silent=True) or request.form.to_dict() or {}

    text = str(data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "内容不能为空"}), 400
    if len(text) > MAX_TEXT_LENGTH:
        return jsonify({"error": f"内容过长，请控制在 {MAX_TEXT_LENGTH} 字符以内"}), 400

    try:
        size = int(data.get("size") or 320)
    except (TypeError, ValueError):
        size = 320
    size = max(120, min(size, 1024))

    ec_key = str(data.get("ec") or "M").upper()
    if ec_key not in EC_MAP:
        ec_key = "M"

    try:
        png, pixel = make_qr_png(text, size, ec_key)
    except DataOverflowError:
        return jsonify({"error": "内容过长，超出二维码容量，请缩短内容或降低纠错等级"}), 400
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": f"生成失败: {exc}"}), 500

    return jsonify({
        "text": text,
        "ec": ec_key,
        "width": pixel,
        "height": pixel,
        "png_base64": base64.b64encode(png).decode("ascii"),
    })


@app.errorhandler(413)
def too_large(_err):
    limit_mb = MAX_CONTENT_LENGTH // (1024 * 1024)
    return jsonify({"error": f"上传内容过大，单次请求上限 {limit_mb} MB"}), 413


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
