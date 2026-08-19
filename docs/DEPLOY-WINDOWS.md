# Windows 部署指南（uv + 国内镜像 + NVIDIA GPU）

从零到能用的完整流程。全程 PowerShell，按顺序复制粘贴即可。

---

## 1. 安装基础工具（每台机器一次）

```powershell
winget install Git.Git
winget install OpenJS.NodeJS.LTS
```

> uv 请自行安装（已装可跳过）。装完**重开 PowerShell** 让 PATH 生效，然后验证：

```powershell
git --version ; node -v ; uv --version
```

## 2. 验证显卡驱动

```powershell
nvidia-smi
```

- 有输出、右上角 `CUDA Version: 12.x` → OK。记下版本号：
  - **≥ 12.6** → 后文用 `cu126`
  - **12.1 ~ 12.5** → 后文用 `cu121`
- 命令不存在 → 先去 [NVIDIA 官网](https://www.nvidia.cn/drivers/) 更新显卡驱动，装完再来。

> 只需要显卡驱动，**不需要**安装完整 CUDA Toolkit（torch 轮子自带 CUDA 运行时）。

## 3. 克隆代码

```powershell
cd D:\            # 放你想放的盘
git clone https://github.com/Zhou-Joe/MeetingAssitant.git
cd MeetingAssitant
```

> HTTPS 慢可换 SSH：`git@github.com:Zhou-Joe/MeetingAssitant.git`（需先配好 key）。

## 4. 配置国内镜像（每台机器一次，永久生效）

```powershell
setx UV_DEFAULT_INDEX "https://mirrors.aliyun.com/pypi/simple/"
npm config set registry https://registry.npmmirror.com
```

> `setx` 写入的是用户环境变量，**重开 PowerShell** 后生效。

## 5. 后端环境（uv）

```powershell
cd D:\MeetingAssitant\backend

uv venv
uv pip install -e .
```

## 6. 安装 CUDA 版 torch（关键步骤）

阿里 PyPI 镜像上的 Windows torch 只有 CPU 版，CUDA 版必须走 PyTorch 索引。

**官方源（直连，时快时慢）：**

```powershell
uv pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu126
```

**慢 / 连不上就用上海交大镜像：**

```powershell
uv pip install torch torchaudio --index-url https://mirror.sjtu.edu.cn/pytorch-wheels/cu126
```

> 按第 2 步确认的驱动版本，把 `cu126` 换成 `cu121`。

## 7. 其余 ML 依赖（走阿里镜像）

```powershell
uv pip install funasr modelscope scikit-learn librosa pydub onnxruntime soundfile
```

| 依赖 | 用途 |
|---|---|
| funasr + modelscope | SenseVoice 转录 / FSMN-VAD 分段 / 模型下载 |
| scikit-learn | 说话人聚类 |
| librosa / soundfile | 音频读取（Windows 无 sox，**soundfile 必装**）|
| pydub / onnxruntime | modelscope 运行时依赖 |

## 8. 验证 GPU

```powershell
uv run python -c "import torch; print(torch.cuda.is_available())"
```

输出 `True` → GPU 就绪。输出 `False` → 回到第 2 步查驱动，或第 6 步 torch 装成了 CPU 版。

## 9. 启动后端

```powershell
uv run uvicorn app.main:app --host 0.0.0.0 --port 7860
```

- 弹出防火墙提示 → **允许**（局域网访问需要）
- 浏览器打开 `http://localhost:7860/api/health`，看到 `{"status":"ok"}` 即成功
- 这个窗口**保持开着**
- 第一次真实转录时会自动从 ModelScope 下载约 1.5 GB 模型（国内直连，很快）

## 10. 前端（新开一个 PowerShell 窗口）

```powershell
cd D:\MeetingAssitant\frontend
npm install
npm run dev
```

浏览器打开 **http://localhost:5173** —— 界面出现即部署完成。

> - 必须用 dev 模式：Vite 自带 `/api` 与 `/ws` 到 `:7860` 的代理
> - 手机 / 局域网访问：`npm run dev -- --host`，然后用本机 IP 访问

## 11. LM Studio（可选 —— 翻译与摘要）

1. 安装 [LM Studio](https://lmstudio.ai) Windows 版，加载一个模型（如 `lfm2.5-2.6b`）
2. Developer 页启动本地服务（默认 `http://127.0.0.1:1234/v1`）
3. 应用内 **Settings**：
   - Endpoint URL → `http://127.0.0.1:1234/v1`
   - 点 **Test connection**，出现 ✓ 即通
4. **Speech recognition** → Backend 选 **SenseVoice**（页面叫 "on CPU"，实际会自动用 GPU）

## 12. 录一场会议，确认 GPU 在干活

开一次录音说几句话，回到后端窗口看日志，应出现：

```
using CUDA device: NVIDIA GeForce RTX xxxx
loading FSMN-VAD + SenseVoice-Small from ModelScope (device=cuda)…
```

> `device=cuda` = 转录、VAD、说话人分离全部跑在 GPU 上。

---

## 日常启动

两个窗口各一条命令：

```powershell
# 窗口 1 —— 后端
cd D:\MeetingAssitant\backend ; uv run uvicorn app.main:app --host 0.0.0.0 --port 7860

# 窗口 2 —— 前端
cd D:\MeetingAssitant\frontend ; npm run dev
```

## 数据备份 / 从 Mac 迁移

所有数据只在这两处，整个拷走即完整备份：

```
backend\meetings.db    # 数据库（会议/转录/说话人/设置）
backend\audio\         # 会议录音 WAV
```

想带走 Mac 上的历史记录：把 Mac 上同名文件拷过来覆盖（先停后端）。

## 快速排障

| 症状 | 处理 |
|---|---|
| `torch.cuda.is_available()` = False | 驱动太旧 → 更新；或 torch 装成 CPU 版 → 重做第 6 步 |
| 转录出来全是 dummy 文本 | Settings 里 ASR backend 选成 **SenseVoice**（不是 stub）|
| 网页空白 / 报 :7860 错误 | 后端窗口没开，或端口被占 → `netstat -ano \| findstr 7860` |
| 声纹注册报音频错误 | 第 7 步漏装 `soundfile` → 补装 |
| 首次转录卡住不动 | 正在下模型（~1.5 GB），看后端日志进度 |
| PowerShell 报"禁止运行脚本" | 全程用 `uv run` 不受影响；如需激活 venv：`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| 关终端服务就停 | 日常没问题；要常驻可用 [NSSM](https://nssm.cc/) 把 uvicorn 注册成 Windows 服务 |
