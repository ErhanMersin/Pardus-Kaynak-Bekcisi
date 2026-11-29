"""PKB kural motoru.

Toplayıcıdan gelen her snapshot'ı değerlendirir ve oluşan alarmları liste
olarak döndürür. Bildirim göndermez, eylem yapmaz; o kararı main.py verir.

Süreklilik: eşik duration_s boyunca aralıksız aşılırsa alarm verilir,
eşiğin altına inilirse sayaç sıfırlanır. Aynı süreç için cooldown_s
dolmadan tekrar alarm verilmez.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Alert:
    kind: str           # "cpu" veya "memory"
    pid: int | None     # bellek alarmında None
    name: str | None    # bellek alarmında None
    value: float        # o anki ölçüm: CPU yüzdesi veya kullanılabilir MB
    threshold: float    # aşılan eşik
    since: float        # eşiğin aşılmaya başladığı zaman
    time: float         # alarmın verildiği zaman


class RuleEngine:
    def __init__(self, cfg):
        self._cpu_threshold = cfg["cpu"]["threshold_percent"]
        self._cpu_duration = cfg["cpu"]["duration_s"]
        self._mem_min = cfg["memory"]["min_available_mb"]
        self._mem_duration = cfg["memory"]["duration_s"]
        self._cooldown = cfg["cooldown_s"]
        # set: her ölçümde her süreç için aranacak, set'te arama hızlıdır.
        self._whitelist = set(cfg["whitelist"])

        # Anahtar (pid, name): PID yeniden kullanılırsa yeni süreç
        # eski sürecin sayacını veya cooldown'unu devralmasın.
        self._cpu_since = {}        # (pid, name) -> eşiği aşmaya başladığı zaman
        self._cpu_last_alert = {}   # (pid, name) -> son alarm zamanı

        self._mem_since = None       # bellek eşiğin altına ne zaman indi
        self._mem_last_alert = None  # son bellek alarmı zamanı

    def evaluate(self, snapshot):
        """Bir snapshot'ı değerlendirir, bu ölçümde oluşan alarmları döndürür."""
        now = snapshot["time"]
        alerts = self._check_cpu(now, snapshot["processes"])
        mem_alert = self._check_memory(now, snapshot["mem_available_mb"])
        if mem_alert is not None:
            alerts.append(mem_alert)
        return alerts

    def _cooldown_over(self, last_alert, now):
        return last_alert is None or now - last_alert >= self._cooldown

    def _check_cpu(self, now, processes):
        alerts = []
        seen = set()
        for pid, info in processes.items():
            name = info["name"]
            if name in self._whitelist:
                continue
            key = (pid, name)
            seen.add(key)
            cpu = info["cpu_percent"]

            if cpu <= self._cpu_threshold:
                # Eşiğin altında (veya tam eşikte): sayaç sıfırlanır.
                self._cpu_since.pop(key, None)
                continue

            # setdefault: kayıt yoksa şimdiki zamanı yazar, varsa eskisini döndürür.
            since = self._cpu_since.setdefault(key, now)
            if now - since >= self._cpu_duration and self._cooldown_over(
                self._cpu_last_alert.get(key), now
            ):
                self._cpu_last_alert[key] = now
                alerts.append(Alert("cpu", pid, name, cpu, self._cpu_threshold, since, now))

        self._forget_missing(seen)
        return alerts

    def _forget_missing(self, seen):
        """Artık görünmeyen süreçlerin kayıtlarını siler (bellek sızıntısını önler)."""
        for state in (self._cpu_since, self._cpu_last_alert):
            # list(): sözlük üzerinde dönerken ondan silmek hataya yol açar.
            for key in list(state):
                if key not in seen:
                    del state[key]

    def _check_memory(self, now, available_mb):
        if available_mb >= self._mem_min:
            self._mem_since = None
            return None

        if self._mem_since is None:
            self._mem_since = now
        if now - self._mem_since >= self._mem_duration and self._cooldown_over(
            self._mem_last_alert, now
        ):
            self._mem_last_alert = now
            return Alert("memory", None, None, available_mb, self._mem_min, self._mem_since, now)
        return None
