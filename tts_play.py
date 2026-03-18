#!/usr/bin/env python3
"""
Minimal DJI Dock speaker TTS play client over MQTT.

Flow:
1) speaker_play_mode_set
2) speaker_play_volume_set
3) speaker_tts_play_start
4) Wait speaker_tts_play_start_progress until success
"""

from __future__ import annotations

import argparse
import hashlib
import json
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import paho.mqtt.client as mqtt


SUCCESS_STATUS = {"ok", "success"}


def now_ms() -> int:
    return int(time.time() * 1000)


def new_id() -> str:
    return str(uuid.uuid4())


def create_mqtt_client(args: argparse.Namespace) -> mqtt.Client:
    kwargs = {"client_id": args.client_id, "transport": args.transport}
    callback_api_version = getattr(mqtt, "CallbackAPIVersion", None)
    if callback_api_version is not None:
        try:
            return mqtt.Client(
                callback_api_version=callback_api_version.VERSION2,
                **kwargs,
            )
        except TypeError:
            pass
    return mqtt.Client(**kwargs)


def reason_code_value(reason_code: Any) -> Any:
    value = getattr(reason_code, "value", reason_code)
    try:
        return int(value)
    except (TypeError, ValueError):
        return value


@dataclass
class Topics:
    services: str
    services_reply: str
    events: str
    events_reply: str


class TTSPlayer:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        sn = args.gateway_sn
        self.topics = Topics(
            services=f"thing/product/{sn}/services",
            services_reply=f"thing/product/{sn}/services_reply",
            events=f"thing/product/{sn}/events",
            events_reply=f"thing/product/{sn}/events_reply",
        )

        self.client = create_mqtt_client(args)
        if args.username:
            self.client.username_pw_set(args.username, args.password)
        if args.transport == "websockets":
            self.client.ws_set_options(path=args.ws_path)
        if args.tls:
            self.client.tls_set()

        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

        self._connected = threading.Event()
        self._connect_error: Optional[str] = None
        self._replies: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self._reply_lock = threading.Condition()
        self._progress_done = threading.Event()
        self._progress_error: Optional[str] = None

    def log(self, msg: str) -> None:
        print(f"[{time.strftime('%H:%M:%S')}] {msg}")

    def log_json(self, direction: str, topic: str, payload: Dict[str, Any]) -> None:
        if not self.args.print_json:
            return
        body = json.dumps(payload, ensure_ascii=False)
        self.log(f"{direction} topic={topic} json={body}")

    def connect(self) -> None:
        self.log(
            f"Connecting to MQTT: host={self.args.host}, port={self.args.port}, transport={self.args.transport}"
        )
        self.client.connect(self.args.host, self.args.port, keepalive=60)
        self.client.loop_start()

        ok = self._connected.wait(timeout=10)
        if not ok:
            raise TimeoutError("MQTT connect timeout")
        if self._connect_error:
            raise RuntimeError(f"MQTT connect failed: {self._connect_error}")

    def close(self) -> None:
        try:
            self.client.loop_stop()
            self.client.disconnect()
        except Exception:
            pass

    def _on_connect(self, client: mqtt.Client, userdata: Any, flags: Dict[str, Any], reason_code: Any, properties: Any = None) -> None:
        rc = reason_code_value(reason_code)
        if rc != 0:
            self._connect_error = f"rc={rc}"
            self._connected.set()
            return

        self.log("Connected")
        result, _ = client.subscribe(
            [
                (self.topics.services_reply, self.args.qos),
                (self.topics.events, self.args.qos),
            ]
        )
        if result != mqtt.MQTT_ERR_SUCCESS:
            self._connect_error = f"subscribe failed: code={result}"
        else:
            self.log(
                f"Subscribed: {self.topics.services_reply}, {self.topics.events}"
            )
        self._connected.set()

    def _on_disconnect(self, client: mqtt.Client, userdata: Any, reason_code: Any, properties: Any = None) -> None:
        rc = reason_code_value(reason_code)
        self.log(f"Disconnected (rc={rc})")

    def _on_message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        topic = msg.topic
        raw = msg.payload.decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            self.log(f"Invalid JSON on topic={topic}: {raw}")
            return

        method = str(payload.get("method", ""))
        tid = str(payload.get("tid", ""))
        data = payload.get("data") or {}

        if topic == self.topics.services_reply:
            self.log_json("RECV_JSON", topic, payload)
            with self._reply_lock:
                self._replies[(method, tid)] = payload
                self._reply_lock.notify_all()
            self.log(f"REPLY {method} tid={tid} data={json.dumps(data, ensure_ascii=False)}")
            return

        if topic == self.topics.events:
            self.log_json("RECV_JSON", topic, payload)
            self.log(f"EVENT {method} tid={tid}")
            self._handle_event(method, payload)
            self._reply_event(payload)
            return

        self.log(f"Message on untracked topic={topic}: {raw}")

    def _handle_event(self, method: str, payload: Dict[str, Any]) -> None:
        if method not in {
            "speaker_tts_play_start_progress",
            "speaker_audio_play_start_progress",
        }:
            return

        data = payload.get("data") or {}
        result = data.get("result", 0)
        output = data.get("output") or {}
        progress = output.get("progress") or {}
        status = output.get("status") or data.get("status")
        step_key = progress.get("step_key")
        percent = progress.get("percent")

        self.log(
            f"{method}: status={status}, step={step_key}, percent={percent}, result={result}"
        )

        if result != 0:
            self._progress_error = f"{method} result={result}"
            self._progress_done.set()
            return

        if str(status).lower() in SUCCESS_STATUS:
            self._progress_done.set()

    def _reply_event(self, event_payload: Dict[str, Any]) -> None:
        reply = {
            "bid": event_payload.get("bid", new_id()),
            "tid": event_payload.get("tid", new_id()),
            "timestamp": now_ms(),
            "method": event_payload.get("method"),
            "data": {"result": 0},
        }
        self.log_json("SEND_JSON", self.topics.events_reply, reply)
        body = json.dumps(reply, ensure_ascii=False)
        self.client.publish(self.topics.events_reply, body, qos=self.args.qos)
        self.log(f"EVENT_ACK {event_payload.get('method')} tid={reply['tid']}")

    def _publish_service(self, method: str, data: Dict[str, Any]) -> str:
        tid = new_id()
        envelope = {
            "bid": new_id(),
            "tid": tid,
            "timestamp": now_ms(),
            "method": method,
            "data": data,
        }
        self.log_json("SEND_JSON", self.topics.services, envelope)
        body = json.dumps(envelope, ensure_ascii=False)
        info = self.client.publish(self.topics.services, body, qos=self.args.qos)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"Publish failed for {method}: rc={info.rc}")
        self.log(f"SEND {method} tid={tid} data={json.dumps(data, ensure_ascii=False)}")
        return tid

    def _wait_reply(self, method: str, tid: str, timeout_s: float) -> Dict[str, Any]:
        deadline = time.time() + timeout_s
        key = (method, tid)
        with self._reply_lock:
            while time.time() < deadline:
                if key in self._replies:
                    payload = self._replies.pop(key)
                    result = ((payload.get("data") or {}).get("result"))
                    if result not in (0, None):
                        raise RuntimeError(f"{method} failed with result={result}")
                    return payload

                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                self._reply_lock.wait(timeout=remaining)
        raise TimeoutError(f"Timeout waiting reply for {method}, tid={tid}")

    def run(self) -> None:
        self.connect()
        try:
            psdk_index = self.args.psdk_index

            tid_mode = self._publish_service(
                "speaker_play_mode_set",
                {"psdk_index": psdk_index, "play_mode": self.args.play_mode},
            )
            self._wait_reply("speaker_play_mode_set", tid_mode, self.args.request_timeout)

            tid_volume = self._publish_service(
                "speaker_play_volume_set",
                {"psdk_index": psdk_index, "play_volume": self.args.play_volume},
            )
            self._wait_reply(
                "speaker_play_volume_set", tid_volume, self.args.request_timeout
            )

            tts_name = self.args.tts_name or f"tts-{int(time.time())}"
            tts_md5 = hashlib.md5(self.args.text.encode("utf-8")).hexdigest()
            tid_tts = self._publish_service(
                "speaker_tts_play_start",
                {
                    "psdk_index": psdk_index,
                    "tts": {
                        "name": tts_name,
                        "text": self.args.text,
                        "md5": tts_md5,
                    },
                },
            )
            self._wait_reply(
                "speaker_tts_play_start", tid_tts, self.args.request_timeout
            )

            self.log("Waiting TTS progress event...")
            finished = self._progress_done.wait(timeout=self.args.progress_timeout)
            if not finished:
                raise TimeoutError("Timeout waiting speaker_tts_play_start_progress")
            if self._progress_error:
                raise RuntimeError(self._progress_error)

            self.log("TTS play flow finished successfully")
        finally:
            self.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Send DJI Dock speaker TTS play commands over MQTT."
    )
    parser.add_argument("--host", required=True, help="MQTT broker host")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port")
    parser.add_argument(
        "--transport",
        choices=["tcp", "websockets"],
        default="tcp",
        help="MQTT transport",
    )
    parser.add_argument(
        "--ws-path",
        default="/mqtt",
        help="WebSocket path, used when --transport websockets",
    )
    parser.add_argument("--tls", action="store_true", help="Enable TLS")
    parser.add_argument("--username", default="", help="MQTT username")
    parser.add_argument("--password", default="", help="MQTT password")
    parser.add_argument(
        "--client-id",
        default=f"tts-player-{int(time.time())}",
        help="MQTT client ID",
    )
    parser.add_argument("--gateway-sn", required=True, help="Dock gateway serial number")
    parser.add_argument("--psdk-index", type=int, default=2, help="PSDK payload index")
    parser.add_argument("--play-mode", type=int, default=0, help="Speaker play mode")
    parser.add_argument("--play-volume", type=int, default=70, help="Speaker volume 0-100")
    parser.add_argument("--tts-name", default="", help="TTS name label")
    parser.add_argument("--text", required=True, help="TTS text content")
    parser.add_argument(
        "--request-timeout",
        type=float,
        default=10.0,
        help="Timeout seconds for each services_reply",
    )
    parser.add_argument(
        "--progress-timeout",
        type=float,
        default=120.0,
        help="Timeout seconds waiting speaker_tts_play_start_progress",
    )
    parser.add_argument("--qos", type=int, choices=[0, 1, 2], default=0, help="MQTT QoS")
    parser.add_argument(
        "--print-json",
        action="store_true",
        help="Print full MQTT JSON payloads for send/receive",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        TTSPlayer(args).run()
    except Exception as exc:
        print(f"[ERROR] {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
