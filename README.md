# DJI Dock Speaker MQTT TTS Test

面向 DJI Dock 上云场景的喊话器 TTS 最小对接与测试脚本。项目使用 Python + MQTT 完成一次完整的云端喊话流程：

1. `speaker_play_mode_set`
2. `speaker_play_volume_set`
3. `speaker_tts_play_start`
4. 等待 `speaker_tts_play_start_progress` / `speaker_audio_play_start_progress`
5. 自动回复 `events_reply`

适用场景：

- 快速验证云端是否已打通 Dock 喊话器链路
- 复现和定位 TTS 播放过程中的进度事件、错误码和稳定性问题

![DJI Dock speaker sequence](./ASLInteraction.png)

## 仓库内容

- `tts_play.py`: MQTT TTS 播放脚本
- `requirements.txt`: 依赖列表
- `README_TTS_PLAY.md`: 英文版运行说明
- `喊话器交互接口清单.md`: 接口清单
- `docs/TEST_REPORT.md`: 联调与测试摘要
- `ASLInteraction.png`: MQTT 时序图

## 环境要求

- Python 3.9+
- 可访问的 MQTT Broker
- 已开通上云并可响应 `thing/product/{gateway_sn}/...` Topic 的 DJI Dock
- 对应 PSDK 喊话器挂载索引，默认 `psdk_index=2`

## 安装

```powershell
cd G:\CODEX\ASLInteraction
python -m pip install -r requirements.txt
```

## 快速运行

```powershell
python tts_play.py `
  --host YOUR_MQTT_BROKER_HOST `
  --port YOUR_MQTT_BROKER_PORT `
  --gateway-sn YOUR_GATEWAY_SN `
  --psdk-index 2 `
  --play-mode 0 `
  --play-volume 70 `
  --text "前方正在作业，请注意安全"
```

WebSocket 示例：

```powershell
python tts_play.py `
  --host YOUR_MQTT_BROKER_HOST `
  --port YOUR_MQTT_BROKER_PORT `
  --transport websockets `
  --ws-path /mqtt `
  --gateway-sn YOUR_GATEWAY_SN `
  --text "前方正在作业，请注意安全"
```

如需鉴权或 TLS：

- `--username <user> --password <pass>`
- `--tls`
- `--print-json`

## Topic 约定

- `thing/product/{gateway_sn}/services`
- `thing/product/{gateway_sn}/services_reply`
- `thing/product/{gateway_sn}/events`
- `thing/product/{gateway_sn}/events_reply`

## 脚本行为

- 自动生成 `bid` / `tid` / `timestamp`
- 自动计算 TTS 文本的 UTF-8 MD5
- 自动等待服务应答和播放进度
- 自动对事件发送 ACK
- 回复超时、进度超时或非零 `result` 时返回退出码 `1`

## 联调与测试结论

- 2026-03-18：连续 20 次 TTS 播放测试，`20/20` 成功
- 2026-03-17：连续 100 次 TTS 播放测试，`64/100` 成功，主要失败码为 `327070`
- 2026-03-17：重试型测试中观察到 `speaker_play_mode_set` 返回 `327058`

详情见 [docs/TEST_REPORT.md](./docs/TEST_REPORT.md)。

## 脱敏说明

- 仓库中的地址、端口、序列号均使用占位符
- 真实 MQTT 地址、设备 SN、账号密码和现场日志不纳入版本库
- `logs/` 已通过 `.gitignore` 排除

## 已知限制

- 当前是最小可运行验证脚本，不包含服务端封装或任务编排
- 当前测试重点是 TTS 播放链路，不含音频文件上传播放流程封装
- 成功率与设备状态、网络环境和 Dock 负载有关
