# Script sinh PO token cho YouTube: phiên bản PHẢI khớp bgutil-ytdlp-pot-provider trong requirements-local.txt
FROM node:22-trixie-slim AS pot
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN git clone -q --depth 1 --branch 2.0.2 https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git /pot \
 && cd /pot/server && npm ci --no-audit --no-fund && npx tsc && test -f build/generate_once.js

# Claude Code CLI: AI dịch chính, dùng gói Claude của người dùng (backend/ai/services/claude_code.py). Khoá phiên bản để máy nào build cũng giống nhau
FROM node:22-trixie-slim AS claude
ARG CLAUDE_CODE_VERSION=2.1.340
RUN npm install -g --prefix /opt/claude --no-audit --no-fund @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} && /opt/claude/bin/claude --version

FROM python:3.13-slim-trixie
# contrib: font Arial, Verdana, Times... mà app dùng để in phụ đề
RUN sed -i 's/^Components: main$/Components: main contrib/' /etc/apt/sources.list.d/debian.sources \
 && echo "ttf-mscorefonts-installer msttcorefonts/accepted-mscorefonts-eula select true" | debconf-set-selections \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates curl tzdata ffmpeg libgl1 libglib2.0-0t64 \
      tigervnc-standalone-server tigervnc-tools openbox novnc websockify \
      fonts-dejavu-core fonts-noto-cjk ttf-mscorefonts-installer \
 && curl -fsSL -o /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb \
 && apt-get install -y --no-install-recommends /tmp/chrome.deb \
 && rm -rf /tmp/chrome.deb /var/lib/apt/lists/*

COPY --from=pot /usr/local/bin/node /usr/local/bin/node
COPY --from=pot /pot/server /Tools/bgutil-pot/server
COPY --from=claude /opt/claude /opt/claude
RUN ln -s /opt/claude/bin/claude /usr/local/bin/claude

RUN useradd -m -u 1000 autoreup \
 && mkdir -p /app/cookies /data /opt/venv && chown -R autoreup:autoreup /app /data /opt/venv
USER autoreup
# venv thuộc user thường để yt-dlp tự cập nhật được lúc khởi động
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH PYTHONUTF8=1 PYTHONUNBUFFERED=1 DATA_DIR=/data DISPLAY=:1
# Phiên đăng nhập Claude nằm ở volume dữ liệu nên còn sau khi build lại
ENV CLAUDE_CONFIG_DIR=/data/claude DISABLE_AUTOUPDATER=1
WORKDIR /app
COPY autoreup/requirements.txt autoreup/requirements-local.txt ./
RUN pip install --no-cache-dir -r requirements-local.txt
COPY autoreup/backend backend
COPY autoreup/tools tools
COPY docker/khoi-dong.sh /khoi-dong.sh

EXPOSE 6080
HEALTHCHECK --interval=15s --timeout=5s --start-period=90s --retries=5 \
  CMD curl -fsS -o /dev/null http://127.0.0.1:8000/api/browser || exit 1
CMD ["bash", "/khoi-dong.sh"]
