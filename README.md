# 二维码工具箱

一个基于 Flask 的轻量级二维码 Web 工具，支持从图片识别二维码内容，也可以将文本或链接生成可下载的 PNG 二维码。界面为中文，无需前端构建，提供 Docker Compose 部署方式和 JSON API。

## 功能

- **图片识别**：点击选择或拖拽上传多张图片；识别图片中的一个或多个二维码，显示定位框、码制类型和解析结果，并可复制内容。
- **生成二维码**：输入文本或链接，选择目标尺寸与纠错等级；预览并下载 PNG，也可复制原始内容。
- **多语言内容解码**：尝试 UTF-8、GB18030 和 Big5 编码，以兼容常见中文二维码。
- **容器部署**：提供 Dockerfile、健康检查和 Docker Compose 配置。

## 快速开始（Docker Compose）

需要已安装 Docker Engine 和 Docker Compose。克隆仓库后，在项目根目录执行：

```bash
git clone https://github.com/rakersfu/qr-tool.git
cd qr-tool
docker compose up -d --build
```

启动后访问 <http://localhost:5000>。查看服务日志：

```bash
docker compose logs -f qr-extractor
```

停止服务：

```bash
docker compose down
```

默认将容器的 `5000` 端口映射到主机的 `5000` 端口。可在 `docker-compose.yml` 中修改端口映射。容器基于 Python 3.11，并安装 `pyzbar` 所需的 `libzbar0`。

## 本地运行

需要 Python 3.11，以及系统中的 ZBar 运行库（Debian/Ubuntu 可安装 `libzbar0`）：

```bash
# Debian / Ubuntu
sudo apt-get update && sudo apt-get install -y libzbar0

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

服务默认监听 `0.0.0.0:5000`。本地开发可用 `python app.py` 启动；生产部署建议使用 Gunicorn，例如：

```bash
gunicorn --bind 0.0.0.0:5000 --workers 2 --threads 4 --timeout 120 app:app
```

## HTTP API

### `GET /healthz`

健康检查。成功时返回：

```json
{"status":"ok"}
```

### `POST /api/scan`

使用 `multipart/form-data` 上传图片，字段名为 `files`，支持一次提交多个文件：

```bash
curl -X POST http://localhost:5000/api/scan \
  -F "files=@qr.png" \
  -F "files=@another-qr.jpg"
```

返回 `results` 数组；每个结果包含文件名、图片宽高、识别到的二维码列表及文件级错误信息。二维码条目包含 `type`、`data` 和图片内的位置 `rect`。没有识别到二维码时，`codes` 为空数组。单次请求上限为 **20 MB**。

### `POST /api/generate`

接收 JSON（也支持表单字段），生成二维码 PNG 并以 Base64 返回：

```bash
curl -X POST http://localhost:5000/api/generate \
  -H 'Content-Type: application/json' \
  -d '{"text":"https://example.com","size":320,"ec":"M"}'
```

参数：

| 字段 | 说明 |
| --- | --- |
| `text` | 必填；二维码内容，最多 1200 个字符 |
| `size` | 目标边长像素，默认 `320`，范围为 `120`–`1024` |
| `ec` | 纠错等级：`L`、`M`、`Q` 或 `H`；默认 `M` |

成功响应包含 `text`、`ec`、实际生成的 `width` 和 `height`，以及 PNG 文件的 `png_base64`。尺寸会限制在允许范围内；内容为空、过长或超出二维码容量时返回错误响应。

## 项目结构

```text
.
├── app.py                 # Flask 页面与 API
├── templates/
│   └── index.html         # 中文 Web 界面
├── requirements.txt       # Python 依赖
├── Dockerfile
└── docker-compose.yml
```

## 许可

详见 [LICENSE](LICENSE)。
