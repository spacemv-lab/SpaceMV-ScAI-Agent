FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /workspace

# 安装系统依赖（包含中文字体等）
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    fontconfig \
    fonts-noto-cjk \
    fonts-wqy-zenhei \
    && rm -rf /var/lib/apt/lists/*

# 先单独 COPY 依赖清单，利用 Docker 缓存机制（如果依赖没变，就不会重新跑 pip install）
COPY requirements.txt requirements-dev.txt pyproject.toml ./

# 使用清华源加速 pip 升级和依赖安装
RUN pip install --upgrade pip setuptools wheel -i https://pypi.tuna.tsinghua.edu.cn/simple \
    && pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

COPY . /workspace

EXPOSE 8000

# 不在镜像中写死启动指令，给一个基础 shell 兜底，实际启动指令由 K8s Pod 控制
CMD ["bash"]