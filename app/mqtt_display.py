"""MQTT interface for physical panel display; hardware stays in main loop."""
import json
import queue
import time

TIMEOUTS = (0, 15, 30, 60, 120, 300)


class DisplayMQTT:
    def __init__(self, bridge, modules):
        self.bridge = bridge
        self.client = bridge.client
        self.base = bridge.base + "/display"
        self.modules = modules
        self.options = [f"{i+1}: {m['title']}" for i, m in enumerate(modules)]
        self.commands = queue.Queue(maxsize=32)
        self.last = None
        self.last_publish = 0.0

    def discovery(self):
        b = self.bridge
        device = {"identifiers": [b.device], "name": b.cfg.get("name", b.device),
                  "manufacturer": "OpenHomePanel"}
        for domain, key, name, extra in (
            ("switch", "power", "Display", {"payload_on": "ON", "payload_off": "OFF"}),
            ("switch", "rotation", "Modulrotation", {"payload_on": "ON", "payload_off": "OFF"}),
            ("select", "timeout", "Displayabschaltzeit", {"options": [str(v) for v in TIMEOUTS]}),
            ("select", "module", "Informationsmodul", {"options": self.options}),
        ):
            topic = f"homeassistant/{domain}/{b.device}/display_{key}/config"
            data = {"name": name, "unique_id": b.device + "_display_" + key,
                    "state_topic": self.base + "/" + key + "/state",
                    "command_topic": self.base + "/" + key + "/set",
                    "availability_topic": b.base + "/status",
                    "device": device, "qos": 1, "retain": False}
            data.update(extra)
            self.client.publish(topic, json.dumps(data), qos=1, retain=True)
            self.client.subscribe(data["command_topic"], qos=1)
        self.last = None

    def receive(self, message):
        if message.retain or len(message.payload) > 1024:
            return
        prefix = self.base + "/"
        if not message.topic.startswith(prefix) or not message.topic.endswith("/set"):
            return
        key = message.topic[len(prefix):-4]
        try:
            value = message.payload.decode("utf-8")
            if key in ("power", "rotation") and value in ("ON", "OFF"):
                value = value == "ON"
            elif key == "timeout" and value in [str(v) for v in TIMEOUTS]:
                value = int(value)
            elif key == "module" and value in self.options:
                value = self.options.index(value)
            else:
                return
            self.commands.put_nowait((time.monotonic(), key, value))
        except (UnicodeError, queue.Full):
            pass

    def drain(self):
        for _ in range(32):
            try:
                stamp, key, value = self.commands.get_nowait()
            except queue.Empty:
                break
            if self.bridge.connected.is_set() and time.monotonic()-stamp <= 5:
                yield key, value

    def publish(self, power, rotation, timeout, index):
        if not self.bridge.connected.is_set():
            return
        state = ("ON" if power else "OFF", "ON" if rotation else "OFF",
                 str(timeout), self.options[index])
        now = time.monotonic()
        if state == self.last and now-self.last_publish < 30:
            return
        for key, value in zip(("power", "rotation", "timeout", "module"), state):
            self.client.publish(self.base + "/" + key + "/state", value, qos=1, retain=True)
        self.last, self.last_publish = state, now


def clear_discovery(bridge):
    for domain, key in (("switch", "power"), ("switch", "rotation"),
                        ("select", "timeout"), ("select", "module")):
        bridge.client.publish(f"homeassistant/{domain}/{bridge.device}/display_{key}/config",
                              "", qos=1, retain=True)
