# TTS Play (MQTT)

Minimal runnable script for DJI Dock speaker TTS flow over MQTT.

Flow:

1. `speaker_play_mode_set`
2. `speaker_play_volume_set`
3. `speaker_tts_play_start`
4. Wait for `speaker_tts_play_start_progress` / `speaker_audio_play_start_progress`
5. Auto send `events_reply`

## Files

- `tts_play.py`
- `requirements.txt`

## Install

```powershell
cd G:\CODEX\ASLInteraction
python -m pip install -r requirements.txt
```

## Run (TCP)

```powershell
python tts_play.py ^
  --host YOUR_MQTT_BROKER_HOST ^
  --port YOUR_MQTT_BROKER_PORT ^
  --gateway-sn YOUR_GATEWAY_SN ^
  --psdk-index 2 ^
  --play-mode 0 ^
  --play-volume 70 ^
  --text "Your TTS text here"
```

## Run (WebSocket)

```powershell
python tts_play.py ^
  --host YOUR_MQTT_BROKER_HOST ^
  --port YOUR_MQTT_BROKER_PORT ^
  --transport websockets ^
  --ws-path /mqtt ^
  --gateway-sn YOUR_GATEWAY_SN ^
  --text "Your TTS text here"
```

## Optional auth/tls

- Add `--username <user> --password <pass>`
- Add `--tls` when the broker requires TLS
- Add `--print-json` to print full MQTT payloads

## Notes

- Topics are fixed by gateway SN:
  - `thing/product/{gateway_sn}/services`
  - `thing/product/{gateway_sn}/services_reply`
  - `thing/product/{gateway_sn}/events`
  - `thing/product/{gateway_sn}/events_reply`
- `speaker_tts_play_start` auto-fills `tts.md5` from `text` (UTF-8 MD5)
- The script exits with code `1` on publish, reply, or progress timeout errors
- Do not commit real broker addresses, credentials, or device serial numbers
