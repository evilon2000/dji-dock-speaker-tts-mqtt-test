# 测试摘要

## 测试范围

测试对象为 DJI Dock 上云 MQTT 喊话器 TTS 调用链路，覆盖：

- `speaker_play_mode_set`
- `speaker_play_volume_set`
- `speaker_tts_play_start`
- `speaker_tts_play_start_progress`
- `speaker_audio_play_start_progress`
- `events_reply` ACK

## 测试结论

### 2026-03-18 稳定性回归

- 样本：连续 20 次播放
- 结果：20 次成功，0 次失败
- 现象：完整走到 `speaker_audio_play_start_progress status=success`
- 结论：在该轮设备状态下，基础 TTS 链路可稳定打通

### 2026-03-17 连续 100 次播放

- 样本：连续 100 次播放
- 结果：64 次成功，36 次失败
- 主要失败码：`327070`
- 失败阶段：多出现在 `speaker_audio_play_start_progress`
- 结论：调用链路本身可用，但上传/播放阶段存在明显波动

### 2026-03-17 重试型测试

- 样本：80 次重试
- 结果：6 次成功，74 次失败
- 主要失败码：`327058`
- 失败阶段：`speaker_play_mode_set`
- 结论：设备工作状态会直接影响最前置服务调用

## 对接判断

基于以上样本，可以确认：

- 云端到 Dock 的 MQTT Topic 和 method 路径可达
- `services_reply` 与 `events_reply` 机制已打通
- TTS 文本下发、进度监听和 ACK 流程已验证可用

同时也需要明确：

- 当前仓库证明的是“接口可用、链路已打通”
- 当前仓库尚不能证明“在全部现场条件下稳定可商用”
- 若要进入生产，需要补设备状态预检查、失败重试和错误码治理
